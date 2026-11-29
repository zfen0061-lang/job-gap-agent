import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from langgraph.runtime import Runtime

from agent import (
    MODEL_CALL_LIMIT, SYSTEM_PROMPT, Analysis, Comparison, RejectedOutput, analysis_messages, build_report,
    compare_resumes, correction_message, evidence_fragments, parse_model_output, prepare_analysis, summarize_skill_gaps,
)
from jd_sources import DeepSeekJobSource, Job, load_jobs
from job_discovery import fetch_public_job
from report_features import resume_suggestions

from .checkpoint import PrivateEvidence, RunJournal
from .state import JobGapInput, JobGapState


@dataclass
class WorkflowContext:
    inputs: JobGapInput
    source: DeepSeekJobSource
    provider: Callable
    journal: RunJournal
    thread_id: str
    private: PrivateEvidence
    on_jobs: Callable[[list[Job]], None] | None = None
    job_info: dict | None = field(default=None, init=False)
    jobs: list[Job] = field(default_factory=list, init=False)
    draft: Analysis | None = field(default=None, init=False)
    gaps: list[dict] | None = field(default=None, init=False)
    rewrites: list[dict] | None = field(default=None, init=False)
    comparison: dict | None = field(default=None, init=False)
    report: dict | None = field(default=None, init=False)
    resume_facts: list[str] | None = field(default=None, init=False)

    def prepare(self):
        if self.resume_facts is None:
            self.resume_facts = evidence_fragments(self.inputs.resume_text)
        return prepare_analysis(self.load(), self.inputs.resume_text, resume_fragments=self.resume_facts)

    def fail(self, error: Exception | str) -> JobGapState:
        return {'task_status': 'failed', 'error_message': self.private.error(str(error))}

    def load(self) -> list[Job]:
        if self.job_info is None:
            self.job_info = self.private.unpack(self.journal.get(self.thread_id, 'jobs'))
            self.jobs = [Job(**row) for row in self.job_info['jobs']]
        return self.jobs

    def get_draft(self, attempt: int) -> Analysis:
        if self.draft is None:
            receipt = self.private.unpack(self.journal.get(self.thread_id, f'model-{attempt}'))
            draft = Analysis.model_validate(receipt['draft'])
            _, validate = self.prepare()
            validate(draft)
            self.draft = draft
        return self.draft

    def request_once(self, attempt: int, schema, messages: list[dict], *, replay_only: bool = False) -> dict:
        def capture():
            try:
                raw = self.provider(messages)
            except (ValueError, RuntimeError, OSError) as error:
                return {'provider_error': self.private.error(str(error))}
            try:
                draft = parse_model_output(schema, raw)
                return self.private.pack({'draft': draft.model_dump(mode='json')})
            except ValueError as error:
                return {'validation_error': self.private.error(str(error))}

        saved = self.journal.once(self.thread_id, f'model-{attempt}', capture, replay_only=replay_only)
        return self.private.unpack(saved)

    def compare(self, draft_attempt: int, *, replay_only: bool = False) -> tuple[dict | None, int]:
        count = draft_attempt
        if self.inputs.revised_resume is None:
            return None, count

        def request(messages):
            nonlocal count
            if count >= MODEL_CALL_LIMIT:
                raise RuntimeError(f'模型调用总预算已达到 {MODEL_CALL_LIMIT} 次，无法继续简历对照。')
            count += 1
            receipt = self.request_once(count, Comparison, messages, replay_only=replay_only)
            if 'provider_error' in receipt:
                raise RuntimeError(receipt['provider_error'])
            if 'validation_error' in receipt:
                return RejectedOutput(receipt['validation_error'])
            return json.dumps(receipt['draft'], ensure_ascii=False)

        try:
            comparison = compare_resumes(self.get_draft(draft_attempt), self.inputs.resume_text,
                                         self.inputs.revised_resume, request)
        except (ValueError, RuntimeError, OSError) as error:
            raise ComparisonFailure(str(error), count) from None
        return comparison, count

    def make_report(self, state: JobGapState) -> dict:
        if self.report is None:
            jobs = self.load()
            draft = self.get_draft(state['draft_attempt'])
            if self.inputs.revised_resume is not None and self.comparison is None:
                self.comparison, _ = self.compare(state['draft_attempt'], replay_only=True)
            assert self.job_info is not None
            self.report = build_report(
                draft, jobs, self.job_info['target'], self.job_info['source_mode'], state['draft_attempt'],
                self.job_info['notices'], resume=self.inputs.resume_text, profile=self.inputs.candidate_profile,
                comparison=self.comparison, single_job=self.inputs.mode == 'job-url',
                prepared_gaps=self.gaps, prepared_rewrites=self.rewrites,
            )
            if 'generated_at' in state:
                self.report['generated_at'] = state['generated_at']
        return self.report


class ComparisonFailure(RuntimeError):
    def __init__(self, message: str, count: int):
        super().__init__(message)
        self.count = count


def profile_analysis_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    # The validated CandidateProfile and raw resume remain in runtime context for this thread.
    context = runtime.context
    context.resume_facts = evidence_fragments(context.inputs.resume_text)
    return {'task_status': 'running', 'mode': context.inputs.mode}


def mode_router_node(state: JobGapState) -> JobGapState:
    return {'mode': state['mode']}


def _record_jobs(context: WorkflowContext, loader: Callable, source_mode: str) -> JobGapState:
    def read():
        try:
            jobs, target, notices = loader()
            if not jobs:
                raise ValueError('没有可用 JD。可调整岗位关键词或用 --jobs-file 提供已收集的岗位。')
            return context.private.pack({
                'jobs': [asdict(job) for job in jobs], 'target': target, 'source_mode': source_mode,
                'notices': notices + list(context.inputs.notices),
            })
        except (ValueError, RuntimeError, OSError) as error:
            return {'error': context.private.error(str(error))}

    try:
        saved = context.journal.once(context.thread_id, 'jobs', read)
        if 'error' in saved:
            return context.fail(saved['error'])
        if context.on_jobs:
            jobs = context.load()
            write = context.on_jobs

            def write_snapshot() -> None:
                write(jobs)

            context.journal.once(context.thread_id, 'jd-snapshot', write_snapshot)
    except (ValueError, RuntimeError, OSError) as error:
        return context.fail(error)
    return {}


def job_discovery_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    context = runtime.context
    inputs = context.inputs

    def search():
        jobs, notices = context.source.search(inputs.target, inputs.limit)
        return jobs, inputs.target, notices

    return _record_jobs(context, search, '在线检索企业招聘官网')


def jd_loading_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    context = runtime.context
    inputs = context.inputs
    if inputs.mode == 'job-url':
        def fetch():
            assert inputs.job_url is not None
            job = fetch_public_job(context.source, inputs.job_url)
            return [job], job.title, []

        return _record_jobs(context, fetch, '读取单岗详情链接')

    def read_file():
        assert inputs.jobs_file is not None
        jobs = load_jobs(inputs.jobs_file, inputs.limit)
        notices = []
        if any(job.retrieval == 'synthetic' for job in jobs):
            notices.append('含 SYNTHETIC 原创合成岗位，仅用于演示和测试。')
        if len(jobs) < inputs.limit:
            notices.append(f'期望 {inputs.limit} 条，实际纳入 {len(jobs)} 条。')
        return jobs, inputs.target, notices

    return _record_jobs(context, read_file, '导入 JD 文本')


def _analysis_attempt(state: JobGapState, context: WorkflowContext) -> JobGapState:
    attempt = state['model_call_count'] + 1
    if attempt > MODEL_CALL_LIMIT:
        return context.fail(f'模型调用总预算已达到 {MODEL_CALL_LIMIT} 次。')
    data, _ = context.prepare()
    messages = analysis_messages(Analysis, SYSTEM_PROMPT, data)
    messages.extend(correction_message(index, error) for index, error in enumerate(state['validation_errors'], 1))
    update: JobGapState = {'model_call_count': attempt, 'retry_count': attempt - 1}
    try:
        receipt = context.request_once(attempt, Analysis, messages)
        if 'provider_error' in receipt:
            update.update(context.fail(receipt['provider_error']))
    except (ValueError, RuntimeError, OSError) as error:
        update.update(context.fail(error))
    return update


def jd_analysis_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    return _analysis_attempt(state, runtime.context)


def evidence_validation_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    context = runtime.context
    attempt = state['model_call_count']
    receipt = context.journal.get(context.thread_id, f'model-{attempt}')
    try:
        if 'validation_error' in receipt:
            raise ValueError(receipt['validation_error'])
        context.get_draft(attempt)
    except ValueError as error:
        reason = context.private.error(str(error))
        update: JobGapState = {'validation_errors': [*state['validation_errors'], reason]}
        if attempt >= MODEL_CALL_LIMIT:
            update.update(context.fail(f'{MODEL_CALL_LIMIT} 次输出都未通过校验。最后错误：{reason}'))
        return update
    return {'draft_attempt': attempt}


def correction_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    return _analysis_attempt(state, runtime.context)


def skill_gap_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    context = runtime.context
    context.gaps = summarize_skill_gaps(context.get_draft(state['draft_attempt']))
    return {}


def recommendation_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    context = runtime.context
    draft = context.get_draft(state['draft_attempt'])
    context.rewrites = resume_suggestions(context.inputs.resume_text, context.load(), draft.skills, draft.resume_edits)
    try:
        context.comparison, count = context.compare(state['draft_attempt'])
    except ComparisonFailure as error:
        retries = state['retry_count'] + max(0, error.count - state['draft_attempt'] - 1)
        return {**context.fail(error), 'model_call_count': error.count, 'retry_count': retries}
    extra_retries = max(0, count - state['draft_attempt'] - 1)
    return {'model_call_count': count, 'retry_count': state['retry_count'] + extra_retries}


def report_generation_node(state: JobGapState, runtime: Runtime[WorkflowContext]) -> JobGapState:
    report = runtime.context.make_report(state)
    return {'task_status': 'completed', 'generated_at': report['generated_at'], 'score': report['match_percentage']}
