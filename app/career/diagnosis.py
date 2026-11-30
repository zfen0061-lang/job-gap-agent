"""Evidence-based career diagnosis. This module never makes network requests."""

import re
from statistics import mean

from company_registry import recruitment_source, shortlist
from jd_sources import Job

from .guidance import growth_plan
from .matching import LABELS, analyze_job, career_portrait
from .strategy import application_advice


VERSION = 'diagnosis-v3.4.1'
OUTCOME = re.compile(r'交付|上线|发布|获奖|验收|通过.{0,8}测试|输出.{0,12}(?:报告|作品|看板|接口)|'
                     r'\b(?:delivered|published|shipped)\b', re.I)
COMPLEXITY = re.compile(r'难点|权衡|异常|回归|瓶颈|多源|并发|复核|追溯|验证|\b(?:tradeoff|validation)\b', re.I)
PERSONAL_ACTION = re.compile(r'使用|编写|开发|设计|负责|完成|实施|整理|分析|维护|交付|\b(?:built|implemented|designed|produced)\b', re.I)
AXES = (
    ('education', '学历与专业适配', '对照岗位披露的专业、学历和届次核对。'),
    ('skills', '技能匹配', '优先给必需技能补充可核对的实操。'),
    ('projects', '项目经历', '补充项目中的个人分工、步骤和成果。'),
    ('work', '实习与工作', '有经历时补充职责和交付物，没有实习也可用相关项目表达能力。'),
    ('outcomes', '成果与实践', '保留能复述过程的作品、复核记录或交付物。'),
    ('coverage', '岗位要求覆盖', '逐项核实硬条件、核心能力和加分项。'),
)


def _ref(fact):
    return {'fact_id': fact['fact_id'], 'evidence': fact['text'], 'category': fact['category'],
            'source_quote': fact.get('source_quote'), 'source_filename': fact.get('source_filename'),
            'source_line': fact.get('source_line'), 'confirmed': True}


def _requirements(card):
    observed = {row['skill']: row['facts'] for row in card.get('matched', [])}
    for row in (card.get('growth_plan') or {}).get('needs_evidence', []):
        if not observed.get(row['skill']):
            observed[row['skill']] = row.get('facts', [])
    return [{**row, 'facts': observed.get(row['skill'], []),
             'state': next((state for state in ('demonstrated', 'declared', 'related')
                            if any(ref['status'] == state for ref in observed.get(row['skill'], []))), 'absent')}
            for row in card.get('skill_requirements', [])]


def _diagnose_dimensions(portrait, facts, card, requirements):
    sections = portrait['sections']
    required = [row for row in requirements if row['priority'] == 'required']
    conditions = [row for row in card.get('eligibility', {}).get('conditions', []) if row['jd_evidence']]
    academic = [row for row in conditions if row['label'] in ('学历', '专业', '院校背景', '毕业届次', '境外学历')]
    hits = [ref for row in required for ref in row['facts'] if ref['status'] == 'demonstrated']
    outcomes = [_ref(row) for row in facts if row['category'] in ('project', 'internship', 'work') and OUTCOME.search(row['text'])]
    academic_score = 0 if any(row['status'] == '不符合' for row in academic) else (
        1 if academic and all(row['status'] == '符合' for row in academic) else None)
    credits = {'demonstrated': 1, 'declared': .5, 'related': .25, 'absent': 0}

    def coverage(categories):
        if not required or not any(sections[category] for category in categories):
            return None
        proven = [any(ref['category'] in categories and ref['status'] == 'demonstrated' for ref in row['facts'])
                  for row in required]
        return mean(proven) if any(proven) else None

    skill_credits = [credits[row['state']] for row in required]
    observed = [row['state'] == 'demonstrated' for row in required if row['state'] != 'absent']
    observed.extend(row['status'] == '符合' for row in conditions if row['status'] in ('符合', '不符合'))

    evidence = {
        'education': (sections['education'], academic, academic_score),
        'skills': (hits or sections['skill'], required, mean(skill_credits) if any(skill_credits) else None),
        'projects': ([ref for ref in hits if ref['category'] == 'project'] or sections['project'], required, coverage({'project'})),
        'work': ([ref for ref in hits if ref['category'] in ('work', 'internship')] or sections['work'] + sections['internship'],
                 required, coverage({'work', 'internship'})),
        'outcomes': (outcomes, [], None),
        # An unknown requirement stays visible and never masquerades as a known failure.
        'coverage': (hits, [*conditions, *required], mean(observed) if observed else None),
    }
    missing = {
        'education': '补充学历、专业和毕业届次，或者核对 JD 写明的教育要求。',
        'skills': '补充一条说明你用了什么工具、做了什么的经历。技能栏可先填写自述。',
        'projects': '补充一个课程或个人项目，写清你的任务和结果。',
        'work': '有实习或工作时可补充个人职责与交付。没有这类经历可以留空。',
        'outcomes': '补充作品、测试记录、报告或其他真实交付物。',
        'coverage': '选择目标岗位或粘贴 JD，系统才能逐项核对要求。',
    }
    archive_criteria = {
        'education': [("学历", portrait['degree']), ("专业", portrait['majors']), ("毕业届次", portrait['graduation_year'])],
        'skills': [("确认的技能描述", sections['skill']),
                   ("已确认经历中写明的个人操作", any(PERSONAL_ACTION.search(ref['evidence'])
                    for category in ('project', 'work', 'internship') for ref in sections[category]))],
    }
    for key, categories in (('projects', ('project',)), ('work', ('work', 'internship',)),
                            ('outcomes', ('project', 'work', 'internship'))):
        quotes = [ref['evidence'] for category in categories for ref in sections[category]]
        result = any(OUTCOME.search(text) for text in quotes)
        if key != 'outcomes' or result:
            archive_criteria[key] = [('个人操作', any(PERSONAL_ACTION.search(text) for text in quotes)),
                                     ('交付或结果', result),
                                     ('验证或复盘', any(COMPLEXITY.search(text) for text in quotes))]
    dimensions = []
    for key, label, action in AXES:
        refs, rows, ratio = evidence[key]
        pending = [row for row in rows if row.get('state') in ('declared', 'related', 'absent')
                   or row.get('status') in ('待确认', '不符合')]
        satisfied = [row for row in rows if row.get('status') == '符合' or row.get('state') == 'demonstrated']
        conflict = any(row.get('status') == '不符合' for row in rows)
        if conflict:
            performance = '存在明确条件冲突'
        elif ratio is None:
            performance = '待用户核对' if refs or any(row.get('status') == '待确认' for row in rows) else '暂无相关证据'
        elif pending or ratio < 1:
            performance = '已有部分证据'
        else:
            performance = '本维度已核对的要求有充分证据'
        if key == 'outcomes' and refs:
            performance = '有可追溯的成果描述'
        criteria = archive_criteria.get(key, [])
        preparation = mean(bool(value) for _, value in criteria) if any(value for _, value in criteria) else None
        if ratio is None and preparation is not None:
            performance = '已记录部分资料' if preparation < 1 else '本项资料已记录'
        supplement = [name for name, value in criteria if not value]
        if ratio is None and preparation is None:
            supplement = [missing[key]]
        dimensions.append({'key': key, 'label': label, 'weight': round(100 / 6, 2),
                           'coverage': round(ratio * 100) if ratio is not None else None,
                           'preparation': round(preparation * 100) if preparation is not None else None,
                           'missing_details': supplement,
                           'performance': performance, 'facts': list({ref['fact_id']: ref for ref in refs}.values())[:6],
                           'requirements': rows, 'satisfied': satisfied, 'pending': pending,
                           'unassessed': len(pending), 'next_action': action})
    return dimensions


def _plan(days, direction, card, requirements):
    gaps = [row for row in requirements if row['priority'] == 'required' and row['state'] != 'demonstrated'][:3]
    given = card.get('growth_plan') or {}
    target = card.get('title') or LABELS.get(direction) or '待选择岗位'
    sample = given.get('project') or growth_plan(direction, gaps, [])['project']
    project = sample['title'] if sample else '选择一个能复现目标岗位职责的项目'
    key_terms = '、'.join(row['skill'] for row in gaps) or '目标岗位的核心要求'
    a, b = days // 4, days * 3 // 4
    return [
        {'stage': '基础补强', 'days': [1, a], 'target': target, 'goal': f'明确 {key_terms} 的证据差距',
         'action': '选择一份公开样例，拆解岗位要求并完成一项最小练习。',
         'project': project, 'deliverable': '要求对照表和可复现练习', 'acceptance': '能解释做法，并指出证据还缺在哪里。'},
        {'stage': '项目实践', 'days': [a + 1, b], 'target': target, 'goal': '用完整交付证明可迁移能力',
         'action': '；'.join(sample['steps']) if sample else '记录需求、做法、结果和至少一次复核。',
         'project': project, 'deliverable': '作品、方法、必要数据与复核记录',
         'acceptance': '他人可按说明复现，能区分个人贡献和共同工作。'},
        {'stage': '简历与投递', 'days': [b + 1, days], 'target': target, 'goal': '将已完成的工作转成可信申请材料',
         'action': '将实际完成内容提交档案审核，确认后再用于定制简历。',
         'project': project, 'deliverable': '目标岗位简历和投递跟踪',
         'acceptance': '简历陈述能追溯到已确认事实，核对硬条件与官方链接后再投递。'},
    ]


def _company_insights(samples, facts, profile, preferences):
    rows = []
    for sample in samples[:10]:
        url = sample.get('url')
        entry = recruitment_source(url) if url else None
        if not entry or not sample.get('jd'):
            continue
        company, _ = entry
        card = analyze_job(Job(sample['title'], sample['jd'], url, retrieval='snapshot'), facts,
                           profile=profile, preferences=preferences)
        strategy = application_advice({**card, 'verification': 'verified',
                                       'application_strategy': _snapshot_strategy(card)})
        rows.append({'company': company.name_zh, 'type': company.category, 'size': company.company_size,
                     'title': sample['title'], 'url': url, 'checked_at': sample['checked_at'],
                     'strategy': {**strategy, 'historical': True}, 'facts': card.get('matched', []),
                     'gaps': card.get('gaps', [])})
    return rows


def _snapshot_strategy(card):
    from .strategy import application_strategy
    matching = card['career_match']['dimensions']['skills']['evidence']
    growth = card.get('growth_plan') or {}
    return application_strategy(matching, growth.get('needs_evidence', []), growth.get('transferable', []),
                                card['eligibility'], 'verified')


def _experience_guidance(portrait, preferences):
    stage = portrait['education_profile']['career_stage']
    if preferences.employment_type == 'internship' or stage == 'student':
        return '优先核对实习的出勤、在读和实习时长要求。'
    if preferences.employment_type == 'full_time' or stage in ('new_graduate', 'past_graduate', 'experienced'):
        return '优先查看全职机会，先核对毕业届次和岗位要求，再选择校招或社招。'
    return '在读且能满足出勤时优先核对实习，毕业并可全职时核对校招与社招。'


def _direction_guidance(directions, card):
    if not directions:
        return {}
    evidenced = [row for row in directions if any(ref['status'] == 'demonstrated' for ref in row['evidence'])]
    stretch = next((row for row in directions if row not in evidenced), None)
    return {
        'strength': evidenced[0]['label'] if evidenced else None,
        'explore': stretch['label'] if stretch else None,
        'parallel': [row['label'] for row in evidenced if row['id'] != card.get('target_direction')][:2],
        'long_term': '优先比较你愿意持续做的职责、已有证据和岗位实际机会，再选择长期方向。',
    }


def diagnose(facts, profile, preferences, *, days=90, job=None, samples=()):
    facts = [row for row in facts if row.get('status') == 'user_confirmed']
    portrait = career_portrait(facts, profile, preferences)
    directions = portrait['directions']
    if preferences.directions and len(directions) < 3:
        alternatives = preferences.model_copy(update={'directions': []})
        inferred = career_portrait(facts, profile, alternatives)['directions']
        directions = list({row['id']: row for row in (*inferred, *directions)}.values())
        directions.sort(key=lambda row: (not row['selected'], -row['confidence']))
    directions = directions[:3]
    card = analyze_job(job, facts, profile=profile, preferences=preferences) if job else {}
    direction = card.get('target_direction') or (directions[0]['id'] if directions else None)
    requirements = _requirements(card)
    dimensions = _diagnose_dimensions(portrait, facts, card, requirements)
    known = [row['coverage'] for row in dimensions if row['coverage'] is not None]
    prioritized = [row for row in requirements if row['state'] == 'demonstrated']
    pool = shortlist(direction, cities=tuple(profile.cities), expanded=True, limit=9) if direction else ()
    return {
        'version': VERSION, 'target': card.get('title'), 'days': days, 'portrait': portrait, 'directions': directions,
        'score': round(mean(known)) if len(known) >= 2 and prioritized else None,
        'evaluable_dimensions': len(known), 'dimensions': dimensions,
        'preparation_dimensions': sum(row['coverage'] is None and row['preparation'] is not None for row in dimensions),
        'score_note': '岗位证据分只汇总有依据的岗位维度。档案完整度另行显示；未评估维度不计入。',
        'eligibility': card.get('eligibility'), 'application': card.get('application_advice'), 'requirements': requirements,
        'advantages': prioritized[:6], 'transferable': (card.get('growth_plan') or {}).get('transferable', []),
        'complexity_evidence': [_ref(row) for row in facts if row['category'] in ('project','work','internship')
                                and COMPLEXITY.search(row['text'])][:6],
        'experience_guidance': _experience_guidance(portrait, preferences),
        'direction_guidance': _direction_guidance(directions, card),
        'companies': _company_insights(samples, facts, profile, preferences),
        'company_pool': [{'company': company.name_zh, 'type': company.category, 'url': entry.url}
                         for company, entry in pool],
        'plan': _plan(days, direction, card, requirements),
    }
