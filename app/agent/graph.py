import re
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from jd_sources import DeepSeekJobSource, Job

from .checkpoint import PrivateEvidence, RunJournal, exclusive_thread
from .nodes import (
    WorkflowContext, correction_node, evidence_validation_node, jd_analysis_node,
    jd_loading_node, job_discovery_node, mode_router_node, profile_analysis_node,
    recommendation_node, report_generation_node, skill_gap_node,
)
from .state import JobGapInput, JobGapState


def route_mode(state: JobGapState) -> str:
    return 'job_discovery' if state['mode'] == 'target' else 'jd_loading'


def stop_on_failure(state: JobGapState) -> str:
    return 'failed' if state['task_status'] == 'failed' else 'continue'


def route_evidence(state: JobGapState) -> str:
    if state['task_status'] == 'failed':
        return 'failed'
    return 'valid' if state.get('draft_attempt') == state['model_call_count'] else 'correct'


def create_graph(checkpointer: SqliteSaver):
    graph = StateGraph(JobGapState, context_schema=WorkflowContext)
    for name, node in (
        ('profile_analysis', profile_analysis_node), ('mode_routing', mode_router_node),
        ('job_discovery', job_discovery_node), ('jd_loading', jd_loading_node),
        ('jd_analysis', jd_analysis_node), ('evidence_validation', evidence_validation_node),
        ('correction', correction_node), ('skill_gap', skill_gap_node),
        ('recommendation', recommendation_node), ('report_generation', report_generation_node),
    ):
        graph.add_node(name, node)
    graph.add_edge(START, 'profile_analysis')
    graph.add_edge('profile_analysis', 'mode_routing')
    graph.add_conditional_edges('mode_routing', route_mode, ['job_discovery', 'jd_loading'])
    for node in ('job_discovery', 'jd_loading'):
        graph.add_conditional_edges(node, stop_on_failure, {'continue': 'jd_analysis', 'failed': END})
    for node in ('jd_analysis', 'correction'):
        graph.add_conditional_edges(node, stop_on_failure, {'continue': 'evidence_validation', 'failed': END})
    graph.add_conditional_edges(
        'evidence_validation', route_evidence, {'valid': 'skill_gap', 'correct': 'correction', 'failed': END},
    )
    graph.add_edge('skill_gap', 'recommendation')
    graph.add_conditional_edges('recommendation', stop_on_failure, {'continue': 'report_generation', 'failed': END})
    graph.add_edge('report_generation', END)
    return graph.compile(checkpointer=checkpointer)


class JobGapWorkflow:
    def __init__(self, checkpointer: SqliteSaver, journal: RunJournal, checkpoint_db: Path | None):
        self.graph = create_graph(checkpointer)
        self.journal = journal
        self.checkpoint_db = checkpoint_db

    def run(self, inputs: JobGapInput, source: DeepSeekJobSource, provider: Callable, *,
            thread_id: str, resume: bool = False, interrupt_after: list[str] | None = None,
            on_jobs: Callable[[list[Job]], None] | None = None, secrets: tuple[str, ...] = ()) -> JobGapState:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', thread_id):
            raise ValueError('thread_id 需为 1–80 个字母、数字、点、下划线或连字符，并以字母或数字开头。')
        context = WorkflowContext(inputs, source, provider, self.journal, thread_id,
                                  PrivateEvidence(inputs.resume_text, inputs.revised_resume, secrets), on_jobs)
        with exclusive_thread(self.checkpoint_db, thread_id), tracing_context(enabled=False):
            return self._run(context, resume=resume, interrupt_after=interrupt_after)

    def _run(self, context: WorkflowContext, *, resume: bool, interrupt_after: list[str] | None) -> JobGapState:
        inputs = context.inputs
        thread_id = context.thread_id
        initial = inputs.initial_state()
        config = {'configurable': {'thread_id': thread_id}}
        previous = self.graph.get_state(config)
        if previous.values and not resume:
            raise ValueError('thread_id 已存在，请明确恢复任务，或使用新的 thread_id。')
        if resume and not previous.values:
            raise ValueError('指定 thread_id 没有可恢复的检查点。')
        identity = self.journal.once(thread_id, 'input', lambda: initial['input_fingerprint'])
        if identity != initial['input_fingerprint']:
            raise ValueError('恢复参数或输入内容与原任务不一致。')

        if resume and not previous.next:
            saved = previous.values
        else:
            saved = self.graph.invoke(None if resume else initial, config, context=context,
                                      interrupt_after=interrupt_after, durability='sync')
        state: JobGapState = dict(saved)
        if state['task_status'] == 'running':
            state['task_status'] = 'paused'
        if state['task_status'] == 'completed':
            report = context.make_report(state)
            state.update(
                resume_text=inputs.resume_text,
                candidate_profile=inputs.candidate_profile.model_dump() if inputs.candidate_profile else None,
                target=report['target'],
                job_urls=[job.url for job in context.jobs if job.url],
                jobs_file=str(inputs.jobs_file) if inputs.jobs_file else '',
                jd_texts=[job.text for job in context.jobs],
                resume_facts=context.resume_facts or [],
                skills=report['skills'],
                gaps=report['gap_analysis'],
                evidence=[{key: skill[key] for key in ('job_id', 'name', 'jd_evidence', 'resume_evidence')}
                          for skill in report['skills']],
                report=report,
                output_path=str(inputs.output_path),
            )
        return state


@contextmanager
def open_workflow(checkpoint_db: Path | None = None, *, business_db: Path | None = None) -> Iterator[JobGapWorkflow]:
    location = ':memory:'
    if checkpoint_db is not None:
        checkpoint_db = checkpoint_db.resolve()
        if business_db is not None and (
            checkpoint_db == business_db.resolve()
            or (checkpoint_db.exists() and business_db.exists() and checkpoint_db.samefile(business_db))
        ):
            raise ValueError('检查点数据库必须独立于业务 SQLite 数据库。')
        checkpoint_db.parent.mkdir(parents=True, exist_ok=True)
        location = str(checkpoint_db)
    with closing(sqlite3.connect(location, timeout=10, check_same_thread=False)) as connection, \
         closing(sqlite3.connect(location, timeout=10, check_same_thread=False)) as journal_connection:
        if connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='career_analysis'"
        ).fetchone():
            raise ValueError('检查点路径指向现有业务数据库，请指定独立文件。')
        serializer = JsonPlusSerializer(allowed_msgpack_modules=[])
        yield JobGapWorkflow(SqliteSaver(connection, serde=serializer), RunJournal(journal_connection), checkpoint_db)
