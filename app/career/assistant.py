"""Prepare one shared greeting and review scans locally. No network or delivery credentials."""
from datetime import datetime, timezone

from pydantic import Field

from career_catalog import DEFAULT_SCORING
from jd_sources import Job
from report_features import StrictModel
from app.resume_profile.models import reject_secret
from .matching import EvidenceIndex, ROLE_SKILLS, _analyze, career_portrait

KEYWORDS = {
    'agent': ['Agent', '大模型', 'AI 应用', '智能体'],
    'backend': ['后端', '服务端', '后台开发'],
    'data': ['数据分析', '数据运营', '商业分析'],
    'product_ops': ['产品运营', 'AI 产品', '用户运营'],
    'test': ['测试开发', '自动化测试', '测试工程师'],
    'software': ['软件工程师', '软件开发', '研发工程师'],
}


class Opening(StrictModel):
    jobId: str = Field(default='', pattern=r'^[a-zA-Z0-9_-]{0,128}$')
    title: str = Field(min_length=1, max_length=160)
    company: str = Field(default='', max_length=120)
    location: str = Field(default='', max_length=120)
    salary: str = Field(default='', max_length=80)
    jd: str = Field(default='', max_length=12000)


class Scan(StrictModel):
    jobs: list[Opening] = Field(min_length=1, max_length=25)
    save: bool = False


def plan(facts, options):
    preferences = options.preferences
    portrait = career_portrait(facts, options.profile, preferences)
    directions = portrait['directions']
    focus = [r for r in directions if r['selected']] or directions[:2]
    terms, skills = [], []
    index = EvidenceIndex(facts)
    for role in focus:
        terms.extend(KEYWORDS.get(role['id'], [role['label']]))
        for skill in ROLE_SKILLS.get(role['id'], ()):
            if skill not in skills and any(e['status'] in ('demonstrated', 'declared')
                                          for e in index.for_term(skill, expanded=True)):
                skills.append(skill)
    intro = '我的经历涉及' + '、'.join(skills[:3]) + '，' if skills else ''
    return dict(directions=[r['label'] for r in focus], terms=list(dict.fromkeys(terms)),
                cities=options.profile.cities or [], skills=skills[:3],
                salary=preferences.salary_min if preferences.salary_unit == 'month' else None,
                confirmed=portrait['confirmed_count'],
                greeting='您好，我对{公司名称}的{职位名称}很感兴趣。' + intro + '希望能和您聊聊岗位的具体要求，方便沟通吗？')


def review(scan, facts, options, store, records):
    if scan.save and len(scan.jobs) != 1:
        raise ValueError('请逐条保存岗位。')
    index = EvidenceIndex(facts)
    now = datetime.now(timezone.utc).isoformat()
    prefs = options.preferences.model_copy(update={'scoring_version': options.preferences.scoring_version or DEFAULT_SCORING})
    tracked = {r['url']: r['stage'] for r in records if r['url']}
    results = []
    for row in scan.jobs:
        if not row.title.strip():
            raise ValueError('请填写岗位名称。')
        url = f'https://www.zhipin.com/job_detail/{row.jobId}.html' if row.jobId else None
        body = '\n'.join(s for s in ('公司：' + row.company if row.company else '',
                         '工作地点：' + row.location if row.location else '', row.salary, row.jd.strip()) if s)
        job = Job(reject_secret(row.title), reject_secret(body), url, 'user_provided')
        card = _analyze(job, index, options.profile, prefs, now)
        card.update(company=row.company, location=row.location or card['location'])
        problems = [c['label'] for c in card['eligibility']['conditions'] if c['status'] == '不符合']
        known = [m['skill'] for m in card['matched']
                 if any(f['status'] in ('demonstrated', 'declared') for f in m['facts'])]
        gaps = [m['skill'] for m in card['gaps']]
        pending = [c['label'] for c in card['eligibility']['conditions']
                   if c.get('jd_evidence') and c['status'] == '待确认'
                   and (c['label'] != '工作地点' or options.profile.cities)]
        if tracked.get(url) not in (None, 'saved'):
            reason = '投递进度中已有处理记录'
        elif problems or card['eligibility']['status'] == '不符合已披露条件':
            reason = '条件不符：' + ('、'.join(problems) or '岗位要求')
        else:
            reason = ''
        result = dict(url=url, reason=reason, known=known, gaps=gaps, pending=pending, tracked=tracked.get(url),
                      recommended=bool(known and row.jd.strip() and not (reason or pending or gaps)))
        if scan.save:
            if not row.jd.strip():
                raise ValueError('请先补充岗位描述。')
            saved, = store.save_cards([card])
            result.update(job_id=saved['job_id'], jd_version_id=saved['jd_version_id'])
        results.append(result)
    return results
