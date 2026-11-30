"""Application strategy and evidence status for career result cards."""

import re


TITLES = {'stretch': '冲刺机会', 'match': '匹配机会', 'expand': '拓展机会'}


def application_strategy(required, gaps, transfer, eligibility, verification):
    if verification not in ('verified', 'demo') or eligibility['status'] == '不符合已披露条件':
        return None
    direct = [item['skill'] for item in required if any(ref['status'] == 'demonstrated' for ref in item['facts'])]
    declared = [item['skill'] for item in required if item['facts'] and item['skill'] not in direct]
    risks = [{'condition': row['label'], 'jd_evidence': row['jd_evidence']}
             for row in eligibility['conditions'] if row['status'] == '待确认' and row['jd_evidence']]
    if not direct and not transfer and not declared:
        return None
    if transfer and not set(direct) - {item['skill'] for item in transfer}:
        key = 'expand'
    elif gaps:
        key = 'stretch'
    elif direct and not risks:
        key = 'match'
    else:
        key = 'expand'
    if key == 'match':
        next_action = '根据岗位证据核对简历，确认官方申请信息后投递。'
    elif key == 'stretch':
        next_action = '优先补齐核心要求的证据，再决定是否投递。'
    else:
        next_action = '突出可迁移经历，并在投递前核实尚未确认的要求。'
    return {'key': key, 'label': TITLES[key], 'supported': direct, 'self_reported_or_related': declared,
            'gaps': [row['skill'] for row in gaps], 'risks': risks, 'next_action': next_action}


def source_status(registered, verification, jd):
    return {
        'company_entry': 'verified' if registered else 'unconfirmed',
        'opening': 'expired' if verification == 'expired' else 'public_job_confirmed' if verification == 'verified' else 'unconfirmed',
        'jd': 'official_read' if verification == 'verified' and jd else 'unconfirmed_excerpt' if jd else 'unavailable',
    }


def normalized_job_body(jd):
    return re.sub(r'[\W_]+', '', jd).casefold()


def application_advice(card):
    conditions = card.get('eligibility', {}).get('conditions', ())
    conflicts = [row for row in conditions if row['status'] == '不符合' and row.get('jd_evidence')]
    unknown = [row for row in conditions if row['status'] == '待确认' and row.get('jd_evidence')]
    strategy = card.get('application_strategy') or {}
    if conflicts:
        key, label, reason = 'skip', '暂不建议', '存在已披露且不符合的硬性要求。'
    elif card.get('verification') == 'expired':
        key, label, reason = 'skip', '暂不建议', '来源显示职位已失效。'
    elif card.get('verification') not in ('verified', 'demo'):
        key, label, reason = 'review', '可以尝试', '先核对原始招聘链接、正文和当前在招状态。'
    elif strategy.get('key') == 'match' and not unknown:
        key, label, reason = 'apply', '建议申请', '核心要求有实践依据，已核对条件没有冲突。'
    elif strategy.get('key') == 'stretch':
        key, label, reason = 'stretch', '冲刺申请', '已有可对应的经历，仍缺少部分核心要求的证明。'
    else:
        key, label, reason = 'review', '可以尝试', '请补充薄弱证据或核实待确认条件，再决定是否投递。'
    return {'key': key, 'label': label, 'reason': reason, 'conditions': [*conflicts, *unknown],
            'matched_skills': strategy.get('supported', []), 'gaps': strategy.get('gaps', [])}
