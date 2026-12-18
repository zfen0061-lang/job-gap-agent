import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Literal
from time import perf_counter

from pydantic import Field, field_validator

from career_catalog import DEFAULT_SCORING, major_fields, ranking_profiles, role_terms, roles
from company_registry import load_registry, matches_company_type, recruitment_source
from jd_sources import INTERNSHIP, NOISE, Job, job_from_page
from job_discovery import opening_identity, company_name, job_source_metadata, official_detail, public_link
from report_features import (
    CHINESE_NUMBERS, DEGREES, DEGREE_WORDS, NUMBER_PATTERN, UPPER_LIMIT, WEEKLY,
    CandidateProfile, HardRequirement, StrictModel, eligibility_report, graduation_years,
    keyword_match, validate_requirement,
)
from skill_evidence import (
    GROUNDED_RELATED, MENTION_ONLY, NEGATED, PRACTICE_REQUIRED, READING, SUPPORT_WORK, assess_skill_evidence,
)

from .conditions import annotate_additional_requirements, annotate_conditions, annotate_student_status
from .discovery import DIRECT_TITLES, PUBLIC_TOPICS, career_title_pattern, discover_direction
from .recall import RELATED_ROLES, SearchSession
from .guidance import growth_plan
from .scoring import EVIDENCE_CREDIT, score_match
from .strategy import application_advice, application_strategy, source_status


LABELS = {key: topic for key, (topic, _) in PUBLIC_TOPICS.items()}
ROLE_MARKERS = {
    'agent': DIRECT_TITLES['agent'] + r'|RAG',
    'backend': r'后端|服务端|后台开发|back[ -]?end',
    'data': r'数据分析|数据挖掘|经营分析|商业分析|\bBI\b|Data Analyst|分析师',
    'product_ops': r'产品|运营|增长|product|operations',
    'test': r'测试|质量|test|quality|SDET',
    'software': r'研发|开发|工程|软件|engineer|developer',
}
ROLE_SKILLS = {
    'agent': ('LangGraph', 'LangChain', 'RAG', 'Agent Workflow', '大模型', 'Python'),
    'backend': ('FastAPI', 'Flask', 'Spring Boot', '接口开发', 'Redis', 'MySQL', 'PostgreSQL', 'Java', 'Go', '后端'),
    'data': ('SQL', 'Pandas', 'Tableau', 'Power BI', 'ETL', '数据分析', '数据清洗', '可视化', 'Excel'),
    'product_ops': ('产品运营', '需求分析', '竞品分析', '用户研究', '增长分析', 'A/B 测试', '内容运营', '数据分析'),
    'test': ('pytest', 'Playwright', '测试开发', '自动化测试', 'Selenium', '性能测试', '质量保障'),
    'software': ('Python', 'Java', 'Go', 'TypeScript', 'Git', 'Docker', 'JavaScript', 'Kubernetes'),
}
LEGACY_TERMS = tuple(dict.fromkeys(term for terms in ROLE_SKILLS.values() for term in terms))
LEGACY_ROLES = frozenset(ROLE_SKILLS)
ROLE_SKILLS.update({key: role_terms(role) for key, role in roles().items()})
ROLE_MARKERS.update({key: role['title_pattern'] for key, role in roles().items()})
LEGACY_TRANSFERS = {
    'agent': ('数据清洗', '接口开发', '自动化测试'),
    'backend': ('自动化测试', '数据清洗', '接口开发'),
    'data': ('风险建模', '信用评估', '财务分析', '指标拆解', '经营分析'),
    'product_ops': ('内容策划', '数据分析', '用户访谈', '活动策划', '品牌传播'),
    'test': ('质量复核', '工艺验证', '缺陷分析'),
    'software': ('自动化测试', '接口开发', '数据清洗'),
}
SPECIALIZED_TERMS = frozenset(term for role in roles().values()
                              for term in (*role_terms(role), *role['transferable'], *role.get('abilities', ())))
TERMS = tuple(dict.fromkeys((*LEGACY_TERMS, *sorted(SPECIALIZED_TERMS),
                            *(term for terms in LEGACY_TRANSFERS.values() for term in terms))))
TERM_ALIASES = {'大模型': ('大模型', 'LLM', '大语言模型'), '接口开发': ('接口开发', 'API 开发'),
                '后端': ('后端', '服务端', 'backend'), 'Agent Workflow': ('Agent Workflow', '智能体工作流', '智能体编排'),
                'RAG': ('RAG', '检索增强生成', 'retrieval augmented generation'),
                '风险建模': ('风险建模', 'risk modeling', 'risk modelling'),
                '合同审查': ('合同审查', 'contract review'), '临床数据管理': ('临床数据管理', 'clinical data management'),
                '审计底稿': ('审计底稿', 'audit workpapers'), '教学设计': ('教学设计', 'instructional design'),
                '本地化测试': ('本地化测试', 'localization testing'), '用户访谈': ('用户访谈', 'user interviews'),
                '需求分析': ('需求分析', 'requirements analysis'), '库存分析': ('库存分析', 'inventory analysis'),
                '供应商评估': ('供应商评估', 'supplier assessment'), '活动策划': ('活动策划', 'event planning'),
                '行业研究': ('行业研究', 'industry research'), '术语管理': ('术语管理', 'terminology management')}
TERM_ALIASES.update({
    '故障排查': ('故障排查', 'troubleshooting'),
    '系统部署': ('系统部署', 'system deployment', 'software deployment'),
    '统计分析': ('统计分析', 'statistical analysis'),
    '回归分析': ('回归分析', 'regression analysis'),
    '信用评估': ('信用评估', 'credit assessment', 'credit analysis'),
    '品牌策划': ('品牌策划', 'brand strategy', 'brand planning'),
    '媒介投放': ('媒介投放', '媒体投放', 'media buying', 'media planning'),
    '资料研究': ('资料研究', 'desk research', 'desk-based research'),
    '客户服务': ('客户服务', 'customer service', 'guest service'),
    '酒店运营': ('酒店运营', 'hotel operations'),
    '医学写作': ('医学写作', 'medical writing'),
    '临床试验协调': ('临床试验协调', 'clinical trial coordination', 'study coordination'),
    '实验设计': ('实验设计', 'experimental design', 'design of experiments'),
    '质量控制': ('质量控制', 'quality control'),
    '财务报表': ('财务报表', '財務報表', 'financial statements'),
})
PRACTICES = tuple(dict.fromkeys(term for role in ('data', 'product_ops', 'test') for term in ROLE_SKILLS[role]
                               if re.fullmatch(r'[\w/\s]*[\u4e00-\u9fff][\w/\s]*', term)))
WEIGHTS = {'core_skills': 30, 'projects': 25, 'responsibilities': 20, 'education': 10,
           'availability': 10, 'bonuses': 5}
DIMENSION_LABELS = dict(zip(WEIGHTS, ('核心技能', '项目经历', '职责实践', '学历及专业', '工作条件', '加分项')))
KNOWN = EVIDENCE_CREDIT
LOCATION = re.compile(r'(?:^|\n)\s*(?:工作地点|工作城市|办公地点|地点|location)\s*[:：]\s*([^\n。；]+)', re.I)
EMPLOYMENT = re.compile(r'招聘类型|工作性质|职位类型|岗位类型|employment type', re.I)
FULL_TIME = re.compile(r'全职|正式编制|全日制聘用|\bfull[ -]time\b', re.I)
SALARY = re.compile(
    r'(?<![\d,.])(?:USD|HKD|CNY|RMB|\$|¥|￥)?\s*(\d{1,7}(?:\.\d+)?)\s*([kK万]?)'
    r'\s*(?:[-–—至~～]\s*(\d{1,7}(?:\.\d+)?)\s*([kK万]?))?'
    r'\s*(?:元|人民币|RMB)?\s*[/／每]\s*(天|日|月|年|day|month|year)\b', re.I,
)
PRACTICE_LINE = re.compile(r'负责|参与|开展|执行|实施|完成|设计|开发|主导|建立|管理|通过|进行|输出|制定',
                           re.I)
UNRESTRICTED_LOCATION = re.compile(r'不限|全国|灵活|远程|混合办|多城市|多地|居家|待定|可协商|remote|hybrid|anywhere', re.I)
ALTERNATIVE_EDUCATION = re.compile(r'同等|等效|等同|\bequivalent\b', re.I)
CONFIRMED_FLAG = 'user_confirmed'
DOMAIN_ACTION = (r'开展|进行|执行|实施|完成|设计|主导|参与|承担|维护|撰写|建立|编制|绘制|审查|规划|'
                 r'评估|制定|交付|整理|制作|操作|优[化选]|运行|搭建|开发|记录|修订|复核|分析|'
                 r'(?<!未)(?<!未能)(?<!无法)(?<!计划)(?<!拟)实现(?=了?资料检索)|'
                 r'\b(?:performed|conducted|drafted|designed|prepared|implemented|built|delivered|created)\b')
NON_PRACTICE = re.compile(r'^(?:团队|项目组|公司|其他同事|the team\b)|拟开展|拟负责|希望|准备|介绍|学习资料|培训课件', re.I)


class CareerPreferences(StrictModel):
    directions: list[str] = Field(default_factory=list, max_length=6)
    excluded_directions: list[str] = Field(default_factory=list, max_length=len(ROLE_SKILLS))
    scoring_version: str | None = None
    industries: list[str] = Field(default_factory=list, max_length=10)
    company_types: list[str] = Field(default_factory=list, max_length=15)
    company_id: str | None = Field(default=None, pattern=r'^[a-z0-9][a-z0-9_-]{0,79}$')
    expand_regions: bool = False
    include_related: bool = False
    cross_discipline: bool | None = None
    travel: bool | None = None
    remote: bool | None = None
    relocation: bool | None = None
    employment_type: Literal['internship', 'full_time'] | None = None
    skills: list[str] = Field(default_factory=list, max_length=20)
    salary_min: int | None = Field(default=None, ge=1, le=20_000_000)
    salary_unit: Literal['day', 'month', 'year'] | None = None

    @field_validator('directions', 'excluded_directions')
    @classmethod
    def known_directions(cls, values):
        if any(value not in ROLE_SKILLS for value in values):
            raise ValueError('请选择职业词典中的求职方向。')
        return list(dict.fromkeys(values))

    @field_validator('scoring_version')
    @classmethod
    def known_scoring(cls, value):
        if value is not None and value not in ranking_profiles():
            raise ValueError('岗位评分版本无效。')
        return value


def _ref(fact: dict, quote: str, state: str) -> dict:
    result = {
        'fact_id': fact['fact_id'], 'project': fact.get('project_name') or fact.get('experience', ''),
        'project_id': fact.get('project_id'),
        'category': fact['category'], 'evidence': quote, 'status': state, 'source_id': fact.get('source_id'),
        'source_filename': fact.get('source_filename'), 'source_line': fact.get('source_line'),
        'source_quote': fact.get('source_quote'), 'revision': fact.get('revision'),
    }
    return result


def _mentions(term: str, text: str) -> bool:
    return any(keyword_match(alias, text) for alias in TERM_ALIASES.get(term, (term,)))


class EvidenceIndex:
    def __init__(self, facts):
        self.facts = [fact for fact in facts if fact.get('status') == CONFIRMED_FLAG
                      and isinstance(fact.get('fact_id'), int) and isinstance(fact.get('text'), str)]
        self.cache = {}

    def for_term(self, term: str, *, expanded=False) -> list[dict]:
        key = term, expanded
        if key not in self.cache:
            results = []
            for fact in self.facts:
                category = fact['category']
                if category not in ('project', 'work', 'internship', 'skill'):
                    continue
                text = fact['text']
                if not _mentions(term, text) and term not in ('RAG', 'Agent Workflow', '接口开发'):
                    continue
                excerpt = ('技能\n' if category == 'skill' else '') + text
                evidence = max((assess_skill_evidence(alias, excerpt) for alias in TERM_ALIASES.get(term, (term,))),
                               key=lambda result: (KNOWN.get(result.state, 0), result.reason in GROUNDED_RELATED))
                if evidence.state in ('demonstrated', 'declared') or evidence.reason in GROUNDED_RELATED:
                    results.append(_ref(fact, evidence.quote, evidence.state))
                elif category != 'skill':
                    term_pattern = '|'.join(re.escape(alias) for alias in TERM_ALIASES.get(term, (term,)))
                    if expanded and term in SPECIALIZED_TERMS:
                        pattern = (rf'(?:{DOMAIN_ACTION})\s*(?:了|过|全部|一套|一份|一项|相关)?\s*(?:{term_pattern})'
                                   rf'|(?:使用|采用|通过|用|\busing)\s*(?:{term_pattern})'
                                   rf'[^。；,，]{{0,20}}(?:{DOMAIN_ACTION})')
                    elif term in PRACTICES:
                        pattern = rf'(?:开展|进行|执行|实施|完成|设计|负责|主导|参与|承担|维护)[^：:]{{0,10}}(?:{term_pattern})'
                    else:
                        pattern = (rf'(?:开发|编写|实现|维护|部署|集成|重构|优化)\s*(?:了|过|已有)?\s*(?:{term_pattern})'
                                   r'\s*(?:API|接口|服务|模块|系统|工作流|脚本|应用|数据|工具|项目|程序)')
                    for sentence in re.split(r'[，,。；;\n]', text):
                        if (re.search(pattern, sentence, re.I)
                                and not (NEGATED.search(sentence) or MENTION_ONLY.search(sentence)
                                or READING.search(sentence) or NON_PRACTICE.search(sentence.strip()))):
                            results.append(_ref(fact, sentence, 'related' if SUPPORT_WORK.search(sentence) else 'demonstrated'))
                            break
            self.cache[key] = sorted(results, key=lambda item: -KNOWN[item['status']])
        return self.cache[key]


def _pick_directions(index: EvidenceIndex, preferences: CareerPreferences, profile: CandidateProfile) -> list[dict]:
    explicit = set(preferences.directions)
    expanded = preferences.scoring_version is not None or bool(explicit - LEGACY_ROLES)
    excluded = set(preferences.excluded_directions) - explicit
    major_rows = _major_rows(profile, index) if expanded else []
    results = []
    for direction, terms in ROLE_SKILLS.items():
        if direction in excluded or explicit and direction not in explicit or not expanded and direction not in LEGACY_ROLES:
            continue
        evidence = {}
        catalog_role = roles().get(direction)
        role_specific = catalog_role['skills'] if catalog_role else terms
        transferable = catalog_role['transferable'] if catalog_role else LEGACY_TRANSFERS.get(direction, ())
        relevant_major = next((row for row in major_rows if direction in row['directions']), None)
        coursework = next((fact for fact in index.facts if expanded and fact['category'] == 'education'
                           and re.search(r'课程|coursework|studied', fact['text'], re.I)
                           and any(_mentions(term, fact['text']) for term in role_specific)), None)
        matched_core = False
        for term in dict.fromkeys((*terms, *(transferable if expanded else ()))):
            hits = index.for_term(term, expanded=expanded)
            if hits:
                best = hits[0]
                if direction == 'agent' and term == 'Python':
                    continue
                matched_core |= term in role_specific and best['status'] in ('demonstrated', 'declared')
                previous = evidence.get(best['fact_id'])
                if previous is None or KNOWN[best['status']] > KNOWN[previous['status']]:
                    evidence[best['fact_id']] = best
        confidence = sum(KNOWN[item['status']] for item in evidence.values())
        if (direction in explicit or (confidence >= .5 and (
                not expanded or matched_core or relevant_major is not None and confidence >= 1)) or coursework):
            if coursework and not evidence:
                evidence[coursework['fact_id']] = _ref(coursework, coursework['text'], 'related')
            row = {'id': direction, 'label': LABELS[direction], 'evidence': list(evidence.values())[:3],
                   'confidence': confidence, 'selected': direction in explicit}
            if expanded:
                row['major'] = relevant_major
                row['reason'] = ('由你选择' if direction in explicit else '有岗位方向对应的已确认技能或项目证据'
                                 if matched_core else '课程原文支持探索这个方向，仍需补充实践依据'
                                 if coursework else '已确认专业与可迁移经历共同支持该方向')
            results.append(row)
    return sorted(results, key=lambda item: -item['confidence'])[:(6 if explicit or expanded else 4)]


def career_directions(facts, preferences: CareerPreferences | None = None, profile: CandidateProfile | None = None) -> list[dict]:
    return _pick_directions(EvidenceIndex(facts), preferences or CareerPreferences(), profile or CandidateProfile())


def _major_rows(profile, index):
    if profile.major:
        return [{**area, 'source': 'manual', 'facts': []} for area in major_fields(profile.major)] or [
            {'name': profile.major, 'group': '自定义专业', 'directions': [], 'source': 'manual', 'facts': []}]
    rows = {}
    for fact in index.facts:
        if fact['category'] == 'education':
            detected = major_fields(fact['text'])
            custom = re.search(r'(?:^|[，,；;])\s*(?:专业|Major)\s*[:：]\s*([^，,；;\n]{2,80})', fact['text'], re.I)
            if custom and not detected:
                detected = ({'name': custom[1].strip(), 'group': '自定义专业', 'directions': []},)
            for area in detected:
                row = rows.setdefault(area['name'], {**area, 'source': 'confirmed_archive', 'facts': []})
                row['facts'].append(_ref(fact, fact['text'], 'declared'))
    return list(rows.values())


def career_portrait(facts, profile, preferences):
    index = EvidenceIndex(facts)
    candidate = _candidate_conditions(profile, index, expanded=True)
    sections = {category: [_ref(fact, fact['text'], 'declared') for fact in index.facts
                           if fact['category'] == category][:8]
                for category in ('education', 'work', 'internship', 'project', 'skill')}
    capability_markers = {
        'languages': r'英语|日语|法语|德语|粤语|普通话|母语|IELTS|TOEFL|CET-[46]|语言能力',
        'credentials': r'证书|资格证|通过.{0,12}考试|certific(?:ate|ation)|执业资格|资质',
        'portfolio': r'作品集|个人作品|示范作品|portfolio|公开视频|已发布作品',
    }
    return {'confirmed_count': len(index.facts), 'degree': candidate.degree,
            'graduation_year': candidate.graduation_year, 'majors': _major_rows(profile, index),
            'education_profile': {key: getattr(candidate, key) for key in (
                'school_name', 'school_country', 'degree_name', 'graduation_month', 'degree_origin',
                'institution_type', 'academic_track', 'career_stage', 'experience_years'
            )},
            'sections': sections, 'preferences': {'directions': preferences.directions,
                                                   'employment_type': preferences.employment_type},
            'capabilities': {
                name: [_ref(fact, fact['text'], 'declared') for fact in index.facts
                       if re.search(pattern, fact['text'], re.I) and not NEGATED.search(fact['text'])][:8]
                for name, pattern in capability_markers.items()
            },
            'directions': _pick_directions(index, preferences, profile)}


def _clauses(jd: str) -> list[str]:
    return [line.strip() for line in re.split(r'[。；;\n]+', jd) if line.strip()][:300]


def _candidate_conditions(profile: CandidateProfile, index: EvidenceIndex, *, expanded=False) -> CandidateProfile:
    edu = [fact['text'] for fact in index.facts if fact['category'] == 'education'
           and not re.search(r'计划报考|准备报考|准备专升本|待入学|planning to apply', fact['text'], re.I)]
    degrees = {degree for degree, pattern in DEGREE_WORDS.items() if any(re.search(pattern, item, re.I) for item in edu)}
    # A date attached to a prior degree cannot establish the graduation year of a
    # different degree selected in the profile, e.g. a vocational-to-bachelor track.
    level = profile.degree
    cohort_facts = [item for item in edu if not level or re.search(DEGREE_WORDS[level], item, re.I)
                    or not any(re.search(pattern, item, re.I) for pattern in DEGREE_WORDS.values())]
    cohorts = set().union(*(graduation_years(item) for item in cohort_facts))
    update = {}
    if profile.degree is None and len(degrees) == 1:
        update['degree'] = next(iter(degrees))
    if profile.graduation_year is None and len(cohorts) == 1:
        update['graduation_year'] = int(next(iter(cohorts)))
    if expanded and not profile.major and len(majors := _major_rows(profile, index)) == 1:
        update['major'] = majors[0]['name']
    if expanded and not profile.school_name:
        named = {match[1].strip() for item in edu if (match := re.search(
            r'(?:学校|院校|School|University)\s*[:：]\s*([^，,；;\n]{2,100})', item, re.I))}
        if len(named) == 1:
            update['school_name'] = named.pop()
    return profile.model_copy(update=update)


def _requirements(job: Job, lines: list[str], location: str) -> list[HardRequirement]:
    candidates = {}

    def add(kind, values, number):
        requirement = HardRequirement(job_id=1, kind=kind, values=values, jd_evidence_id=number)
        try:
            validate_requirement(requirement, lines[number - 1], jd_text=job.text)
        except ValueError:
            return
        candidates.setdefault(kind, []).append(requirement)

    for number, line in enumerate(lines, 1):
        if (not ALTERNATIVE_EDUCATION.search(job.text)
                and re.search(r'及以上|以上学历|至少|\bat least\b|\bor higher\b', line, re.I)):
            degrees = [name for name, pattern in DEGREE_WORDS.items() if re.search(pattern, line, re.I)]
            if len(degrees) == 1 and '学历不限' not in line:
                add('degree', degrees, number)
        years = sorted(graduation_years(line))
        if years:
            add('graduation_year', years, number)
        if location and location in line and LOCATION.match(line) and not UNRESTRICTED_LOCATION.search(location):
            places = [part.strip() for part in re.split(r'、|/|／|，|,|或', location) if part.strip()]
            if 0 < len(places) <= 8 and all(re.fullmatch(r'[\u4e00-\u9fff]{2,8}', part) for part in places):
                add('cities', places, number)
        for kind, unit, context in (
            ('days_per_week', r'天|日|days?', WEEKLY),
            ('months', r'个?月|months?', INTERNSHIP),
        ):
            if not context.search(line) or UPPER_LIMIT.search(line):
                continue
            amount = re.search(rf'{NUMBER_PATTERN}\s*(?:[-–—~～至到]\s*\d{{1,2}}\s*)?(?:{unit})', line, re.I)
            if amount:
                value = amount[1]
                add(kind, [str(int(value) if value.isascii() else CHINESE_NUMBERS.get(value, 10))], number)
    return [entries[0] for entries in candidates.values() if len({tuple(entry.values) for entry in entries}) == 1]


def _verified(job: Job, link: str | None) -> str:
    if job.retrieval == 'expired' or (link and job.retrieval != 'official-search' and NOISE.search(job.text)):
        return 'expired'
    if link and official_detail(link) and job.retrieval in (
        'tencent-json', 'baidu-page-json', 'fetch', 'verified-fetch', 'greenhouse-json',
        'official-page-json', 'official-page-html', 'smartrecruiters-json', 'lever-json', 'workday-json',
    ):
        if job_from_page(link, job.title, job.text, job.retrieval):
            return 'verified'
    return 'pending'


def _dimension_scores(required, bonus, projects, practices, eligibility, major_score) -> dict:
    def ratio(items, track):
        return round(sum(max((KNOWN[ref['status']] for ref in track(item)), default=0) for item in items)
                     / len(items), 3) if items else None

    def conditions(kinds):
        states = [entry['status'] for entry in eligibility['conditions'] if entry['label'] in kinds and entry['jd_evidence']]
        if '不符合' in states:
            return 0
        if not states or '待确认' in states:
            return None
        return 1

    degree_score = conditions(('学历', '毕业届次'))
    education_scores = [score for score in (degree_score, major_score) if score is not None]
    values = {
        'core_skills': ratio(required, lambda item: item['facts']),
        'projects': ratio(required, lambda item: projects.get(item['skill'], [])),
        'responsibilities': ratio(practices, lambda item: item['facts']),
        'education': round(sum(education_scores) / len(education_scores), 3) if education_scores else None,
        'availability': conditions(('工作地点', '每周出勤', '实习时长')),
        'bonuses': ratio(bonus, lambda item: item['facts']),
    }
    return {key: {'label': DIMENSION_LABELS[key], 'weight': weight, 'score': values[key],
                  'points': round(weight * values[key], 1) if values[key] is not None else None}
            for key, weight in WEIGHTS.items()}


def _preference_evidence(job, location, employment_type, profile, preferences, salary, direction, registered):
    checks = []
    if preferences.directions and direction:
        checks.append({'field': 'direction', 'matches': direction in preferences.directions, 'jd_evidence': job.title})
    if preferences.employment_type:
        checks.append({'field': 'employment_type', 'matches': (
            preferences.employment_type == employment_type if employment_type else None
        ), 'jd_evidence': job.title if employment_type else ''})
    if profile.cities:
        matches = None
        if location and not UNRESTRICTED_LOCATION.search(location):
            matches = any(city.strip() and city.strip() in location for city in profile.cities)
        checks.append({'field': 'location', 'matches': matches, 'jd_evidence': location})
    if preferences.industries:
        industry = registered[0].industry if registered else None
        checks.append({'field': 'industry', 'matches': (
            any(keyword_match(term.strip(), industry) for term in preferences.industries) if industry else None
        ), 'registered_industry': industry, 'source_url': registered[1].evidence_url if registered else None})
    if preferences.company_types:
        category = matches_company_type(registered[0], preferences.company_types) if registered else None
        checks.append({'field': 'company_type', 'matches': category,
                       'source_url': registered[1].evidence_url if registered else None, 'jd_evidence': ''})
    lines = _clauses(job.text)
    for field, setting, positive, negative in (
        ('remote', preferences.remote, r'支持远程|接受远程|fully remote|remote-friendly', r'不支持远程|only on.site|on.site required'),
        ('travel', preferences.travel, r'需出差|需要出差|travel is required|must travel', r'无需出差|no travel required'),
        ('relocation', preferences.relocation, r'需异地|必须搬迁|relocation required|must relocate', r'无需搬迁|no relocation required'),
    ):
        if setting is None:
            continue
        quote = next((line for line in lines if re.search(positive+'|'+negative, line, re.I)), '')
        policy = None if not quote else not bool(re.search(negative, quote, re.I))
        match = None if policy is None else policy == setting if field == 'remote' else setting or not policy
        checks.append({'field': field, 'matches': match, 'jd_evidence': quote})
    for term in preferences.skills:
        term = term.strip()
        if not term:
            continue
        quote = next((line for line in _clauses(job.text) if keyword_match(term, line)), '')
        checks.append({'field': 'skill_interest', 'matches': True if quote else None, 'jd_evidence': quote})
    if preferences.salary_min and preferences.salary_unit:
        result = None
        if salary and not re.search(r'USD|HKD|\$', salary[0], re.I):
            base, unit_base, upper, unit_upper, period = salary.groups()
            period = {'天': 'day', '日': 'day', '月': 'month', '年': 'year'}.get(period, period.lower())
            if period == preferences.salary_unit:
                maximum = float(upper or base) * {'k': 1000, '万': 10000}.get((unit_upper or unit_base).lower(), 1)
                result = maximum >= preferences.salary_min
        checks.append({'field': 'salary', 'matches': result, 'jd_evidence': salary[0] if salary else ''})
    return checks


def _transfer_evidence(direction, index, lines):
    role = roles().get(direction)
    transfer = role['transferable'] if role else LEGACY_TRANSFERS.get(direction, ())
    return [
        {'skill': skill, 'jd_evidence': quote, 'facts': hits[:3]}
        for skill in transfer
        if (quote := next((line for line in lines if _mentions(skill, line)), ''))
        and (hits := [ref for ref in index.for_term(skill, expanded=True) if ref['status'] == 'demonstrated'])
    ]


def _analyze(job, index, profile, preferences, checked_at, direction=None):
    if direction is None and preferences.scoring_version:
        direction = next((role for role in (preferences.directions or [*roles(), *ROLE_SKILLS])
                          if re.search(ROLE_MARKERS[role], job.title, re.I)), None)
    version = preferences.scoring_version or (DEFAULT_SCORING if direction in roles() else None)
    expanded = version is not None
    lines = _clauses(job.text)
    location = next((match.group(1).strip() for line in lines if (match := LOCATION.match(line))), '')
    link = official_detail(job.url) or public_link(job.url) if job.url else None
    type_info = ' '.join((job.title, *(line for line in lines if EMPLOYMENT.search(line))))
    if INTERNSHIP.search(type_info) or '/INTERN/' in (link or '').upper():
        employment_type = 'internship'
    elif FULL_TIME.search(type_info) or '/SOCIAL/' in (link or '').upper():
        employment_type = 'full_time'
    else:
        employment_type = None
    derived_profile = _candidate_conditions(profile, index, expanded=expanded)
    eligibility = eligibility_report([job], _requirements(job, lines, location), [lines], derived_profile)[0]
    annotate_conditions(eligibility, lines, derived_profile, expanded=expanded)
    education_facts = [fact for fact in index.facts if fact['category'] == 'education']
    if expanded:
        annotate_student_status(eligibility, lines, [_ref(fact, fact['text'], 'declared') for fact in education_facts])
        annotate_additional_requirements(eligibility, lines)
    for condition in eligibility['conditions']:
        if condition['label'] == '学历' and derived_profile.degree and not profile.degree:
            word = DEGREE_WORDS[derived_profile.degree]
            condition['facts'] = [_ref(fact, fact['text'], 'demonstrated') for fact in education_facts
                                  if re.search(word, fact['text'], re.I)][:3]
        if condition['label'] == '毕业届次' and derived_profile.graduation_year and not profile.graduation_year:
            year = str(derived_profile.graduation_year)
            condition['facts'] = [_ref(fact, fact['text'], 'demonstrated') for fact in education_facts
                                  if year in graduation_years(fact['text'])][:3]
        if expanded and condition['label'] == '专业' and derived_profile.major and not profile.major:
            condition['facts'] = [ref for row in _major_rows(profile, index) for ref in row['facts']][:3]
    if preferences.employment_type and employment_type and preferences.employment_type != employment_type:
        eligibility['conditions'].append({'label': '岗位类型', 'status': '不符合', 'required': employment_type,
                                          'candidate': preferences.employment_type, 'jd_evidence': job.title, 'reason': 'checked'})
        eligibility['status'] = '不符合已披露条件'
    good, bonus, responsibilities, projects, weak_evidence = [], [], [], {}, {}
    for skill in TERMS if expanded else LEGACY_TERMS:
        rows = [line for line in lines if _mentions(skill, line)]
        if expanded:
            rows = [line for line in rows if not re.search(r'无需|不要求|不限技能|not required|not necessary', line, re.I)]
        if not rows:
            continue
        requirement = [line for line in rows if not re.search(r'优先|加分|preferred|nice.to.have', line, re.I)]
        jd_evidence = (requirement or rows)[0]
        hits = index.for_term(skill, expanded=expanded)
        if expanded:
            weak_evidence[skill] = [hit for hit in hits if hit['status'] != 'demonstrated'][:3]
        if PRACTICE_REQUIRED.search(jd_evidence):
            hits = [hit for hit in hits if hit['status'] == 'demonstrated']
        record = {'skill': skill, 'jd_evidence': jd_evidence, 'facts': hits[:3]}
        (good if requirement else bonus).append(record)
        projects[skill] = [hit for hit in hits if hit['category'] == 'project' and hit['status'] == 'demonstrated'][:3]
        if any(PRACTICE_LINE.search(line) for line in rows):
            responsibilities.append({**record, 'facts': [hit for hit in hits if hit['category'] != 'skill'
                                                         and hit['status'] == 'demonstrated'][:3]})
    major_quote = next((line for line in lines if '专业' in line and re.search(r'计算机|软件工程|数据科学|统计学|市场营销|信息系统', line)), '')
    majors = [value for value in ('计算机', '软件工程', '数据科学', '统计学', '市场营销', '信息系统')
              if value in major_quote]
    major_facts = [_ref(fact, fact['text'], 'demonstrated') for fact in index.facts
                   if fact['category'] == 'education' and any(keyword_match(major, fact['text']) for major in majors)]
    dimensions = _dimension_scores(good, bonus, projects, responsibilities, eligibility, 1 if major_facts else None)
    dimensions['education']['jd_evidence'] = major_quote
    dimensions['education']['facts'] = major_facts[:3]
    matched = [record for record in good + bonus if record['facts']]
    gaps = [{'skill': record['skill'], 'jd_evidence': record['jd_evidence'], 'status': '暂无已确认的能力证据'}
            for record in good if not record['facts']]
    company = company_name(link)
    preference_count = sum(bool(keyword_match(word.strip(), job.title + '\n' + job.text))
                           for word in preferences.industries + preferences.skills if word.strip())
    salary = next((match for line in lines if re.search(r'薪资|工资|薪酬|salary|pay range|报酬|补贴|[元万kK]\s*[/／]', line, re.I)
                   and (match := SALARY.search(line))), None)
    if salary and preferences.salary_min and preferences.salary_unit and not re.search(r'USD|HKD|\$', salary[0], re.I):
        base, unit_base, upper, unit_upper, period = salary.groups()
        salary_unit = {'天': 'day', '日': 'day', '月': 'month', '年': 'year'}.get(period, period.lower())
        maximum = float(upper or base) * {'k': 1000, '万': 10000}.get((unit_upper or unit_base).lower(), 1)
        if salary_unit == preferences.salary_unit and maximum >= preferences.salary_min:
            preference_count += 1
    why = [f"{record['skill']} 与已确认档案的证据对应。" for record in matched[:3]]
    if not why:
        why.append('目前没有找到可用于此岗位的已确认匹配证据。')
    verification = _verified(job, link)
    source_info = job_source_metadata(job)
    if verification == 'expired' and link and official_detail(link):
        source_info['source_type'] = 'official'
    registered = recruitment_source(link) if link and source_info['source_type'] == 'official' else None
    if registered:
        company_id, entry = registered[0].company_id, registered[1]
        source_info.update(company_id=company_id, source_grade=entry.grade, source_scope=entry.scope,
                           recruiting_group=registered[0].recruiting_group, source_evidence_url=entry.evidence_url)
        source_info.update(company_category=registered[0].category, company_size=registered[0].company_size)
    skills_with_practice = sum(any(ref['status'] == 'demonstrated' for ref in record['facts']) for record in good)
    if eligibility['status'] == '不符合已披露条件' or not matched:
        tier = None
    elif len(gaps) == 0 and skills_with_practice and eligibility['status'] != '待确认':
        tier = '匹配岗位'
    elif gaps:
        tier = '冲刺岗位'
    else:
        tier = '机会型岗位'
    verified_note = {
        'tencent-json': '本次从腾讯官方招聘接口核验 JD。原始招聘链接的访问状态以招聘页面为准。',
        'greenhouse-json': '本次从雇主委托的公开 Greenhouse 接口核验 JD。',
        'workday-json': '已通过雇主公开 Workday 接口核对 JD 及申请状态。',
    }.get(job.retrieval, '本次已取得官方页面和可核对的 JD 原文。')
    result = {'title': job.title, 'company': company, 'location': location, 'employment_type': employment_type,
            'url': link, 'jd': job.text, 'checked_at': checked_at, **source_info,
            'verification': verification, 'eligibility': eligibility, 'recommendation_tier': tier,
            'salary': salary.group(0).strip() if salary else None,
            'requirements': {row['field']: row for row in eligibility['conditions'] if row.get('field')},
            'skill_requirements': [{'skill': row['skill'], 'jd_evidence': row['jd_evidence'],
                                    'priority': priority} for priority, set_of_skills in (
                                        ('required', good), ('preferred', bonus)
                                    ) for row in set_of_skills],
            'verification_note': {
                'verified': verified_note,
                'pending': '本次无法自动读取可核对的岗位正文，请打开原始招聘链接。' if not job.text.strip()
                else '有待核对招聘页面或在招状态。',
                'expired': '来源显示已结束招聘或职位失效。',
            }[verification],
            'score': round(sum(item['points'] or 0 for item in dimensions.values()), 1),
            'known_weight': sum(item['weight'] for item in dimensions.values() if item['score'] is not None),
            'dimensions': dimensions, 'matched': matched, 'project_matches': [
                {**record, 'facts': projects[record['skill']]} for record in good + bonus if projects[record['skill']]
              ], 'experience_matches': [
                  {**record, 'facts': [ref for ref in record['facts'] if ref['category'] in ('work', 'internship')]}
                  for record in matched if any(ref['category'] in ('work', 'internship') for ref in record['facts'])
              ], 'gaps': gaps, 'why': why, 'preference_matches': preference_count}
    if expanded:
        checks = _preference_evidence(job, location, employment_type, profile, preferences,
                                      salary if verification == 'verified' else None, direction, registered)
        transferable = _transfer_evidence(direction, index, lines)
        result['target_direction'] = direction
        result['career_match'] = score_match(version, good, eligibility, preference_checks=checks, transferable=transferable)
        needs = [{**gap, 'facts': weak_evidence[gap['skill']],
                  'status': '有相关自述或经历，仍需补充实际证据' if weak_evidence[gap['skill']] else '档案暂未体现，能力待核实'}
                 for gap in gaps]
        result['growth_plan'] = growth_plan(direction, needs, transferable)
        result['salary'] = result['salary'] if verification == 'verified' else None
        result['source_status'] = source_status(registered, verification, job.text)
        result['application_strategy'] = application_strategy(good, needs, transferable, eligibility, verification)
        result['application_advice'] = application_advice(result)
    return result


def analyze_job(job: Job, facts, *, profile: CandidateProfile | None = None,
                preferences: CareerPreferences | None = None, checked_at: str | None = None) -> dict:
    return _analyze(job, EvidenceIndex(facts), profile or CandidateProfile(), _effective_preferences(preferences),
                    checked_at or datetime.now(timezone.utc).isoformat())


def _effective_preferences(preferences):
    options = preferences or CareerPreferences()
    if options.scoring_version is None and set(options.directions) - LEGACY_ROLES:
        return options.model_copy(update={'scoring_version': DEFAULT_SCORING})
    return options


def _related_direction(index, preferences, profile, directions):
    if preferences.cross_discipline is False or len(directions) != 1:
        return None
    primary = directions[0]['id']
    related = RELATED_ROLES.get(primary, ())
    if not related:
        return None
    inferred = _pick_directions(index, preferences.model_copy(update={'directions': []}), profile)
    candidates = {row['id']: row for row in inferred}
    for area in _major_rows(profile, index):
        for role in area['directions']:
            candidates.setdefault(role, {'id': role, 'label': LABELS[role], 'confidence': 0,
                                         'evidence': area['facts'], 'selected': False,
                                         'reason': '专业原文支持探索相近方向，仍需核对岗位实践。'})
    rows = [candidates[role] for role in related if role in candidates and role not in preferences.excluded_directions
            and candidates[role]['evidence']]
    return max(rows, key=lambda row: row['confidence'], default=None)


def _search_summary(trace, output, decisions, alternative):
    entries = {}
    for row in trace:
        if row['stage'] in ('source_entry', 'official_api') and row.get('company'):
            key = (row['company'], row.get('entry_url') or row['host'])
            entries.setdefault(key, {'company': row['company'], 'location': key[1]})
    failures = Counter((row.get('company') or row.get('host') or '公开搜索', row['status'])
                       for row in trace if row['status'].startswith(('http_', 'failed', 'quota', 'limited'))
                       or row['status'] in ('transport_error', 'body_limit', 'page_unavailable', 'timeout', 'tls_error'))
    counts = Counter(row['state'] for row in decisions)
    selected = {key for row in trace if row['stage'] == 'registry' for key in row.get('company_ids', [])}
    jd_sources = {owner[0].company_id for row in decisions if row['verified_jd'] and row['url']
                  and (owner := recruitment_source(row['url']))}
    source_events = [row for row in trace if row.get('company_id')]
    requested = {row['company_id'] for row in source_events if row['stage'] in (
        'listing_transport', 'api_transport', 'detail_transport', 'detail_request') and row['status'] != 'cache_hit'}
    entry_read = {row['company_id'] for row in source_events
                  if (row['stage'], row['status']) in {
                      ('official_site', 'read'), ('official_site', 'redirect_read'), ('official_site', 'cache_hit'),
                      ('official_api', 'read'), ('official_api', 'no_openings'), ('official_api', 'no_relevant_titles'),
                      ('api_transport', 'ok'), ('entry_read', 'read'),
                  }}
    found_postings = jd_sources | {row['company_id'] for row in source_events
                                  if row['stage'] in ('listing', 'official_api', 'api_parse')
                                  and (row.get('matched_links', 0) or row['stage'] == 'listing' and row['output'])}
    failed = {row['company_id'] for row in source_events if row['status'].startswith(('http_', 'failed'))
              or row['status'] in ('transport_error', 'body_limit', 'page_unavailable', 'timeout',
                                   'tls_error', 'network_or_size_limit', 'invalid_payload', 'unreadable')}
    total = len(load_registry(reviewed=True))
    observed = any(row['stage'] == 'registry' for row in trace)
    scope = {'total': total, 'selected': len(selected), 'requested': len(requested),
             'entry_read': len(entry_read), 'postings': len(found_postings), 'jd': len(jd_sources),
             'failed': len(failed - jd_sources), 'not_selected': total - len(selected)} if observed else None
    return {'entries': list(entries.values()), 'company_count': len({key[0] for key in entries}),
            'jd_read': len({row['url'] for row in decisions if row['verified_jd']}),
            'reasons': dict(counts),
            'sources_to_check': [{'name': name, 'status': status, 'count': count}
                                 for (name, status), count in failures.most_common(12)],
            'related': alternative, 'manual_jd': not output['results'],
            'raw_candidates': sum(row['input'] for row in trace if row['stage'] == 'candidate_merge'),
            'public_search_requests': sum(row['input'] for row in trace if row['stage'] == 'public_search'),
            'scope': scope,
            'candidates': decisions}


def recommend_from_profile(facts, source=None, *, profile: CandidateProfile | None = None,
                           preferences: CareerPreferences | None = None, discover=None, search_neighbors=True,
                           always_search_neighbors=False) -> dict:
    started = perf_counter()
    index = EvidenceIndex(facts)
    preferences = _effective_preferences(preferences)
    profile = profile or CandidateProfile()
    directions = _pick_directions(index, preferences, profile)
    output = {'directions': directions, 'results': [], 'excluded': [], 'pending': [], 'expired': [], 'notices': []}
    trace = []
    if preferences.scoring_version:
        output['search_trace'] = trace
        output['explore'] = []
        trace.append({'stage': 'profile', 'status': 'selected' if directions else 'no_direction',
                      'input': len(index.facts), 'output': len(directions),
                      'ms': round((perf_counter() - started) * 1000)})
    if not directions:
        output['notices'].append('先确认一项技能或实践，或选择希望搜索的方向。')
        return output
    ranks, seen, decisions = [], set(), []
    fetched_at = datetime.now(timezone.utc).isoformat()
    session = SearchSession() if preferences.scoring_version and discover is None else None
    candidate = _candidate_conditions(profile, index, expanded=True)
    early = (candidate.degree in ('vocational', 'associate') or profile.career_stage in ('student', 'new_graduate')
             or preferences.employment_type == 'internship'
             or (candidate.graduation_year is not None
                 and abs(candidate.graduation_year - datetime.now(timezone.utc).year) <= 1))
    alternative = _related_direction(index, preferences, profile, directions) if preferences.scoring_version else None

    def lookup(direction, secondary=False):
        role = direction['id']
        expanded = preferences.scoring_version is not None or role not in LEGACY_ROLES
        terms = tuple(term for term in ROLE_SKILLS[role] if index.for_term(term, expanded=expanded))[:2]
        if discover is not None:
            return discover(role, terms, preferences.employment_type)
        debug = {'trace': trace, 'preferred_scope': 'global' if profile.degree_origin == 'overseas' else None} if expanded else {}
        if session:
            debug.update(session=session, secondary=secondary, early=early)
        if expanded and (preferences.industries or preferences.company_types):
            debug.update(industries=tuple(preferences.industries), company_types=tuple(preferences.company_types))
        if expanded and preferences.company_id:
            debug['company_id'] = preferences.company_id
        return discover_direction(source, role, terms, preferences.employment_type, registry=True,
                                  cities=() if preferences.expand_regions else tuple(profile.cities), expanded=expanded, **debug)

    if discover is None and len(directions) > 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            discoveries = list(pool.map(lookup, directions))
    else:
        discoveries = [lookup(direction) for direction in directions]
    def add_decision(row, state):
        confirmed = row.get('verification') == 'verified' and bool(row.get('jd'))
        conditions = row.get('eligibility', {}).get('conditions', ()) if confirmed else ()
        decisions.append({'title': row['title'], 'url': row.get('url'), 'direction': row.get('direction'),
                          'company': row.get('company'), 'source_type': row.get('source_type'),
                          'verification_note': row.get('verification_note'), 'retrieval': row.get('retrieval'),
                          'state': state,
                          'verified_jd': confirmed,
                          'condition_evidence': next((field['jd_evidence'] for field in conditions
                                                      if 'minimum_years' in field and not field['candidate']), None)
                          if state == 'experience_unconfirmed' else None,
                          'conflicts': [field for field in conditions if field['status'] == '不符合' and field.get('jd_evidence')],
                          'to_confirm': [field['label'] for field in conditions if field['status'] == '待确认'],
                          'not_disclosed': [field['label'] for field in conditions if field['status'] == '未说明'],
                          'gaps': (row.get('gaps') or [])[:3] if confirmed else [], 'strategy': (row.get('application_strategy') or {}).get('key')})

    def evaluate(direction, jobs, notices):
        role = direction['id']
        output['notices'].extend(notices)
        expanded = preferences.scoring_version is not None or role not in LEGACY_ROLES
        role_title = career_title_pattern(role) if expanded else re.compile(ROLE_MARKERS[role], re.I)
        for job in jobs:
            url = (official_detail(job.url) or public_link(job.url)) if job.url else None
            minimal = {'title': job.title, 'url': url, 'direction': role, 'jd': job.text,
                       'verification': _verified(job, url) if url and job.text else None}
            if not url:
                add_decision(minimal, 'source_unconfirmed')
                continue
            if not role_title.search(job.title):
                add_decision(minimal, 'title_unrelated')
                continue
            if not job.text.strip() and (job.retrieval != 'official-search' or not recruitment_source(url)):
                add_decision(minimal, 'no_jd')
                continue
            card = _analyze(job, index, profile, preferences, fetched_at, role)
            prefix = job.title[:120] + '｜'
            if card['verification'] == 'pending' and (reason := next(
                (item.removeprefix(prefix) for item in notices if item.startswith(prefix)), ''
            )):
                card['verification_note'] = reason
            ranks.append({**card, 'direction': role, 'direction_label': direction['label']})

    for direction, (jobs, notices) in zip(directions, discoveries):
        evaluate(direction, jobs, notices)
    # An explicit closure wins if different discovery paths report conflicting states for one URL.
    priority = {'expired': 0, 'verified': 1, 'pending': 2}
    def rank(card):
        hard = (priority[card['verification']], card['eligibility']['status'] != '符合已核对条件')
        score = card.get('career_match')
        if score:
            dimensions = score['dimensions']
            return (*hard, -score['score'], -(dimensions['skills']['points'] or 0),
                    -(dimensions['experience']['points'] or 0), -score['known_weight'], card['title'])
        return (*hard, -(card['dimensions']['core_skills']['points'] or 0),
                -(card['dimensions']['projects']['points'] or 0),
                -card['score'], -card['preference_matches'], card['title'])

    def eligible_evidence(row):
        return ((row['dimensions']['core_skills']['points'] or 0) > 0
                and any(ref['status'] != 'related' and (
                    row['direction'] in LEGACY_ROLES or match['skill'] in roles()[row['direction']]['skills']
                    or ref['status'] == 'demonstrated' and match['skill'] in roles()[row['direction']]['transferable']
                ) for match in row['matched'] for ref in match['facts']))

    if (session and search_neighbors and alternative and (always_search_neighbors or preferences.include_related or not any(
        row['verification'] == 'verified' and row['eligibility']['status'] != '不符合已披露条件'
        and eligible_evidence(row) for row in ranks
    ))):
        extra = {**alternative, 'related_search': True}
        extra_jobs, extra_notices = lookup(extra, secondary=True)
        directions.append(extra)
        evaluate(extra, extra_jobs, extra_notices)

    # Evaluate every direction before choosing a representative for the same opening.
    # Distinct official vacancy identifiers survive even when an employer reuses a JD.
    by_opening = {}
    for row in ranks:
        by_opening.setdefault(opening_identity(row['url']), []).append(row)
    representatives = []
    for identity, variants in by_opening.items():
        best = min(variants, key=lambda row: (priority[row['verification']],
                   row['eligibility']['status'] == '不符合已披露条件',
                   not eligible_evidence(row), *rank(row)))
        best['matched_directions'] = list(dict.fromkeys(
            row['direction_label'] for row in variants if row['verification'] == best['verification']
        ))
        representatives.append((identity, best))
        for variant in variants:
            if variant is not best:
                add_decision(variant, 'duplicate')

    representatives.sort(key=lambda pair: rank(pair[1]))
    company_count = Counter()
    for identity, row in representatives:
        seen.add(identity)
        employer = row.get('recruiting_group', row['company'])
        if row['verification'] == 'expired':
            state = 'expired'
            output['expired'].append(row)
        elif row['verification'] == 'pending':
            state = 'source_unconfirmed' if row['jd'] else 'no_jd'
            output['pending'].append(row)
        elif row['eligibility']['status'] == '不符合已披露条件':
            state = 'hard_conflict'
            output['excluded'].append(row)
        elif preferences.cross_discipline is False and (row.get('application_strategy') or {}).get('key') == 'expand':
            state = 'user_preference'
        elif early and any('minimum_years' in field and not field['candidate']
                           for field in row['eligibility']['conditions']):
            # An early-career profile with no stated experience is unknown, never zero.
            state = 'experience_unconfirmed'
        elif eligible_evidence(row):
            if len(output['results']) >= 10 or company_count[employer] >= 3:
                state = 'display_limit'
            else:
                state = 'recommended'
                output['results'].append(row)
                company_count[employer] += 1
        else:
            state = 'evidence_gap'
            senior = re.search(r'\b(?:vice president|SVP|director|head of|engineering manager|senior staff|principal engineer)\b|总监|副总裁', row['title'], re.I)
            if ('explore' in output and row.get('company_id') and len(output['explore']) < 3
                    and len(output['explore']) + len(output['results']) < 10
                    and (not senior or not early) and preferences.cross_discipline is not False):
                state = 'direction_reference'
                output['explore'].append({**row, 'application_advice': {
                    'key': 'review', 'label': '方向参考',
                    'reason': '已取得岗位原文，档案证据尚不足以正式推荐。先核对岗位要求。'}})
        add_decision(row, state)
    if 'explore' in output:
        output['explore'] = output['explore'][:max(0, 10 - len(output['results']))]
    output['notices'] = list(dict.fromkeys(output['notices']))
    output['notices'].append(f"本次有 {len(output['results'])} 条已核验且有档案匹配依据的岗位。")
    if trace and not output['results']:
        output['notices'].append('结果仅代表本轮已查询的来源。可调整岗位方向和地区，或带入官方链接核对。')
    if 'search_trace' in output:
        trace.append({'stage': 'ranking', 'status': 'selected' if output['results'] else 'no_recommendations',
                      'input': len(ranks), 'output': len(output['results']), 'conflicts': len(output['excluded']),
                      'pending': len(output['pending']), 'expired': len(output['expired']),
                      'deduplicated': len(ranks) - len(seen), 'ms': round((perf_counter() - started) * 1000)})
        output['search_summary'] = _search_summary(trace, output, decisions, alternative)
    return output
