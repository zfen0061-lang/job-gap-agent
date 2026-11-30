"""Versioned evidence coverage, alongside the original technical score."""

from career_catalog import ranking_profiles


LABELS = {
    'skills': '技能匹配', 'experience': '项目与经历', 'major': '专业相关度',
    'eligibility': '学历及硬条件', 'preferences': '职业偏好', 'growth': '可迁移基础',
}
EVIDENCE_CREDIT = {'demonstrated': 1, 'declared': .5, 'related': .25}


def _coverage(requirements, categories=None):
    if not requirements:
        return None
    credit = []
    for requirement in requirements:
        values = (EVIDENCE_CREDIT[ref['status']] for ref in requirement['facts']
                  if categories is None or ref['category'] in categories and ref['status'] == 'demonstrated')
        credit.append(max(values, default=0))
    return sum(credit) / len(credit)


def score_match(version, required, eligibility, *, preference_checks, transferable):
    conditions = [item for item in eligibility['conditions'] if item['jd_evidence']]
    hard = [item['status'] for item in conditions if item['label'] not in ('专业', '岗位类型')]
    major = next((item for item in conditions if item['label'] == '专业'), {})
    outcomes = [item['matches'] for item in preference_checks if item['matches'] is not None]
    values = {
        'skills': _coverage(required),
        'experience': _coverage(required, {'project', 'work', 'internship'}),
        'major': {'符合': 1, '不符合': 0}.get(major.get('status')),
        'eligibility': 0 if '不符合' in hard else 1 if hard and set(hard) == {'符合'} else None,
        'preferences': sum(outcomes) / len(outcomes) if outcomes else None,
        'growth': 1 if transferable else None,
    }
    bases = {
        'skills': required, 'experience': [
            {**item, 'facts': [ref for ref in item['facts'] if ref['category'] in ('project', 'work', 'internship')
                              and ref['status'] == 'demonstrated']}
            for item in required
        ],
        'major': [major] if major else [], 'eligibility': conditions,
        'preferences': preference_checks, 'growth': transferable,
    }
    dimensions = {
        key: {'label': LABELS[key], 'weight': weight, 'score': values[key],
              'points': round(weight * values[key], 2) if values[key] is not None else None,
              'evidence': bases[key]}
        for key, weight in ranking_profiles()[version].items()
    }
    return {'version': version, 'dimensions': dimensions,
            'score': round(sum(item['points'] or 0 for item in dimensions.values()), 1),
            'known_weight': sum(item['weight'] for item in dimensions.values() if item['score'] is not None)}
