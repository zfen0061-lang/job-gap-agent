import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field

from company_registry import recruitment_source
from jd_sources import INTERNSHIP, NOISE, Job, job_from_page
from job_discovery import company_name, job_source_metadata, official_detail, public_link
from report_features import (
    CHINESE_NUMBERS, DEGREES, DEGREE_WORDS, NUMBER_PATTERN, UPPER_LIMIT, WEEKLY,
    CandidateProfile, HardRequirement, StrictModel, eligibility_report, graduation_years,
    keyword_match, validate_requirement,
)
from skill_evidence import (
    GROUNDED_RELATED, MENTION_ONLY, NEGATED, PRACTICE_REQUIRED, READING, SUPPORT_WORK, assess_skill_evidence,
)

from .conditions import annotate_conditions
from .discovery import DIRECT_TITLES, PUBLIC_TOPICS, discover_direction


Direction = Literal['agent', 'backend', 'data', 'product_ops', 'test', 'software']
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
TERMS = tuple(dict.fromkeys(term for terms in ROLE_SKILLS.values() for term in terms))
TERM_ALIASES = {'大模型': ('大模型', 'LLM', '大语言模型'), '接口开发': ('接口开发', 'API 开发'),
                '后端': ('后端', '服务端', 'backend'), 'Agent Workflow': ('Agent Workflow', '智能体工作流', '智能体编排'),
                'RAG': ('RAG', '检索增强生成', 'retrieval augmented generation')}
PRACTICES = tuple(dict.fromkeys(term for role in ('data', 'product_ops', 'test') for term in ROLE_SKILLS[role]
                               if re.fullmatch(r'[\w/\s]*[\u4e00-\u9fff][\w/\s]*', term)))
WEIGHTS = {'core_skills': 30, 'projects': 25, 'responsibilities': 20, 'education': 10,
           'availability': 10, 'bonuses': 5}
DIMENSION_LABELS = dict(zip(WEIGHTS, ('核心技能', '项目经历', '职责实践', '学历及专业', '工作条件', '加分项')))
KNOWN = {'demonstrated': 1, 'declared': .5, 'related': .25}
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


class CareerPreferences(StrictModel):
    directions: list[Direction] = Field(default_factory=list, max_length=6)
    industries: list[str] = Field(default_factory=list, max_length=10)
    employment_type: Literal['internship', 'full_time'] | None = None
    skills: list[str] = Field(default_factory=list, max_length=20)
    salary_min: int | None = Field(default=None, ge=1, le=20_000_000)
    salary_unit: Literal['day', 'month', 'year'] | None = None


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

    def for_term(self, term: str) -> list[dict]:
        if term not in self.cache:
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
                    if term in PRACTICES:
                        pattern = rf'(?:开展|进行|执行|实施|完成|设计|负责|主导|参与|承担|维护)[^：:]{{0,10}}(?:{term_pattern})'
                    else:
                        pattern = (rf'(?:开发|编写|实现|维护|部署|集成|重构|优化)\s*(?:了|过|已有)?\s*(?:{term_pattern})'
                                   r'\s*(?:API|接口|服务|模块|系统|工作流|脚本|应用|数据|工具|项目|程序)')
                    for sentence in re.split(r'[，,。；;\n]', text):
                        if (re.search(pattern, sentence, re.I)
                                and not (NEGATED.search(sentence) or MENTION_ONLY.search(sentence)
                                or READING.search(sentence) or re.match(r'^(?:团队|项目组|公司|其他同事)', sentence.strip()))):
                            results.append(_ref(fact, sentence, 'related' if SUPPORT_WORK.search(sentence) else 'demonstrated'))
                            break
            self.cache[term] = sorted(results, key=lambda item: -KNOWN[item['status']])
        return self.cache[term]


def _pick_directions(index: EvidenceIndex, preferences: CareerPreferences) -> list[dict]:
    explicit = set(preferences.directions)
    results = []
    for direction, terms in ROLE_SKILLS.items():
        if explicit and direction not in explicit:
            continue
        evidence = {}
        for term in terms:
            hits = index.for_term(term)
            if hits:
                best = hits[0]
                if direction == 'agent' and term == 'Python':
                    continue
                previous = evidence.get(best['fact_id'])
                if previous is None or KNOWN[best['status']] > KNOWN[previous['status']]:
                    evidence[best['fact_id']] = best
        confidence = sum(KNOWN[item['status']] for item in evidence.values())
        if direction in explicit or confidence >= .5:
            results.append({'id': direction, 'label': LABELS[direction], 'evidence': list(evidence.values())[:3],
                            'confidence': confidence, 'selected': direction in explicit})
    return sorted(results, key=lambda item: -item['confidence'])[:(6 if explicit else 4)]


def career_directions(facts, preferences: CareerPreferences | None = None) -> list[dict]:
    return _pick_directions(EvidenceIndex(facts), preferences or CareerPreferences())


def _clauses(jd: str) -> list[str]:
    return [line.strip() for line in re.split(r'[。；;\n]+', jd) if line.strip()][:300]


def _candidate_conditions(profile: CandidateProfile, index: EvidenceIndex) -> CandidateProfile:
    edu = [fact['text'] for fact in index.facts if fact['category'] == 'education']
    degrees = {degree for degree, pattern in DEGREE_WORDS.items() if any(re.search(pattern, item, re.I) for item in edu)}
    cohorts = set().union(*(graduation_years(item) for item in edu))
    update = {}
    if profile.degree is None and len(degrees) == 1:
        update['degree'] = next(iter(degrees))
    if profile.graduation_year is None and len(cohorts) == 1:
        update['graduation_year'] = int(next(iter(cohorts)))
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
        'official-page-json', 'official-page-html',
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


def _analyze(job, index, profile, preferences, checked_at):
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
    derived_profile = _candidate_conditions(profile, index)
    eligibility = eligibility_report([job], _requirements(job, lines, location), [lines], derived_profile)[0]
    annotate_conditions(eligibility, lines, derived_profile)
    education_facts = [fact for fact in index.facts if fact['category'] == 'education']
    for condition in eligibility['conditions']:
        if condition['label'] == '学历' and derived_profile.degree and not profile.degree:
            word = DEGREE_WORDS[derived_profile.degree]
            condition['facts'] = [_ref(fact, fact['text'], 'demonstrated') for fact in education_facts
                                  if re.search(word, fact['text'], re.I)][:3]
        if condition['label'] == '毕业届次' and derived_profile.graduation_year and not profile.graduation_year:
            year = str(derived_profile.graduation_year)
            condition['facts'] = [_ref(fact, fact['text'], 'demonstrated') for fact in education_facts
                                  if year in graduation_years(fact['text'])][:3]
    if preferences.employment_type and employment_type and preferences.employment_type != employment_type:
        eligibility['conditions'].append({'label': '岗位类型', 'status': '不符合', 'required': employment_type,
                                          'candidate': preferences.employment_type, 'jd_evidence': job.title, 'reason': 'checked'})
        eligibility['status'] = '不符合已披露条件'
    good, bonus, responsibilities, projects = [], [], [], {}
    for skill in TERMS:
        rows = [line for line in lines if _mentions(skill, line)]
        if not rows:
            continue
        requirement = [line for line in rows if not re.search(r'优先|加分|preferred|nice.to.have', line, re.I)]
        jd_evidence = (requirement or rows)[0]
        hits = index.for_term(skill)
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
    if link and source_info['source_type'] == 'official' and (registered := recruitment_source(link)):
        company_id, entry = registered[0].company_id, registered[1]
        source_info.update(company_id=company_id, source_grade=entry.grade, source_scope=entry.scope,
                           recruiting_group=registered[0].recruiting_group, source_evidence_url=entry.evidence_url)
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
    }.get(job.retrieval, '本次已取得官方页面和可核对的 JD 原文。')
    return {'title': job.title, 'company': company, 'location': location, 'employment_type': employment_type,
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


def analyze_job(job: Job, facts, *, profile: CandidateProfile | None = None,
                preferences: CareerPreferences | None = None, checked_at: str | None = None) -> dict:
    return _analyze(job, EvidenceIndex(facts), profile or CandidateProfile(), preferences or CareerPreferences(),
                    checked_at or datetime.now(timezone.utc).isoformat())


def recommend_from_profile(facts, source=None, *, profile: CandidateProfile | None = None,
                           preferences: CareerPreferences | None = None, discover=None) -> dict:
    index = EvidenceIndex(facts)
    preferences = preferences or CareerPreferences()
    profile = profile or CandidateProfile()
    directions = _pick_directions(index, preferences)
    output = {'directions': directions, 'results': [], 'excluded': [], 'pending': [], 'expired': [], 'notices': []}
    if not directions:
        output['notices'].append('先确认一项技能或实践，或选择希望搜索的方向。')
        return output
    ranks, seen, signatures = [], set(), set()
    fetched_at = datetime.now(timezone.utc).isoformat()

    def lookup(direction):
        role = direction['id']
        terms = tuple(term for term in ROLE_SKILLS[role] if index.for_term(term))[:2]
        if discover is not None:
            return discover(role, terms, preferences.employment_type)
        return discover_direction(source, role, terms, preferences.employment_type, registry=True,
                                  cities=tuple(profile.cities))

    if discover is None and len(directions) > 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            discoveries = list(pool.map(lookup, directions))
    else:
        discoveries = [lookup(direction) for direction in directions]
    for direction, (jobs, notices) in zip(directions, discoveries):
        role = direction['id']
        output['notices'].extend(notices)
        for job in jobs:
            url = (official_detail(job.url) or public_link(job.url)) if job.url else None
            if not url or not re.search(ROLE_MARKERS[role], job.title, re.I):
                continue
            if not job.text.strip() and (job.retrieval != 'official-search' or not recruitment_source(url)):
                continue
            card = _analyze(job, index, profile, preferences, fetched_at)
            ranks.append({**card, 'direction': role, 'direction_label': direction['label']})
    # An explicit closure wins if different discovery paths report conflicting states for one URL.
    priority = {'expired': 0, 'verified': 1, 'pending': 2}
    ranks.sort(key=lambda card: (
        priority[card['verification']], card['eligibility']['status'] != '符合已核对条件',
        -(card['dimensions']['core_skills']['points'] or 0), -(card['dimensions']['projects']['points'] or 0),
        -card['score'], -card['preference_matches'], card['title'],
    ))
    company_count = Counter()
    for row in ranks:
        signature = (row['verification'], re.sub(r'\W+', '', row['jd']).casefold() or row['url'])
        if row['url'] in seen or signature in signatures:
            continue
        seen.add(row['url'])
        signatures.add(signature)
        if row['verification'] == 'expired':
            output['expired'].append(row)
        elif row['eligibility']['status'] == '不符合已披露条件':
            output['excluded'].append(row)
        elif row['verification'] == 'pending':
            output['pending'].append(row)
        elif ((row['dimensions']['core_skills']['points'] or 0) > 0
              and any(ref['status'] != 'related' for match in row['matched'] for ref in match['facts'])
              and len(output['results']) < 10
              and company_count[row.get('recruiting_group', row['company'])] < 3):
            output['results'].append(row)
            company_count[row.get('recruiting_group', row['company'])] += 1
    output['notices'] = list(dict.fromkeys(output['notices']))
    output['notices'].append(f"本次有 {len(output['results'])} 条已核验且有档案匹配依据的岗位。")
    return output
