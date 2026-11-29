"""Offline, evidence-grounded gap analysis and implementation practice."""

import json
import re
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from app.career.matching import EvidenceIndex, TERMS, TERM_ALIASES
from report_features import keyword_match
from skill_evidence import PRACTICE_REQUIRED


KNOWLEDGE_PATH = Path(__file__).resolve().parents[2] / 'knowledge' / 'career_learning.json'
EXTRA_TERMS = {
    'vector-search': ('向量检索', '向量召回', '向量数据库', '向量相似度', 'vector search', 'pgvector', 'FAISS'),
    'engineering-evals': ('工程评测', 'Agent 评测', 'RAG 评测', '模型评测', '离线评测', 'Evals', 'evaluation dataset'),
    'rag': ('RAG', '检索增强生成', 'retrieval augmented generation', 'retrieval-augmented generation'),
    'agent-workflow': ('Agent Workflow', '智能体工作流', 'Agent 工作流', '智能体编排', '工作流编排'),
}
ZH_KEYS = {
    '大模型': 'llm', '接口开发': 'api-development', '后端': 'backend', '数据分析': 'data-analysis',
    '数据清洗': 'data-cleaning', '可视化': 'visualization', '产品运营': 'product-operations',
    '需求分析': 'requirements-analysis', '竞品分析': 'competitor-analysis', '用户研究': 'user-research',
    '增长分析': 'growth-analysis', 'A/B 测试': 'ab-testing', '内容运营': 'content-operations',
    '测试开发': 'test-development', '自动化测试': 'automated-testing', '性能测试': 'performance-testing',
    '质量保障': 'quality-assurance',
}
PREFERRED = re.compile(r'优先|加分|preferred|nice[ -]to[ -]have|desirable', re.I)
REQUIREMENT_NEGATION = re.compile(r'不要求|不需要|不必|无需|可不具备|(?:not|isn.t) (?:required|necessary)|do not require', re.I)
PRACTICE = re.compile(r'落地|交付|实施|实战|生产环境|独立(?:完成|开发)|项目经[验历]|实操|hands[ -]on|production experience', re.I)
SOURCE_ORDER = {'demonstrated': 0, 'related': 1, 'declared': 2}
STATUS_ORDER = {'confirmed_gap': 0, 'related': 1, 'unknown': 2, 'demonstrated': 3}


def _encoded_key(value: str) -> str:
    safe = re.sub(r'[^a-z0-9]+', '-', value.casefold()).strip('-')
    return safe or 'skill-' + sha256(value.encode()).hexdigest()[:12]


def _skills_catalog() -> dict[str, tuple[str, ...]]:
    skills = {ZH_KEYS.get(term, _encoded_key(term)): TERM_ALIASES.get(term, (term,)) for term in TERMS}
    for key, aliases in EXTRA_TERMS.items():
        skills[key] = tuple(dict.fromkeys((*aliases, *skills.get(key, ()))))
    return skills


SKILLS = _skills_catalog()
TERM_BY_KEY = {ZH_KEYS.get(term, _encoded_key(term)): term for term in TERMS}
DISPLAY_NAMES = {'vector-search': '向量检索', 'engineering-evals': '工程评测', 'rag': 'RAG', 'agent-workflow': 'Agent 工作流'}


def _skill_key(value: str) -> str:
    normalized = value.strip().casefold()
    for key, aliases in SKILLS.items():
        if normalized == key or any(normalized == alias.casefold() for alias in aliases):
            return key
    return _encoded_key(normalized)


@lru_cache
def _catalog() -> dict:
    return json.loads(KNOWLEDGE_PATH.read_text(encoding='utf-8'))


def retrieve_resources(skills: list[str] | tuple[str, ...], limit: int = 6) -> list[dict]:
    """Rank grouped, source-linked learning materials by verified skill tags."""
    order = list(dict.fromkeys(_skill_key(skill) for skill in skills if skill.strip()))
    ranked = []
    for position, resource in enumerate(_catalog()['resources']):
        matches = [skill for skill in order if skill in resource['skills']]
        if matches:
            ranked.append((-len(matches), order.index(matches[0]), position, resource, matches))
    ranked.sort(key=lambda item: item[:3])
    return [{**deepcopy(item[3]), 'matched_skills': item[4]} for item in ranked[:max(0, limit)]]


def _job_requirements(jd: str) -> list[dict]:
    requirements = {}
    preferred_section = False
    for line in re.split(r'[。；;\n]+', jd)[:300]:
        if PREFERRED.search(line[:8].strip()) and re.match(r'^(?:[\s#*•-]*)(?:加分|优先|preferred|nice)', line, re.I):
            preferred_section = True
        elif re.match(r'^(?:[\s#*•-]*)(?:岗位职责|任职要求|职位要求|必备|requirements|responsibilities)', line, re.I):
            preferred_section = False
        for clause in re.split(r'[，,]', line):
            quote = clause.strip()
            if not quote or REQUIREMENT_NEGATION.search(quote):
                continue
            for key, aliases in SKILLS.items():
                if not any(keyword_match(alias, quote) for alias in aliases):
                    continue
                priority = 'preferred' if preferred_section or PREFERRED.search(quote) else 'required'
                record = {
                    'key': key, 'name': DISPLAY_NAMES.get(key, aliases[0]), 'priority': priority,
                    'jd_evidence': quote, 'practice': bool(PRACTICE_REQUIRED.search(quote) or PRACTICE.search(quote)),
                }
                old = requirements.get(key)
                if old is None or (
                    old['priority'] == 'preferred' and priority == 'required'
                ) or (old['priority'] == priority and record['practice'] and not old['practice']):
                    requirements[key] = record
    return list(requirements.values())


def _fact_references(index: EvidenceIndex, key: str) -> list[dict]:
    aliases = SKILLS[key]
    term = TERM_BY_KEY.get(key)
    names = tuple(dict.fromkeys((term, *aliases))) if term else aliases
    facts = {}
    for name in names:
        for evidence in index.for_term(name):
            fact_id = evidence['fact_id']
            previous = facts.get(fact_id)
            if previous is None or SOURCE_ORDER[evidence['status']] < SOURCE_ORDER[previous['status']]:
                facts[fact_id] = evidence
    return sorted(facts.values(), key=lambda item: (SOURCE_ORDER[item['status']], item['fact_id']))


def _skill_report(requirements: list[dict], facts: list[dict], progress: dict) -> tuple[list[dict], list[dict]]:
    index = EvidenceIndex(facts)
    claimed_gaps = {_skill_key(key) for key in progress.get('confirmed_gaps', []) if isinstance(key, str)}
    skills, project_gaps = [], []
    for requirement in requirements:
        key = requirement['key']
        evidence = _fact_references(index, key)
        practiced = [item for item in evidence if item['status'] == 'demonstrated']
        if practiced:
            status, reason = 'demonstrated', '档案包含已确认的实践依据。'
        elif key in claimed_gaps:
            status, reason = 'confirmed_gap', '用户已主动将这项技能标记为待提升。'
        elif evidence:
            status, reason = 'related', '有已确认的相关经历或技能自述，尚缺能单独证明实践的记录。'
        else:
            status, reason = 'unknown', '现有已确认事实不足，无法判断是否具备。'
        skills.append({**requirement, 'status': status, 'reason': reason, 'facts': evidence[:4]})
        if requirement['practice'] and not any(item['category'] == 'project' for item in practiced):
            project_gaps.append({
                'key': key, 'name': requirement['name'], 'skill_keys': [key], 'jd_evidence': requirement['jd_evidence'],
                'reason': '岗位要求实践或交付，当前档案缺少对应的已确认项目证明。',
            })
    return skills, project_gaps


def _progress_for(project: dict, progress: dict) -> dict:
    raw = progress.get('projects', {}).get(project['id'], {})
    completed = sorted({
        step for step in raw.get('completed_steps', []) if type(step) is int and 0 <= step < len(project['steps'])
    })
    status = raw.get('status')
    if status not in ('todo', 'doing', 'done'):
        status = 'doing' if completed else 'todo'
    return {'status': status, 'completed_steps': completed}


def _learning_resources(skills: list[str], progress: dict, limit: int = 6) -> list[dict]:
    learned = progress.get('learning', {})
    output = []
    for item in retrieve_resources(skills, limit):
        progress_state = learned.get(item['id'])
        output.append({**item, 'progress': progress_state if progress_state in ('todo', 'doing', 'done') else 'todo'})
    return output


def _recommend_projects(skills: list[dict], project_gaps: list[dict], progress: dict) -> list[dict]:
    project_keys = {entry['key'] for entry in project_gaps}
    needs = {skill['key']: skill for skill in skills if skill['status'] != 'demonstrated' or skill['key'] in project_keys}
    remaining = set(needs)
    selected = []
    for _ in range(3):
        candidates = []
        for project in _catalog()['projects']:
            if project['id'] in {item['id'] for item in selected}:
                continue
            covered = remaining.intersection(project['skill_keys'])
            score = sum(1 + int(needs[key]['priority'] == 'required') + int(needs[key]['status'] == 'confirmed_gap')
                        for key in covered)
            if score:
                candidates.append((score, project))
        if not candidates:
            break
        _, project = max(candidates, key=lambda candidate: candidate[0])
        matches = [key for key in project['skill_keys'] if key in needs]
        names = '、'.join(needs[key]['name'] for key in matches)
        selected.append({
            **deepcopy(project), 'matched_skills': matches, 'reason': f'可为岗位关注的 {names} 建立实践证据。',
            'resources': _learning_resources(matches, progress, limit=4), 'progress': _progress_for(project, progress),
        })
        remaining.difference_update(matches)
    return selected


def analyze_growth(job: dict, facts: list[dict], progress: dict | None = None) -> dict:
    """Use the versioned JD and already confirmed facts without writing to the archive."""
    progress = progress or {}
    requirements = _job_requirements((job.get('jd') or '')[:16_000])
    skills, project_gaps = _skill_report(requirements, facts, progress)
    skills.sort(key=lambda item: (item['priority'] != 'required', STATUS_ORDER[item['status']]))
    gaps = {entry['key'] for entry in project_gaps}
    path = [
        {
            'skill_key': item['key'], 'skill': item['name'], 'reason': item['reason'],
            'action': {
                'demonstrated': '整理一个能说明贡献、做法和结果的项目例子。',
                'related': '优先补充已有经历的可核对证明，再决定是否新增练习。',
                'confirmed_gap': '先完成入门练习，再用实际交付物验证能力。',
                'unknown': '先核对已有经历，再决定补录证据或安排实践。',
            }[item['status']],
            'resources': _learning_resources([item['key']], progress, limit=2),
        }
        for item in skills if item['status'] != 'demonstrated' or item['key'] in gaps
    ]
    notices = [] if skills else ['当前岗位正文没有可识别的技能要求，需结合岗位原文继续核对。']
    return {
        'job': {name: job.get(name) for name in ('job_id', 'jd_version_id', 'title', 'url')},
        'skills': skills, 'project_gaps': project_gaps, 'projects': _recommend_projects(skills, project_gaps, progress),
        'path': path, 'resources': _learning_resources([item['skill_key'] for item in path], progress), 'notices': notices,
    }
