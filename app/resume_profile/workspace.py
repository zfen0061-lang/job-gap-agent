import json
import re
from unicodedata import normalize


CATEGORIES = {
    'basic': '基本信息',
    'education': '教育经历',
    'project': '项目经历',
    'internship': '实习经历',
    'work': '工作经历',
    'skill': '技能',
    'other': '其他资料',
}
COMPLETENESS_PATTERNS = {
    'contribution': re.compile(r'^(?:(?:个人贡献|个人职责|本人职责|我的职责)\s*[：:]\s*|'
                               r'(?:我|本人)?(?:主要负责|独立负责|负责|主导|独立实现)\s*)(.+)'),
    'challenge': re.compile(r'^(?:(?:工程难点|技术难点|项目挑战|问题与解决)\s*[：:]\s*|'
                            r'(?:为了解决|为解决)\s*)(.+)'),
    'outcome': re.compile(r'^(?:(?:项目成果|项目结果|实际成果|成果|验证结果)\s*[：:]\s*|'
                          r'(?:上线后|验证结果显示)\s*[，,:：]?\s*)(.+)'),
}
PLACEHOLDER = re.compile(
    r'^(?:(?:无|暂无|没有|未知|待补充|待确认|不确定|未记录|未填写|略|N/?A|TBD)'
    r'(?:$|[\s。；;，、（(]|数据|量化|可|记录|明确|统计|信息|结果|成果)|不涉及|尚未(?:记录|统计|填写))',
    re.I,
)
FACT_STATUS_LABELS = {
    'source_backed': '待确认',
    'repository_backed': '仓库来源待确认',
    'user_confirmed': '已确认',
    'inferred': '推断待确认',
    'unknown': '待核实',
}


def detects_detail(text: str, pattern: re.Pattern) -> bool:
    for line in text.splitlines():
        line = line.strip().lstrip('-•*· ').rstrip('。；; ')
        match = pattern.match(line)
        if match:
            detail = match[1].strip()
            if (
                any(char.isalnum() for char in detail)
                and not PLACEHOLDER.match(detail)
                and not detail.endswith(('?', '？'))
            ):
                return True
    return False


def project_cards(facts: list[dict]) -> list[dict]:
    groups = {}
    for fact in facts:
        if fact['category'] != 'project' or not fact['experience'].strip():
            continue
        name = fact['experience'].strip()
        key = (fact['source_id'], ' '.join(normalize('NFKC', name).casefold().split()))
        groups.setdefault(key, []).append(fact)
    return [
        {
            'title': entries[0]['experience'],
            'source_id': entries[0]['source_id'],
            'fact_ids': [fact['fact_id'] for fact in entries],
            'missing_details': [
                name for name, pattern in COMPLETENESS_PATTERNS.items()
                if not any(detects_detail(fact['text'], pattern) for fact in entries)
            ],
        }
        for entries in groups.values()
    ]


def export_profile(snapshot: dict, file_format: str) -> str:
    if file_format == 'json':
        return json.dumps({'format_version': 1, **snapshot}, ensure_ascii=False, indent=2) + '\n'
    if file_format != 'txt':
        raise ValueError('请选择 JSON 或 TXT 导出格式。')
    lines = ['个人职业档案', '包含待确认资料及已有修订，请核对后再分享。']
    if snapshot['sources']:
        lines.extend(['', '资料来源'])
        for source in snapshot['sources']:
            lines.append(f"- 来源 #{source['source_id']} · {source['filename']} · {source['format'].upper()}")
    revisions = {}
    for revision in snapshot['revisions']:
        revisions.setdefault(revision['fact_id'], []).append(revision)
    for category, label in CATEGORIES.items():
        facts = [fact for fact in snapshot['facts'] if fact['category'] == category]
        if not facts:
            continue
        lines.extend(['', label])
        for fact in facts:
            affiliation = f" · {fact['experience']}" if fact['experience'] else ''
            lines.extend([
                f"- 事实 #{fact['fact_id']}{affiliation} · {FACT_STATUS_LABELS[fact['status']]} · 修订 {fact['revision']}",
                f"  内容：{fact['text']}",
                f"  来源：{fact['source_filename']} · 提取文本第 {fact['source_line']} 行",
                f"  原文：{fact['source_quote']}",
            ])
            for revision in revisions.get(fact['fact_id'], []):
                lines.append(f"  历史修订 {revision['revision']} · {revision['updated_at']}：{revision['text']}")
    return '\n'.join(lines) + '\n'
