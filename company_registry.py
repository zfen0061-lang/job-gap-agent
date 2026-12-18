import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from hashlib import blake2s
from pathlib import Path
from urllib.parse import unquote, urlsplit

from career_catalog import roles


REGISTRY_FILE = Path(__file__).with_name('data') / 'company_registry.json'
EXPANSION_FILE = REGISTRY_FILE.with_name('company_registry_v3.json')
VERIFICATION_FILE = REGISTRY_FILE.with_name('company_registry_v31.json')
V32_FILE = REGISTRY_FILE.with_name('company_registry_v32.json')
DIRECTION_INDUSTRIES = {
    'agent': ('人工智能', '机器人', '云计算', '互联网研发'),
    'backend': ('软件服务', '云计算', '互联网研发', '金融科技', '通信', '电商'),
    'data': ('数据服务', '金融科技', '电商', '跨境电商', '人工智能', '软件服务'),
    'product_ops': ('互联网研发', '跨境电商', '教育科技', '电商', '游戏', '人工智能'),
    'test': ('智能制造', '智能硬件', '游戏', '机器人', '通信', '软件服务'),
    'software': ('软件服务', '智能制造', '芯片', '游戏', '互联网研发'),
}
ADDITIONAL_V31_INDUSTRIES = {
    'data': ('银行', '金融服务', '消费与零售', '物流与供应链', '咨询与人力资源'),
    'product_ops': ('传媒与娱乐', '广告与品牌', '消费与零售', '软件服务'),
    'brand': ('软件服务', '旅游与出行', '建筑与工程', '跨境电商'),
    'visual': ('跨境电商', '智能硬件'),
    'agent': ('建筑与工程',),
}
VERIFIED_GRADES = ('S', 'A', 'B')
UNVERIFIED_STATES = ('needs_review', 'no_career_page', 'inactive', 'rejected')


@dataclass(frozen=True)
class RecruitmentEntry:
    url: str
    host: str
    scope: str
    grade: str
    evidence_url: str
    search_path: str = ''
    adapter: str = 'official-page'
    api_type: str | None = None
    board: str | None = None
    last_success_at: str | None = None

    def contains(self, path: str) -> bool:
        decoded = unquote(path)
        if (any(piece in ('.', '..') for piece in decoded.split('/')) or '\\' in decoded
                or unquote(decoded) != decoded):
            return False
        return not self.search_path or decoded == self.search_path or decoded.startswith(self.search_path + '/')


@dataclass(frozen=True)
class Company:
    company_id: str
    name_zh: str
    industry: str
    category: str
    primary_city: str | None
    parent_company_id: str | None
    enabled: bool
    entries: tuple[RecruitmentEntry, ...]
    ownership: str | None = None
    company_size: str | None = None

    @property
    def recruiting_group(self) -> str:
        return self.parent_company_id or self.company_id


@lru_cache(maxsize=1)
def _registry_rows() -> tuple[dict, ...]:
    return tuple(json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies'])


@lru_cache(maxsize=1)
def _expansion_rows() -> tuple[dict, ...]:
    return tuple(json.loads(EXPANSION_FILE.read_text(encoding='utf-8'))['companies'])


@lru_cache(maxsize=1)
def _verification_rows() -> tuple[dict, ...]:
    return tuple(json.loads(VERIFICATION_FILE.read_text(encoding='utf-8'))['companies'])


@lru_cache(maxsize=1)
def _reviewed_rows() -> tuple[dict, ...]:
    return tuple(json.loads(V32_FILE.read_text(encoding='utf-8'))['companies'])


def _merged_rows(rows, overlay):
    updates = {row['company_id']: row for row in overlay}
    return tuple(updates.pop(row['company_id'], row) for row in rows) + tuple(updates.values())


@lru_cache(maxsize=1)
def _additions():
    rows = []
    for key, name, english, industry, address, scope in json.loads(
            REGISTRY_FILE.with_name('company_additions.json').read_text(encoding='utf8')):
        url = 'https://' + address
        parsed = urlsplit(url)
        domestic = scope == 'china'
        rows.append(dict(company_id=key, name_zh=name, name_en=english, industry=industry,
                         ownership='domestic' if domestic else 'international',
                         category='software_services' if domestic else 'international',
                         enabled=True, checked_on='2026-12-18', campus=True if key == 'qiniu' else None,
                         entries=[dict(url=url, host=parsed.hostname, search_path=parsed.path.rstrip('/'),
                                       evidence_url=url, grade='B', scope=scope)]))
    return tuple(rows)


def _company_rows(expanded, latest=False, reviewed=False):
    rows = _registry_rows()
    if expanded or latest or reviewed:
        rows += _expansion_rows()
    if latest or reviewed:
        rows = _merged_rows(rows, _verification_rows())
    return _merged_rows(rows, _reviewed_rows()) + _additions() if reviewed else rows


@lru_cache(maxsize=8)
def load_registry(expanded: bool = False, *, latest: bool = False, reviewed: bool = False) -> tuple[Company, ...]:
    return tuple(Company(
        row['company_id'], row['name_zh'], row['industry'], row['category'],
        row.get('primary_city'), row.get('parent_company_id'), row['enabled'],
        tuple(RecruitmentEntry(**{
            key: value for key, value in entry.items() if key in RecruitmentEntry.__dataclass_fields__
        }) for entry in row['entries'] if entry['grade'] in VERIFIED_GRADES),
        row.get('ownership'), row.get('company_size'),
    ) for row in _company_rows(expanded, latest, reviewed))


def directory_companies(expanded: bool = False, *, latest: bool = False, reviewed: bool = False) -> list[dict]:
    companies = {company.company_id: company for company in load_registry(expanded, latest=latest, reviewed=reviewed)}
    cards = []
    for row in _company_rows(expanded, latest, reviewed):
        company = companies[row['company_id']]
        entrances = []
        if company.enabled:
            for entry in company.entries:
                parsed = urlsplit(entry.url)
                if parsed.scheme == 'https' and parsed.netloc.casefold() == entry.host.casefold():
                    entrances.append({'url': entry.url, 'scope': entry.scope, 'grade': entry.grade})
        grade = next((level for level in VERIFIED_GRADES if any(e['grade'] == level for e in entrances)), None)
        state = row.get('verification_status')
        if grade:
            state = 'verified'
        elif state not in UNVERIFIED_STATES:
            state = 'needs_review'
        card = {
            'id': company.company_id, 'name': company.name_zh, 'name_en': row['name_en'],
            'industry': company.industry, 'category': company.category,
            'market': 'international' if row.get('ownership') == 'international' else 'domestic',
            'grade': grade, 'status': 'verified' if grade else 'pending', 'entrances': entrances,
            'verification_status': state,
            'verification_note': row.get('verification_note') if state != 'verified' else None,
            'internship': row.get('internship') if grade else None,
            'campus': row.get('campus') if grade else None,
        }
        if expanded or latest or reviewed:
            card.update({
                'company_type': row.get('company_type'),
                'company_size': row.get('company_size'),
                'country_or_region': row.get('country_or_region'),
                'official_website': row.get('official_website') or row.get('homepage'),
                'career_page_url': entrances[0]['url'] if entrances else None,
                'ats_provider': row.get('ats_provider') if grade else None,
                'source_tier': grade,
                'last_verified_at': row.get('last_verified_at') or row.get('checked_on'),
                'internship_supported': card['internship'],
                'graduate_recruitment_supported': card['campus'],
                'last_job_found_at': row.get('last_job_found_at'),
            })
        if latest or reviewed:
            audit = row.get('v32_verification') or row.get('v31_verification', {})
            card.update(identity_verification=audit.get('identity_status', 'previously_recorded'),
                        entry_access=audit.get('entry_access', 'previously_recorded' if grade else 'unconfirmed'),
                        jd_readability=audit.get('jd_readability', 'unchecked'),
                        entry_evidence=[entry.evidence_url for entry in company.entries] if grade else [])
            if reviewed:
                card['audit_class'] = audit.get('class', 'prior')
        cards.append(card)
    return cards


@lru_cache(maxsize=1)
def entries_by_host() -> dict[str, tuple[tuple[Company, RecruitmentEntry], ...]]:
    by_host = {}
    for company in load_registry(reviewed=True):
        if company.enabled:
            for entry in company.entries:
                by_host.setdefault(entry.host, []).append((company, entry))
    return {host: tuple(sorted(rows, key=lambda row: -len(row[1].search_path))) for host, rows in by_host.items()}


def recruitment_source(url: str) -> tuple[Company, RecruitmentEntry] | None:
    try:
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc.casefold() != (parsed.hostname or '').casefold():
            return None
    except ValueError:
        return None
    for company, entry in entries_by_host().get(parsed.hostname, ()):
        if entry.contains(parsed.path):
            return company, entry
    return None


def matches_company_type(company: Company, preferences) -> bool:
    return company.category in preferences or ('international' in preferences and company.ownership == 'international')


def shortlist(direction: str, cities: tuple[str, ...] = (), *, limit: int = 10,
              as_of: date | None = None, expanded: bool = False,
              preferred_scope: str | None = None, preferred_industries=(),
              preferred_types=(), early=False, company_id: str | None = None) -> tuple[tuple[Company, RecruitmentEntry], ...]:
    role = roles().get(direction)
    sectors = role['industries'] if role else DIRECTION_INDUSTRIES.get(direction, DIRECTION_INDUSTRIES['software'])
    if expanded:
        sectors = (*sectors, *ADDITIONAL_V31_INDUSTRIES.get(direction, ()))
    day = (as_of or date.today()).isoformat()
    styles = {row['company_id']: bool(row.get('internship') or row.get('campus'))
              for row in _company_rows(True, reviewed=True)} if early else {}
    buckets: dict[str, list] = {}
    for company in load_registry(expanded or role is not None, reviewed=expanded):
        if not company.enabled or not company.entries:
            continue
        if company_id and company.company_id != company_id:
            continue
        industry_requested = any(word.casefold() in company.industry.casefold() for word in preferred_industries)
        if not company_id and (role or expanded) and company.industry not in sectors and not industry_requested:
            continue
        entry = min(company.entries, key=lambda item: (
            item.scope != (preferred_scope or 'china'),
            item.adapter not in ('tencent-json', 'baidu-page-json', 'greenhouse', 'smartrecruiters')
            and item.host != 'jobs.lever.co',
            item.host.startswith('www.'),
            item.grade != 'S', item.grade == 'B', len(item.search_path),
        ))
        if recruitment_source(entry.url) is None:
            continue
        rotation = blake2s(f'{day}:{direction}:{company.company_id}'.encode(), digest_size=4).digest()
        key = (bool(preferred_industries) and not industry_requested, company.industry not in sectors,
               bool(preferred_types) and not matches_company_type(company, preferred_types),
               not (company.primary_city and any(company.primary_city in city for city in cities)),
               early and not styles.get(company.company_id, False), rotation)
        group = (company.category, company.ownership) if expanded else company.category
        buckets.setdefault(group, []).append((key, company, entry))
    for bucket in buckets.values():
        # Use a stack to keep the selection round-robin across company categories.
        bucket.sort(key=lambda row: row[0], reverse=True)
    def source_key(entry):
        shared = entry.adapter in ('smartrecruiters', 'greenhouse') or entry.host == 'jobs.lever.co'
        if expanded and shared:
            return (entry.adapter if entry.adapter != 'official-page' else entry.host, (entry.board or entry.search_path).casefold())
        return (entry.host, '')

    picked, sources = [], set()
    if expanded:
        feeds = sorted((row for bucket in buckets.values() for row in bucket
                        if row[2].adapter in ('greenhouse', 'smartrecruiters') or row[2].host == 'jobs.lever.co'),
                       key=lambda row: row[0])
        for _, company, entry in feeds:
            if source_key(entry) not in sources:
                picked.append((company, entry))
                sources.add(source_key(entry))
            if len(picked) >= min(2, limit):
                break
    while len(picked) < limit and any(buckets.values()):
        for bucket in sorted(buckets.values(), key=lambda rows: rows[-1][0] if rows else (True,)):
            while bucket and source_key(bucket[-1][2]) in sources:
                bucket.pop()
            if bucket:
                _, company, entry = bucket.pop()
                picked.append((company, entry))
                sources.add(source_key(entry))
            if len(picked) == limit:
                break
    return tuple(picked)


def site_groups(entries: tuple[tuple[Company, RecruitmentEntry], ...], size: int = 5,
                *, max_chars: int = 93) -> tuple[str, ...]:
    groups, current = [], []
    for _, entry in entries:
        site = 'site:' + entry.host + entry.search_path
        if len(site) > max_chars:
            continue
        if len(current) == size or len(' OR '.join([*current, site])) > max_chars:
            groups.append(' OR '.join(current))
            current = []
        current.append(site)
    if current:
        groups.append(' OR '.join(current))
    return tuple(groups)
