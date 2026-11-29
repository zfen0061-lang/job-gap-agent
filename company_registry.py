import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from hashlib import blake2s
from pathlib import Path
from urllib.parse import unquote, urlsplit


REGISTRY_FILE = Path(__file__).with_name('data') / 'company_registry.json'
DIRECTION_INDUSTRIES = {
    'agent': ('人工智能', '机器人', '云计算', '互联网研发'),
    'backend': ('软件服务', '云计算', '互联网研发', '金融科技', '通信', '电商'),
    'data': ('数据服务', '金融科技', '电商', '跨境电商', '人工智能', '软件服务'),
    'product_ops': ('互联网研发', '跨境电商', '教育科技', '电商', '游戏', '人工智能'),
    'test': ('智能制造', '智能硬件', '游戏', '机器人', '通信', '软件服务'),
    'software': ('软件服务', '智能制造', '芯片', '游戏', '互联网研发'),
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

    @property
    def recruiting_group(self) -> str:
        return self.parent_company_id or self.company_id


@lru_cache(maxsize=1)
def _registry_rows() -> tuple[dict, ...]:
    return tuple(json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies'])


@lru_cache(maxsize=1)
def load_registry() -> tuple[Company, ...]:
    return tuple(Company(
        row['company_id'], row['name_zh'], row['industry'], row['category'],
        row.get('primary_city'), row.get('parent_company_id'), row['enabled'],
        tuple(RecruitmentEntry(**{
            key: value for key, value in entry.items() if key in RecruitmentEntry.__dataclass_fields__
        }) for entry in row['entries'] if entry['grade'] in VERIFIED_GRADES),
    ) for row in _registry_rows())


def directory_companies() -> list[dict]:
    companies = {company.company_id: company for company in load_registry()}
    cards = []
    for row in _registry_rows():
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
        cards.append({
            'id': company.company_id, 'name': company.name_zh, 'name_en': row['name_en'],
            'industry': company.industry, 'category': company.category,
            'market': 'international' if row.get('ownership') == 'international' else 'domestic',
            'grade': grade, 'status': 'verified' if grade else 'pending', 'entrances': entrances,
            'verification_status': state,
            'verification_note': row.get('verification_note') if state != 'verified' else None,
            'internship': row.get('internship') if grade else None,
            'campus': row.get('campus') if grade else None,
        })
    return cards


@lru_cache(maxsize=1)
def entries_by_host() -> dict[str, tuple[tuple[Company, RecruitmentEntry], ...]]:
    by_host = {}
    for company in load_registry():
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


def shortlist(direction: str, cities: tuple[str, ...] = (), *, limit: int = 10,
              as_of: date | None = None) -> tuple[tuple[Company, RecruitmentEntry], ...]:
    sectors = DIRECTION_INDUSTRIES.get(direction, DIRECTION_INDUSTRIES['software'])
    day = (as_of or date.today()).isoformat()
    buckets: dict[str, list] = {}
    for company in load_registry():
        if not company.enabled or not company.entries:
            continue
        entry = min(company.entries, key=lambda item: (
            item.scope != 'china', item.adapter not in ('tencent-json', 'baidu-page-json', 'greenhouse'),
            item.host.startswith('www.'),
            item.grade != 'S', item.grade == 'B', len(item.search_path),
        ))
        if recruitment_source(entry.url) is None:
            continue
        rotation = blake2s(f'{day}:{direction}:{company.company_id}'.encode(), digest_size=4).digest()
        key = (company.industry not in sectors, not (
            company.primary_city and any(company.primary_city in city for city in cities)
        ), rotation)
        buckets.setdefault(company.category, []).append((key, company, entry))
    for bucket in buckets.values():
        # Use a stack to keep the selection round-robin across company categories.
        bucket.sort(key=lambda row: row[0], reverse=True)
    picked, hosts = [], set()
    while len(picked) < limit and any(buckets.values()):
        for bucket in buckets.values():
            while bucket and bucket[-1][2].host in hosts:
                bucket.pop()
            if bucket:
                _, company, entry = bucket.pop()
                picked.append((company, entry))
                hosts.add(entry.host)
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
