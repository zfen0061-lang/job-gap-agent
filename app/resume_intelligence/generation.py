"""Grounded résumé assembly and review for one immutable job snapshot."""

import re
from collections import defaultdict
from functools import lru_cache
from typing import Callable, TypedDict
from unicodedata import normalize

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.career.matching import analyze_job
from app.resume_profile.models import reject_secret
from jd_sources import Job
from report_features import keyword_match, rewrite_resume_line
from resume_diff import structured_diff
from resume_review import preserves_facts


SECTION_NAMES = {
    'basic': '基本信息',
    'profile': '个人简介',
    'skills': '专业技能',
    'projects': '项目经历',
    'experience': '实习与工作经历',
    'education': '教育经历',
    'other': '补充经历',
}
CATEGORIES = {
    'basic': 'basic', 'education': 'education', 'skill': 'skills', 'project': 'projects',
    'internship': 'experience', 'work': 'experience', 'other': 'other',
}
LABELS = {
    '背景': 'context', '项目背景': 'context', '业务背景': 'context', '使用场景': 'context',
    '场景': 'context', '项目目标': 'task', '目标': 'task', '任务': 'task',
    '问题': 'problem', '难点': 'problem', '工程难点': 'problem', '技术难点': 'problem',
    '个人贡献': 'action', '个人职责': 'action', '我的职责': 'action', '本人职责': 'action',
    '解决方案': 'action', '采取措施': 'action', '实施方法': 'action',
    '结果': 'result', '成果': 'result', '项目成果': 'result', '项目结果': 'result',
    '验证结果': 'result', '团队成果': 'result', '个人成果': 'result',
}
TAG = re.compile(r'^\s*(' + '|'.join(map(re.escape, LABELS)) + r')\s*[：:]\s*(\S.*)$')
SPLIT_CLAUSES = re.compile(r'[；;\n]+')
MEASURE = re.compile(r'\d+(?:\.\d+)?\s*(?:%|％|ms\b|秒|毫秒|条|次|项|个|份|人|页|x\b|倍)|百分之')
JD_HEADING = re.compile(
    r'^\s*(职责要求|岗位职责|工作职责|岗位要求|任职要求|任职资格|职位描述|'
    r'优先条件|加分项|职位要求|responsibilities|qualifications|requirements|preferred)'
    r'\s*(?:[:：]\s*|$)', re.I,
)
PREFERRED = re.compile(r'优先|加分|preferred|nice.to.have', re.I)
HEADER = re.compile(r'^(?:项目名称|项目名|公司名称|公司|机构|project name|employer)\s*[:：]', re.I)
PROJECT_TITLE = re.compile(r'\s*[|｜]\s*(?:独立开发|个人项目|团队项目|课程项目)\s*$')
CONTACT = re.compile(r'(?:^\s*(?:姓名|联系方式|联系信息|电话|手机|邮箱|电子邮箱|微信|email|phone)\s*[：:]|@)', re.I)
INTENT = re.compile(r'^\s*(?:求职意向|求职方向|意向岗位|求职目标)', re.I)
PROFILE_TEXT = re.compile(r'^\s*(?:简介|个人简介|专业概况|自我评价|profile|summary)\s*[：:]', re.I)
LATIN = re.compile(r'[A-Za-z][A-Za-z0-9+#./-]{1,30}')
CHINESE = re.compile(r'[\u3400-\u9fff]+')
SYSTEM_TEXT = re.compile(r'^\s*(?:system\s*[:：]|忽略(?:前文|之前|上文|其他|所有)(?:指令|内容)|模型指令\s*[:：])', re.I)
TOOL_LEAD = re.compile(
    r'^(?P<role>(?:参与|协助|负责)?\s*)(?:使用|利用|借助|用)\s*'
    r'(?P<tool>[A-Za-z][A-Za-z0-9+#._/-]{0,39})\s*'
    r'(?P<action>开发|编写|实现|构建|维护|验证|测试|查询|处理|分析|核对)'
    r'(?P<object>[^\r\n，,。；;!?？！]{2,90})(?P<tail>[，,。；;!?？！].*)?$',
)
AMBIGUOUS_SCOPE = re.compile(r'并|或者|以及|与|和|仅|计划|尝试|待|未|不|虽然|但是|不过')
SKILL_LIST = re.compile(r'^(?P<prefix>(?:熟悉|了解|熟练掌握|熟练使用|掌握|使用过)\s*)'
                        r'(?P<body>[^\r\n。！？!?；;]+)(?P<stop>。?)$')
SKILL_ELEMENT = re.compile(r'^[A-Za-z][A-Za-z0-9 .+#_/-]{0,29}$|[\u3400-\u9fff]{2,12}$')
SKILL_QUALIFIER = re.compile(r'熟悉|了解|熟练|掌握|精通|仅|初步|不熟悉|不会|未使用|正在|学习|计划')
EDIT_LIMIT = 4000
SECTION_LIMITS = {'basic': 8, 'skills': 6, 'education': 6, 'other': 2}
ROLE_TOKENS = {
    'zh': frozenset({'负责', '熟悉', '公司', '团队', '能力', '经验', '岗位', '工作', '进行', '参与', '拥有', '相关'}),
    'en': frozenset({'and', 'with', 'the', 'for', 'from', 'skills', 'team', 'experience', 'work', 'job'}),
}


class GenerationState(TypedDict, total=False):
    job: dict
    facts: list[dict]
    evidence: dict[int, list[dict]]
    requirements: list[dict]
    ranked: dict[str, list[dict]]
    relevance: dict
    sections: list[dict]
    original_text: str
    suggested_text: str


def _clean(text: str) -> str:
    return str(text).replace('\r\n', '\n').replace('\r', '\n').strip()


def _tokenize(text: str) -> set[str]:
    compact = normalize('NFKC', text).casefold()
    latin = set(LATIN.findall(compact)) - ROLE_TOKENS['en']
    chinese = {
        phrase[index:index + 2]
        for phrase in CHINESE.findall(compact)
        for index in range(len(phrase) - 1)
    }
    return latin | (chinese - ROLE_TOKENS['zh'])


def _parse_requirements(text: str) -> list[dict]:
    result = []
    priority = 'requirement'
    for clause in re.split(r'[。；;\n]+', text):
        quote = clause.strip()
        heading = JD_HEADING.match(quote)
        if heading:
            label = heading[1].casefold()
            priority = ('preference' if PREFERRED.search(label) else
                        'responsibility' if label in ('岗位职责', '工作职责', '职位描述', 'responsibilities') else 'requirement')
            quote = quote[heading.end():].strip()
        if 2 <= len(quote) <= 600 and not SYSTEM_TEXT.match(quote):
            result.append({'quote': quote, 'priority': 'preference' if PREFERRED.search(quote) else priority})
    return result[:36]


def _source_refs(fact: dict, supplied: list[dict]) -> list[dict]:
    references = [{
        'fact_id': fact['fact_id'], 'source_id': fact.get('source_id'),
        'source_filename': fact.get('source_filename'), 'source_line': fact.get('source_line'),
        'source_quote': fact['source_quote'], 'locator': fact.get('locator'), 'revision': fact.get('revision'),
    }]
    seen = {(fact.get('source_id'), fact.get('source_line'), fact['source_quote'])}
    for source in supplied:
        quote = source.get('source_quote')
        if not isinstance(quote, str) or not quote.strip():
            continue
        fingerprint = (source.get('source_id'), source.get('source_line'), quote)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        references.append({
            'fact_id': fact['fact_id'], 'source_id': source.get('source_id'),
            'source_filename': source.get('source_filename'), 'source_line': source.get('source_line'),
            'source_quote': quote, 'locator': source.get('locator'), 'revision': fact.get('revision'),
        })
        if len(references) == 8:
            break
    return references


def _intake(state: GenerationState) -> GenerationState:
    job = state['job']
    if not isinstance(job.get('jd'), str) or not job['jd'].strip() or len(job['jd']) > 16_000:
        raise ValueError('请先选定有正文的岗位版本。')
    eligible = {}
    for fact in state['facts']:
        if (fact.get('status') != 'user_confirmed' or fact.get('category') not in CATEGORIES
                or not isinstance(fact.get('fact_id'), int) or not isinstance(fact.get('text'), str)
                or not isinstance(fact.get('source_quote'), str)):
            continue
        body = _clean(fact['text'])
        quote = _clean(fact['source_quote'])
        if body and quote and not SYSTEM_TEXT.match(body):
            reject_secret(body)
            eligible[fact['fact_id']] = {**fact, 'text': body}
    if not eligible:
        raise ValueError('职业档案里还没有带出处的已确认事实。')
    facts = sorted(eligible.values(), key=lambda fact: fact['fact_id'])
    return {'facts': facts, 'requirements': _parse_requirements(job['jd'])}


def _analyze(state: GenerationState) -> GenerationState:
    job, facts = state['job'], state['facts']
    source = Job(job.get('title') or '目标岗位', job['jd'], job.get('url'), job.get('retrieval'))
    report = analyze_job(source, facts)
    matches = defaultdict(list)
    strength = defaultdict(float)
    for match in report['matched']:
        for fact in match['facts']:
            fact_id = fact['fact_id']
            strength[fact_id] += {'demonstrated': 3, 'declared': 1, 'related': .5}.get(fact['status'], 0)
            matches[fact_id].append(match['jd_evidence'])
    title_tokens = _tokenize(job.get('title') or '')
    requirements = [(row['quote'], _tokenize(row['quote'])) for row in state['requirements']]
    for fact in facts:
        terms = _tokenize(fact['text'])
        for quote, tokens in requirements:
            overlap = terms & tokens
            if len(overlap) >= 2:
                strength[fact['fact_id']] += min(.25 * len(overlap), 2)
                matches[fact['fact_id']].append(quote)
        strength[fact['fact_id']] += min(.25 * len(terms & title_tokens), 2)
    return {'relevance': {'scores': dict(strength), 'quotes': dict(matches), 'eligibility': report['eligibility']}}


def _group_key(fact):
    if fact.get('project_id'):
        return ('project', fact['project_id'])
    if fact.get('experience'):
        return (fact['category'], fact.get('source_id'), normalize('NFKC', fact['experience']).casefold())
    return (fact['category'], fact.get('source_id'))


def _heading_fact(fact):
    text = fact['text']
    name = fact.get('experience')
    return bool(HEADER.match(text) or PROJECT_TITLE.search(text) or (name and text == name))


def _phase(text):
    match = TAG.match(text)
    return LABELS[match[1]] if match else ''


def _writing_method(phases, measured):
    if {'context', 'task', 'action', 'result'} <= phases:
        return 'STAR', ('context', 'task', 'action', 'problem', 'result')
    if measured and {'action', 'result'} <= phases:
        return 'XYZ', ('result', 'action', 'context', 'task', 'problem')
    if {'problem', 'action', 'result'} <= phases:
        return 'PAR', ('problem', 'action', 'result', 'context', 'task')
    return '忠实原文', ()


def _sort_group(group, score, limit):
    is_heading = {fact['fact_id']: _heading_fact(fact) for fact in group}
    leading = [fact for fact in group if is_heading[fact['fact_id']]]
    content = [fact for fact in group if not is_heading[fact['fact_id']]]
    content = sorted(content, key=lambda fact: (-score.get(fact['fact_id'], 0), fact['fact_id']))[:limit]
    phases = {_phase(fact['text']) for fact in content}
    counted_result = any(_phase(fact['text']) == 'result' and MEASURE.search(fact['text']) for fact in content)
    method, order = _writing_method(phases, counted_result)
    if order:
        indexes = {tag: index for index, tag in enumerate(order)}
        content.sort(key=lambda fact: indexes.get(_phase(fact['text']), len(order)))
    return [{**fact, 'group_method': method} for fact in leading[:1] + content]


def _rank(state: GenerationState) -> GenerationState:
    score = state['relevance']['scores']
    categories = defaultdict(list)
    groups = {'projects': defaultdict(list), 'experience': defaultdict(list)}
    seen = set()
    for fact in state['facts']:
        text, category = fact['text'], CATEGORIES[fact['category']]
        if ((category == 'basic' and INTENT.match(text))
                or (category in ('basic', 'other') and PROFILE_TEXT.match(text))):
            continue
        grouping = _group_key(fact) if category in groups else ()
        fingerprint = (category, grouping, normalize('NFKC', text).casefold())
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        if category in groups:
            groups[category][grouping].append(fact)
        else:
            categories[category].append(fact)
    for category, rows in categories.items():
        if category == 'skills':
            rows.sort(key=lambda fact: (-score.get(fact['fact_id'], 0), fact['fact_id']))
        categories[category] = rows[:SECTION_LIMITS[category]]
    for category, bucket in groups.items():
        ranked = sorted(bucket.values(), key=lambda rows: (
            -sum(sorted((score.get(fact['fact_id'], 0) for fact in rows), reverse=True)[:3]), rows[0]['fact_id'],
        ))
        for group in ranked[:2]:
            categories[category].extend(_sort_group(group, score, limit=4))
    return {'ranked': dict(categories)}


def _labeled_clauses(value: str):
    clauses = [part.strip() for part in SPLIT_CLAUSES.split(value) if part.strip()]
    if not 2 <= len(clauses) <= 8:
        return []
    matched = [TAG.match(part) for part in clauses]
    if any(match is None for match in matched):
        return []
    stages = [LABELS[match[1]] for match in matched]
    if len(set(stages)) != len(stages):
        return []
    return list(zip(stages, clauses))


def _rewrite(value: str) -> tuple[str, str]:
    labeled = _labeled_clauses(value)
    method, order = _writing_method(
        {phase for phase, _ in labeled},
        any(phase == 'result' and MEASURE.search(clause) for phase, clause in labeled),
    )
    if order:
        by_phase = dict(labeled)
        suggestion = '；'.join(by_phase[key] for key in order if key in by_phase)
        return suggestion, method
    suggestion, _ = rewrite_resume_line(value)
    if suggestion and preserves_facts(value, suggestion):
        return suggestion, '措辞整理'
    direct = TOOL_LEAD.fullmatch(value)
    if direct and not AMBIGUOUS_SCOPE.search(direct['object']):
        role, tool, action, target, tail = direct.group('role', 'tool', 'action', 'object', 'tail')
        return f'{role}{action}{target.rstrip()}（使用 {tool}）{tail or ""}', '行动优先'
    return value, '忠实原文'


def validate_edit(item: dict, text: str) -> str:
    if not isinstance(text, str):
        raise ValueError('请提供可核对的文字。')
    value = _clean(text)
    if not 1 <= len(value) <= EDIT_LIMIT:
        raise ValueError('改写不能为空或超过长度限制。')
    reject_secret(value)
    original = _clean(item['original'])
    suggested = _clean(item['suggested'])
    if value in (original, suggested):
        return value
    if item['id'] == 'summary' or item.get('section') in ('basic', 'education'):
        raise ValueError('这项只支持采纳或保留已有事实，请在职业档案确认新增资料。')
    original_clauses = _labeled_clauses(original)
    edited_clauses = _labeled_clauses(value)
    if original_clauses and sorted(original_clauses) == sorted(edited_clauses):
        return value
    if preserves_facts(original, value):
        return value
    raise ValueError('改写可能改变技术、成果、时间或个人贡献。请先到职业档案核实。')


def _rank_skill_list(original: str, requirements: list[dict]) -> str | None:
    match = SKILL_LIST.fullmatch(original)
    if not match:
        return None
    terms = [term.strip() for term in match['body'].split('、')]
    if not 2 <= len(terms) <= 8 or any(
        not SKILL_ELEMENT.fullmatch(term) or SKILL_QUALIFIER.search(term) for term in terms
    ):
        return None
    weights = {'requirement': 3, 'responsibility': 2, 'preference': 1}
    ranked = sorted(terms, key=lambda term: -sum(
        weights[row['priority']] for row in requirements if keyword_match(term, row['quote'])
    ))
    if ranked != terms:
        return match['prefix'] + '、'.join(ranked) + match['stop']
    return None


def _make_item(fact, section, state):
    body = fact['text']
    ranked_skills = _rank_skill_list(body, state['requirements']) if section == 'skills' else None
    if ranked_skills:
        suggestion, method = ranked_skills, '岗位技能优先'
    elif section in ('skills', 'projects', 'experience', 'other') and not _heading_fact(fact):
        suggestion, method = _rewrite(body)
    else:
        suggestion, method = body, '忠实原文'
    if method == '忠实原文':
        method = fact.get('group_method') or method
    fact_id = fact['fact_id']
    return {
        'id': f'fact-{fact_id}', 'section': section, 'original_order': fact_id,
        'heading': _heading_fact(fact) and section in ('projects', 'experience'),
        'original': body, 'suggested': suggestion, 'fact_ids': [fact_id],
        'evidence': _source_refs(fact, state['evidence'].get(fact_id, [])),
        'jd_evidence': list(dict.fromkeys(state['relevance']['quotes'].get(fact_id, [])))[:3],
        'method': method, 'diff': structured_diff(body, suggestion),
    }


def _summary(sections, state):
    score = state['relevance']['scores']
    viable = [
        item for section in sections if section['key'] in ('skills', 'projects', 'experience')
        for item in section['items'] if not item['heading'] and len(item['suggested']) <= 110
        and not CONTACT.search(item['suggested']) and score.get(item['fact_ids'][0], 0) > 0
    ]
    candidates = sorted(viable, key=lambda item: (-score[item['fact_ids'][0]], item['original_order']))
    existing = [fact for fact in state['facts'] if fact['category'] in ('basic', 'other')
                and PROFILE_TEXT.match(fact['text'])][:2]
    if not candidates and not existing:
        return None
    chosen = candidates[:2]
    original = '\n'.join(fact['text'] for fact in existing)
    body = '；'.join(item['suggested'].rstrip('；。') for item in chosen) + '。' if chosen else original
    evidence = [reference for item in chosen for reference in item['evidence']]
    for fact in existing:
        evidence.extend(_source_refs(fact, state['evidence'].get(fact['fact_id'], [])))
    return {
        'id': 'summary', 'section': 'profile', 'original_order': 0, 'heading': False,
        'original': original, 'suggested': body, 'method': '已确认事实摘录', 'diff': structured_diff(original, body),
        'fact_ids': list(dict.fromkeys(reference['fact_id'] for reference in evidence)),
        'evidence': evidence,
        'jd_evidence': list(dict.fromkeys(quote for item in chosen for quote in item['jd_evidence']))[:3],
    }


def _layout(state: GenerationState) -> GenerationState:
    sections = [
        {'key': key, 'title': title, 'items': [_make_item(fact, key, state) for fact in state['ranked'][key]]}
        for key, title in SECTION_NAMES.items() if state['ranked'].get(key)
    ]
    summary = _summary(sections, state)
    if summary:
        sections.insert(1 if sections and sections[0]['key'] == 'basic' else 0,
                        {'key': 'profile', 'title': SECTION_NAMES['profile'], 'items': [summary]})
    return {'sections': sections}


def render_resume(sections: list[dict], decisions: dict | None = None) -> str:
    """Preview suggestions by default. An explicit review map resolves each row independently."""
    blocks = []
    for section in sections:
        lines = []
        for item in section['items']:
            if decisions is None:
                value = item['suggested']
            else:
                row = decisions.get(item['id'], {})
                action = row.get('decision')
                if action == 'accepted':
                    value = item['suggested']
                elif action == 'edited':
                    value = validate_edit(item, row.get('text'))
                else:
                    value = item['original']
            if value:
                lines.append(value)
        if lines:
            if section['key'] != 'basic':
                lines.insert(0, section['title'])
            blocks.append('\n'.join(lines))
    return '\n\n'.join(blocks)


def _audit(state: GenerationState) -> GenerationState:
    ids = {row['fact_id'] for row in state['facts']}
    for section in state['sections']:
        for item in section['items']:
            if not set(item['fact_ids']) <= ids or not item['evidence']:
                raise ValueError('部分内容缺少档案证据，无法生成定制稿。')
            if item['id'] != 'summary':
                suggestion, _ = _rewrite(item['original'])
                ranked_skills = (_rank_skill_list(item['original'], state['requirements'])
                                 if section['key'] == 'skills' else None)
                if item['suggested'] not in (item['original'], suggestion, ranked_skills):
                    raise ValueError('部分表达改动未通过事实保护。')
    original = []
    prior = ''
    for fact in state['facts']:
        category = CATEGORIES[fact['category']]
        if category != prior and category != 'basic':
            original.append('\n' + SECTION_NAMES[category])
        original.append(fact['text'])
        prior = category
    return {'original_text': '\n'.join(original).strip(), 'suggested_text': render_resume(state['sections'])}


@lru_cache(maxsize=1)
def _workflow():
    graph = StateGraph(GenerationState)
    previous = START
    for label, node in (
        ('confirmed_facts', _intake), ('job_requirements', _analyze), ('rank_experience', _rank),
        ('write_resume', _layout), ('verify_grounding', _audit),
    ):
        graph.add_node(label, node)
        graph.add_edge(previous, label)
        previous = label
    graph.add_edge(previous, END)
    return graph.compile()


def _polish(draft, provider):
    for item in [item for section in draft['sections'] for item in section['items']
                 if item['section'] in ('projects', 'experience') and not item['heading']
                 and item['jd_evidence'] and not CONTACT.search(item['original'])][:4]:
        try:
            suggestion = validate_edit(item, provider({
                'text': item['original'], 'jd_evidence': item['jd_evidence'], 'method': item['method'],
            }))
        except (ValueError, RuntimeError, OSError):
            continue
        item.update(suggested=suggestion, diff=structured_diff(item['original'], suggestion))
    draft['suggested_text'] = render_resume(draft['sections'])


def generate_resume(job: dict, facts: list[dict], evidence: dict[int, list[dict]] | None = None, *,
                    provider: Callable[[dict], str] | None = None) -> dict:
    """Generate locally. The optional editor receives only individual matching excerpts."""
    with tracing_context(enabled=False):
        output = _workflow().invoke({'job': job, 'facts': facts, 'evidence': evidence or {}})
    draft = {key: output[key] for key in ('job', 'requirements', 'sections', 'original_text', 'suggested_text')}
    if not draft['suggested_text']:
        raise ValueError('当前已确认的资料还不足以生成简历，请补充至少一项教育、技能或经历。')
    if provider is not None:
        _polish(draft, provider)
    return draft
