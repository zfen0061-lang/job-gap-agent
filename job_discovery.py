import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from company_registry import recruitment_source, shortlist
from jd_sources import DeepSeekJobSource, ENGINEERING, INTERNSHIP, Job, canonical_url, job_from_page


COMPANIES = {
    '字节跳动': ('jobs.bytedance.com',), '腾讯': ('careers.tencent.com', 'join.qq.com', 'tencent.wd1.myworkdayjobs.com'),
    '百度': ('talent.baidu.com',), '阿里巴巴': ('talent.alibaba.com', 'campus.alibaba.com'),
    '美团': ('zhaopin.meituan.com', 'campus.meituan.com'), '小米': ('hr.xiaomi.com',),
    '京东': ('zhaopin.jd.com', 'campus.jd.com'), '网易': ('hr.163.com', 'campus.163.com'),
    '快手': ('zhaopin.kuaishou.cn', 'campus.kuaishou.cn'), '拼多多': ('careers.pddglobalhr.com', 'careers.pinduoduo.com'),
    '华为': ('career.huawei.com',), '滴滴': ('talent.didiglobal.com', 'campus.didiglobal.com'),
    '蚂蚁集团': ('talent.antgroup.com',), '小红书': ('job.xiaohongshu.com', 'campus.xiaohongshu.com'),
    '哔哩哔哩': ('jobs.bilibili.com',), '携程': ('careers.trip.com',),
    'OPPO': ('careers.oppo.com',), 'vivo': ('hr.vivo.com',),
    '联想': ('talent.lenovo.com.cn', 'jobs.lenovo.com'), '大疆': ('we.dji.com',),
    '米哈游': ('jobs.mihoyo.com',), '科大讯飞': ('campus.iflytek.com',),
    '360': ('campus.360.cn',), '比亚迪': ('job.byd.com',),
}
COMPANY_BY_HOST = {host: company for company, hosts in COMPANIES.items() for host in hosts}
TRACKING_KEYS = {'spm', 'ref', 'referral', 'referral_code', 'from', 'source'}
PRIVATE_KEYS = {'token', 'access_token', 'auth', 'session', 'sessionid', 'password', 'signature', '_signature'}
DETAIL_ROUTE = re.compile(
    r'(?i)(?:job|position|post|vacancy|recruit)[/_-]?(?:detail|description|info)'
    r'|/(?:jobs?|positions?|vacancies|detail)/(?:\d{4,}|[\w-]{6,})(?=$|[/#?])'
    r'|/(?:job|job-details)/[\w%/-]+(?:_?R\d{1,}|/\d{5,})(?=$|[/#?])'
)
DETAIL_ID = {'jobid', 'jobcode', 'positionid', 'postid', 'vacancyid', 'recruitid', 'gh_jid'}
TECH_TERMS = ('Python', 'Java', 'Go', 'RAG', 'LangChain', 'Pydantic', 'LLM', 'DeepSeek',
              'Playwright', 'pytest', 'Docker', 'TypeScript', 'MCP', 'SQL', 'Git')
BAIDU_STATE_VALUE = re.compile(r'"(?:\\.|[^"\\])*"|(?<=:)\s*undefined(?=\s*[,}])')
FETCH_RETRIEVALS = {'fetch', 'search', 'official-search', 'tencent-json', 'baidu-page-json', 'public-fetch',
                    'verified-fetch', 'official-page-json', 'official-page-html', 'greenhouse-json', 'smartrecruiters-json',
                    'lever-json', 'workday-json'}


def public_link(link: str) -> str | None:
    try:
        parsed = urlsplit(link.strip())
        host = parsed.hostname or ''
        if parsed.scheme != 'https' or not host or parsed.netloc.casefold() != host.casefold():
            return None
    except ValueError:
        return None
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z][a-z0-9-]+', host, re.I):
        return None
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        return None
    if host.endswith(('.local', '.localhost', '.internal', '.test', '.invalid')):
        return None
    params = parse_qsl(parsed.query, keep_blank_values=True)
    fragment_params = parse_qsl(parsed.fragment.partition('?')[-1]) if '?' in parsed.fragment else []
    if any(key.casefold() in PRIVATE_KEYS for key, _ in params + fragment_params):
        return None
    retained = [(key, val) for key, val in params if not key.casefold().startswith('utm_') and key.casefold() not in TRACKING_KEYS]
    return urlunsplit(('https', host.lower(), parsed.path.rstrip('/') or '/', urlencode(retained),
                       parsed.fragment if parsed.fragment.startswith('/') else ''))


def official_detail(link: str) -> str | None:
    url = public_link(link)
    if not url:
        return None
    parsed = urlsplit(url)
    registered = recruitment_source(url)
    if parsed.hostname not in COMPANY_BY_HOST and not registered:
        return None
    exact = canonical_url(url)
    if exact:
        return exact
    if parsed.hostname == 'circleci.com' and registered:
        circleci = re.fullmatch(r'/careers/jobs/(\d{5,20})', parsed.path)
        if circleci:
            advertised = [value for key, value in parse_qsl(parsed.query) if key.casefold() == 'gh_jid']
            if advertised and advertised != [circleci[1]]:
                return None
            return f'https://circleci.com/careers/jobs/{circleci[1]}/?gh_jid={circleci[1]}'
    if (registered and registered[0].company_id == 'haid'
            and re.fullmatch(r'/(?:index\.php/)?join-us/recruitment/[a-z0-9]+(?:-[a-z0-9]+)*', parsed.path)):
        return url
    if registered and registered[1].adapter == 'smartrecruiters' and re.fullmatch(
        rf'/{re.escape(registered[1].board or "")}/\d{{8,22}}-[a-zA-Z0-9_%.-]+', parsed.path
    ):
        return url
    if registered and parsed.hostname == 'jobs.lever.co' and re.fullmatch(
        rf'{re.escape(registered[1].search_path)}/[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}}', parsed.path
    ):
        return url
    if parsed.hostname in ('jobs.bytedance.com', 'careers.tencent.com', 'talent.baidu.com'):
        return None
    fragment_path, _, fragment_query = parsed.fragment.partition('?')
    ids = parse_qsl(parsed.query) + parse_qsl(fragment_query)
    if any(
        key.casefold() in DETAIL_ID and re.fullmatch(r'[\w-]{5,}', value) for key, value in ids
    ) and (parsed.hostname in COMPANY_BY_HOST or re.search(r'career|recruit|job|vacanc|position', parsed.path, re.I)):
        return url
    last_segment = (fragment_path or parsed.path).rstrip('/').rsplit('/', 1)[-1].casefold()
    if last_segment in ('home', 'index', 'search', 'campus', 'intern', 'internship', 'careers', 'job-list', 'list'):
        return None
    if DETAIL_ROUTE.search(parsed.path) or DETAIL_ROUTE.search(fragment_path):
        return url
    return None


def opening_identity(url: str) -> str:
    normalized = official_detail(url) or public_link(url) or url
    source = recruitment_source(normalized)
    if not source:
        return normalized
    company, entry = source
    if entry.adapter == 'smartrecruiters':
        segment = urlsplit(normalized).path.rsplit('/', 1)[-1]
        if ident := re.match(r'(\d{8,22})-', segment):
            return f'smartrecruiters:{company.company_id}:{entry.board}:{ident[1]}'
    if entry.adapter == 'greenhouse':
        path = urlsplit(normalized).path
        if ident := re.search(r'/jobs/(\d+)/?$', path):
            return f'greenhouse:{company.company_id}:{entry.board}:{ident[1]}'
    parsed = urlsplit(normalized)
    items = urlencode(sorted(parse_qsl(parsed.query, keep_blank_values=True)))
    return urlunsplit(parsed._replace(query=items))


def job_source_metadata(job: Job) -> dict:
    kind = job.retrieval
    if kind in ('snapshot', 'synthetic', 'user_provided', 'user_edited'):
        source_type = kind
    elif not job.url:
        source_type = 'none'
    elif kind in FETCH_RETRIEVALS:
        source_type = 'official' if official_detail(job.url) else 'public_page'
    else:
        source_type = 'user_provided'
    result = {'source_type': source_type, 'retrieval': kind}
    if source_type == 'official' and job.url and (registered := recruitment_source(job.url)):
        company, entry = registered
        result.update(company_id=company.company_id, source_grade=entry.grade, source_scope=entry.scope)
    return result


def company_name(link: str | None) -> str:
    if not link:
        return ''
    registered = recruitment_source(link)
    return registered[0].name_zh if registered else COMPANY_BY_HOST.get(urlsplit(link).hostname, '')


def fetch_public_job(source: DeepSeekJobSource | None, link: str, *, try_official: bool = True) -> Job:
    url = public_link(link)
    if not url:
        raise ValueError('请提供可公开访问的 HTTPS 职位链接，或者直接粘贴 JD 正文。')
    exact = canonical_url(url)
    if exact and source is not None:
        if url.startswith('https://talent.baidu.com/jobs/detail/INTERN/'):
            detail = baidu_state(url).get('detailData') or {}
            if detail.get('isValid') is True:
                job = baidu_row(detail.get('postInfo'), url)
                if job:
                    return job
            if detail.get('isValid') is False:
                raise ValueError('官网显示该岗位已失效。可粘贴 JD 正文继续分析。')
        return source.fetch_job(url)
    reason = ''
    if try_official and official_detail(url):
        from public_recruiting import read_official_job
        local = read_official_job(url)
        if local.job and local.job.retrieval != 'expired':
            return local.job
        reason = local.reason
        if local.stop:
            raise ValueError(reason)
    if source is None:
        raise ValueError(reason or '暂时无法读取该来源的公开 JD。请粘贴原文后继续。')
    try:
        page = source.post('fetch', {'url': url})
    except RuntimeError as error:
        raise RuntimeError(f'这个链接暂时读不到公开正文。{error} 请粘贴 JD 正文继续。') from None
    if isinstance(page, dict):
        job = job_from_page(url, str(page.get('title') or '').strip(), str(page.get('content') or ''), 'public-fetch')
        if job:
            return job
    raise ValueError('这个链接没有返回可识别的职位正文。请打开原页面并粘贴 JD 正文。')


def resume_direction(resume: str) -> tuple[str, tuple[str, ...]]:
    # Only fixed vocabulary enters the search query. Resume text is never sent to Search.
    captured = tuple(term for term in TECH_TERMS if re.search(r'(?<![\w])' + re.escape(term) + r'(?![A-Za-z0-9_])',
                                                              resume, re.I | re.ASCII))
    if re.search(r'Agent|智能体|大模型|RAG|LLM', resume, re.I):
        return 'AI Agent 应用研发实习', captured
    if re.search(r'pytest|测试开发|自动化测试|Playwright', resume, re.I):
        return '测试开发实习', captured
    return '软件研发实习', captured


def search_queries(direction: str, terms: tuple[str, ...]) -> list[str]:
    role = 'agent' if 'Agent' in direction else 'test' if '测试' in direction else 'software'
    primary_hosts = list(dict.fromkeys([
        'jobs.bytedance.com', 'careers.tencent.com', 'talent.baidu.com',
        *(entry.host for _, entry in shortlist(role, limit=12)),
    ]))
    word = next((item for item in terms if item in ('Python', 'Java', 'TypeScript')), '')
    query = f'{direction} {word}'.strip()
    groups = []
    domains = []
    for host in primary_hosts:
        scoped = f'site:{host}'
        if len(domains) == 3 or len(f"{query} {' OR '.join([*domains, scoped])}") > 128 and domains:
            groups.append(f"{query} {' OR '.join(domains)}")
            domains = []
        domains.append(scoped)
    if domains:
        groups.append(f"{query} {' OR '.join(domains)}")
    return groups


def tencent_json(endpoint: str, parameters: dict, *, observe=None) -> dict:
    url = f'https://careers.tencent.com/tencentcareer/api/post/{endpoint}?' + urlencode(parameters)
    request = Request(url, headers={'Accept': 'application/json', 'Referer': 'https://careers.tencent.com/search.html',
                                   'User-Agent': 'Mozilla/5.0'})
    try:
        with urlopen(request, timeout=8) as response:
            if observe:
                observe('api_transport', 'ok')
            payload = json.load(response)
    except (OSError, ValueError) as error:
        if observe:
            status = getattr(error, 'code', None)
            observe('api_parse' if isinstance(error, ValueError) else 'api_transport',
                    'invalid_payload' if isinstance(error, ValueError) else f'http_{status}' if status else 'transport_error')
        return {}
    data = payload.get('Data') if isinstance(payload, dict) else None
    if observe and not isinstance(data, dict):
        observe('api_parse', 'invalid_payload')
    return data if isinstance(data, dict) else {}


def tencent_internships(direction: str, *, keyword: str | None = None, limit: int = 4, observe=None) -> list[Job]:
    keyword = keyword or ('Agent' if 'Agent' in direction else '测试' if '测试' in direction else '开发')
    common = {'language': 'zh-cn'}
    options = {'observe': observe} if observe else {}
    rows = tencent_json('Query', {**common, 'keyword': keyword, 'attrId': '3', 'pageIndex': 1, 'pageSize': 5}, **options).get('Posts', [])
    jobs = []
    for row in rows[:limit] if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        post_id = str(row.get('PostId') or '')
        if not INTERNSHIP.search(str(row.get('RecruitPostName') or '')) or not re.fullmatch(r'\d{6,25}', post_id):
            continue
        detail = tencent_json('ByPostId', {**common, 'postId': post_id}, **options)
        title = str(detail.get('RecruitPostName') or '')
        if not detail or not INTERNSHIP.search(title):
            continue
        source_url = public_link(str(detail.get('PostURL') or ''))
        if not source_url or urlsplit(source_url).hostname != 'tencent.wd1.myworkdayjobs.com':
            source_url = f'https://careers.tencent.com/jobdesc.html?postId={post_id}'
        text = '\n'.join((f'工作地点：{detail.get("LocationName", "")}', f'岗位职责：{detail.get("Responsibility", "")}',
                          f'任职要求：{detail.get("Requirement", "")}'))
        job = job_from_page(source_url, title, text, 'tencent-json')
        if job:
            jobs.append(job)
    return jobs


def baidu_state(url: str, *, observe=None) -> dict:
    request = Request(url, headers={'Accept': 'text/html', 'User-Agent': 'Mozilla/5.0'})
    try:
        with urlopen(request, timeout=8) as response:
            if observe:
                observe('api_transport', 'ok')
            html = response.read(1_500_000).decode('utf-8')
        marker = re.search(r'<script[^>]*>\s*window\.__USE_SSR__\s*=\s*true;\s*window\.__INITIAL_DATA__\s*=\s*', html)
        if not marker:
            if observe:
                observe('api_parse', 'invalid_payload')
            return {}
        raw = html[marker.end():].split('</script>', 1)[0]
        repaired = BAIDU_STATE_VALUE.sub(lambda match: match[0] if match[0].startswith('"') else 'null', raw)
        payload, _ = json.JSONDecoder().raw_decode(repaired)
    except (OSError, ValueError) as error:
        if observe:
            status = getattr(error, 'code', None)
            observe('api_parse' if isinstance(error, ValueError) else 'api_transport',
                    'invalid_payload' if isinstance(error, ValueError) else f'http_{status}' if status else 'transport_error')
        return {}
    return payload if isinstance(payload, dict) else {}


def baidu_row(row, expected_url: str | None = None, *, scope: str = 'INTERN', engineering_only: bool = True) -> Job | None:
    if not isinstance(row, dict):
        return None
    url = canonical_url(f'https://talent.baidu.com/jobs/detail/{scope}/' + str(row.get('postId') or ''))
    if not url or (expected_url and url != expected_url):
        return None
    title = str(row.get('name') or '')
    if engineering_only and not ENGINEERING.search(title):
        return None
    text = '\n'.join((f'工作地点：{row.get("workPlace", "")}', f'岗位职责：{row.get("workContent", "")}',
                      f'任职要求：{row.get("serviceCondition", "")}'))
    return job_from_page(url, title, text, 'baidu-page-json')


def baidu_internships(direction: str, *, keyword: str | None = None, scope: str = 'INTERN', observe=None) -> list[Job]:
    use_engineering_filter = keyword is None
    keyword = keyword or ('Agent' if 'Agent' in direction else '测试' if '测试' in direction else '开发')
    parameters = {'recruitType': scope, 'keyWord': keyword, 'postType': '1'}
    options = {'observe': observe} if observe else {}
    payload = baidu_state('https://talent.baidu.com/jobs/list?' + urlencode(parameters), **options).get('listData')
    rows = payload.get('listDetailData', []) if isinstance(payload, dict) else []
    return [
        job for row in rows[:12] if (job := baidu_row(row, scope=scope, engineering_only=use_engineering_filter))
    ] if isinstance(rows, list) else []


def discover_jobs(source: DeepSeekJobSource, resume: str, limit: int = 10) -> tuple[str, list[Job], list[str]]:
    direction, terms = resume_direction(resume)
    notices = []
    candidates = {}

    def query(text):
        try:
            payload = source.post('search', {'query': text, 'count': 16, 'need_content': True})
        except RuntimeError as error:
            return [], str(error)
        return (payload.get('results', []) if isinstance(payload, dict) else []), ''

    def add(rows):
        for row in rows:
            if not isinstance(row, dict):
                continue
            link = official_detail(str(row.get('url') or ''))
            if not link or link in candidates or not recruitment_source(link):
                continue
            title = str(row.get('title') or '').strip()
            body = str(row.get('content') or '')
            if not INTERNSHIP.search(title + ' ' + link):
                continue
            candidates[link] = (title, body)

    with ThreadPoolExecutor(max_workers=4) as pool:
        official = [pool.submit(adapter, direction) for adapter in (tencent_internships, baidu_internships)]
        for rows, error in pool.map(query, search_queries(direction, terms)):
            add(rows)
            if error:
                notices.append(error)
        available = sum(bool(job_from_page(url, title, body)) for url, (title, body) in candidates.items())
        if available < limit:
            rows, error = query(direction + ' 招聘官网 职位详情')
            add(rows)
            if error:
                notices.append(error)

        def resolve(entry):
            url, (title, body) = entry
            job = job_from_page(url, title, body, 'official-search')
            if job and urlsplit(url).hostname in COMPANY_BY_HOST:
                return job
            try:
                return fetch_public_job(source, url)
            except (ValueError, RuntimeError):
                return None

        # Consider usable results first and cap extra network calls for thin results.
        ready, thin = [], []
        for entry in candidates.items():
            url, (title, body) = entry
            job = job_from_page(url, title, body, 'official-search')
            if job and urlsplit(url).hostname in COMPANY_BY_HOST:
                ready.append(job)
            else:
                thin.append(entry)
        if len(ready) < limit:
            ready.extend(job for job in pool.map(resolve, thin[:limit + 2]) if job)
        ready = [job for task in official for job in task.result()] + ready

    def relevance(job):
        title = job.title.casefold()
        body = job.text.casefold()
        topical = bool(re.search(r'agent|智能体|大模型|llm', title)) if 'Agent' in direction else bool(ENGINEERING.search(title))
        return (topical, sum(term.casefold() in body for term in terms))

    ranked = sorted(ready, key=relevance, reverse=True)
    jobs, surplus = [], []
    companies = Counter()
    fingerprints = set()
    seen_urls = set()
    for job in ranked:
        signature = re.sub(r'\W+', '', job.text).casefold()
        if signature in fingerprints or job.url in seen_urls:
            continue
        fingerprints.add(signature)
        seen_urls.add(job.url)
        company = company_name(job.url)
        if companies[company] >= 3:
            surplus.append(job)
        else:
            jobs.append(job)
            companies[company] += 1
    jobs = (jobs + surplus)[:limit]
    if len(jobs) < limit:
        notices.append(f'本次找到 {len(jobs)} 条可用官方详情，目标为 {limit} 条。')
    return direction, jobs, list(dict.fromkeys(notices))
