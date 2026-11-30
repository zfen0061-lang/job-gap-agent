import json
import re
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from html import escape, unescape
from html.parser import HTMLParser
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from company_registry import RecruitmentEntry, recruitment_source
from jd_sources import INTERNSHIP, JD_HEADING, NOISE, Job, job_from_page
from recruitment_browser import is_dynamic_posting, read_rendered_posting


ROOT = 'https://boards-api.greenhouse.io/v1/boards/'
SMARTRECRUITERS_ROOT = 'https://api.smartrecruiters.com/v1/companies/'
GREENHOUSE_BOARD = re.compile(r'[a-z0-9][a-z0-9_-]{1,50}')
WORKDAY_HOST = re.compile(r'([a-z0-9-]+)\.wd\d+\.myworkdayjobs\.com')
WORKDAY_PATH = re.compile(r'/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)(/job/[^?#]+)')
MAX_BODY = 1_800_000
BOARD_LABEL = re.compile(r'\b(?:search (?:all )?(?:jobs|roles)|(?:view|see|find|browse|explore) (?:all |open |available )?(?:jobs|roles|positions|vacancies))\b|'
                         r'查看(?:全部)?(?:职位|岗位)|(?:职位|岗位)搜索|职位列表', re.I)
BOARD_PATH = re.compile(r'/(?:[a-z]{2,6}(?:[-_][a-z]{2})?/){0,2}(?:search(?:-jobs|-results)?|jobs?-search|job-list|open-positions|'
                        r'all-jobs|jobs|vacancies|careers/(?:search|jobs)|jobsearch)/?', re.I)
_LISTINGS = {}
_CACHE_LOCK = Lock()
EARLY_TITLE = re.compile(r'实习|校招|管培|初级|助理|\b(?:intern(?:ship)?|graduate|trainee|assistant|junior|entry.level|associate)\b', re.I)
SENIOR_TITLE = re.compile(r'总监|副总裁|高级专家|\b(?:vice president|SVP|director|head of|senior staff|'
                          r'engineering manager|principal engineer)\b', re.I)


def opportunity_title_priority(title):
    if not isinstance(title, str):
        return 1
    if SENIOR_TITLE.search(title):
        return 2
    return 0 if EARLY_TITLE.search(title) else 1


@dataclass(frozen=True)
class OfficialRead:
    job: Job | None = None
    reason: str = ''
    stop: bool = False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_public(url: str, accept: str, *, follow=None, report=None) -> tuple[str, int | None]:
    # A caller may authorize one redirect inside a verified recruitment scope.
    headers = {'Accept': accept, 'User-Agent': 'JobGapAgent/3.3 (public job listings)'}
    request = Request(url, headers=headers)
    retry_available = True
    for attempt in range(3):
        try:
            with build_opener(NoRedirect()).open(request, timeout=5) as response:
                body = response.read(MAX_BODY + 1)
                size = len(body)
                if report:
                    report('body_limit' if size > MAX_BODY else 'ok',
                           {'response_bytes': size, 'format': response.headers.get_content_type(), 'http': response.status})
                if size <= MAX_BODY:
                    return body.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'), response.status
                break
        except HTTPError as error:
            with error:
                target = urljoin(request.full_url, error.headers.get('Location', ''))
                redirected = error.code in (301, 302, 307, 308)
                if report:
                    report('redirect' if redirected else f'http_{error.code}',
                           {'http': error.code, 'redirect_host': urlsplit(target).hostname if redirected else None})
                if follow and redirected and target != request.full_url and follow(target):
                    follow = None
                    request = Request(target, headers=headers)
                    continue
                return '', error.code
        except (OSError, URLError, ValueError, LookupError) as error:
            reason = error.reason if isinstance(error, URLError) else error
            if report:
                report('transport_error', {'error_type': type(reason).__name__, 'attempt': attempt + 1})
            if not retry_available or not isinstance(reason, (TimeoutError, ConnectionResetError, ssl.SSLEOFError)):
                break
            retry_available = False
    return '', None


def _read_listing(url, observer, metrics=None):
    if observer is None and metrics is None:
        return read_public(url, 'text/html')[0], url
    with _CACHE_LOCK:
        cached = _LISTINGS.get(url)
    if cached and cached[0] > monotonic():
        if observer:
            observer(url, 'cache_hit')
        if metrics:
            metrics('listing_transport', 'cache_hit', {'url': url, 'response_bytes': len(cached[1].encode())})
        return cached[1], cached[2]
    owner = recruitment_source(url)
    resolved = url

    def allow_redirect(target):
        nonlocal resolved
        parsed = urlsplit(target)
        registered = recruitment_source(target)
        if (owner and registered and registered[0].company_id == owner[0].company_id
                and not parsed.query and not parsed.fragment
                and (BOARD_PATH.fullmatch(parsed.path) or parsed.path.rstrip('/') == urlsplit(url).path.rstrip('/'))):
            resolved = target
            return True
        return False

    options = {'follow': allow_redirect}
    if metrics:
        options['report'] = lambda state, info: metrics('listing_transport', state, {'url': url, **info})
    html, status = read_public(url, 'text/html', **options)
    if observer:
        observer(url, 'redirect_read' if html and resolved != url else 'read' if html else
                 f'http_{status}' if status else 'network_or_size_limit')
    if html:
        with _CACHE_LOCK:
            if len(_LISTINGS) >= 48:
                _LISTINGS.pop(next(iter(_LISTINGS)))
            _LISTINGS[url] = (monotonic() + 120, html, resolved)
    return html, resolved


class ListingHTML(HTMLParser):
    def __init__(self, content: str):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.search_forms: list[str] = []
        self.search_fields: dict[str, str] = {}
        self._form_action = None
        self.json_ld: list[str] = []
        self.text: list[str] = []
        self.headings: list[str] = []
        self.first_heading_end = None
        self._script = None
        self._link = None
        self._hidden = False
        self._heading = None
        self.feed(content)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        media = (attrs.get('type') or '').split(';', 1)[0].strip().casefold()
        if tag == 'script' and media in ('application/ld+json', 'application/json'):
            self._script = []
        if tag in ('script', 'style'):
            self._hidden = True
        if tag == 'h1':
            self._heading = []
        if tag == 'a' and attrs.get('href'):
            self._link = (attrs['href'], [])
        if tag == 'form' and (attrs.get('method') or 'get').casefold() == 'get' and attrs.get('action'):
            self.search_forms.append(attrs['action'])
            self._form_action = attrs['action']
        if tag == 'input' and self._form_action and (attrs.get('type') or 'text').casefold() in ('text', 'search'):
            field = attrs.get('name') or ''
            if field.casefold() in ('q', 'keyword', 'keywords', 'search', 'searchterm', 'searchquery'):
                self.search_fields.setdefault(self._form_action, field)
        if tag in ('p', 'br', 'li', 'div', 'h1', 'h2', 'h3', 'ul', 'main', 'section'):
            self.text.append('\n')

    def handle_data(self, data):
        if self._script is not None:
            self._script.append(data)
        if not self._hidden:
            self.text.append(data)
            if self._heading is not None:
                self._heading.append(data)
            if self._link:
                self._link[1].append(data)

    def handle_endtag(self, tag):
        if tag == 'form':
            self._form_action = None
        if tag == 'script' and self._script is not None:
            self.json_ld.append(''.join(self._script))
            self._script = None
        if tag in ('script', 'style'):
            self._hidden = False
        if tag == 'a' and self._link:
            href, texts = self._link
            self.links.append((href, ' '.join(texts).strip()))
            self._link = None
        if tag == 'h1' and self._heading is not None:
            self.headings.append(' '.join(''.join(self._heading).split()))
            if self.first_heading_end is None:
                self.first_heading_end = len(self.text)
            self._heading = None


def plain(content: str) -> str:
    parsed = ListingHTML(unescape(content))
    return '\n'.join(line.strip() for line in ''.join(parsed.text).splitlines() if line.strip())


def _job_postings(value):
    if isinstance(value, list):
        for row in value:
            yield from _job_postings(row)
    elif isinstance(value, dict):
        kind = value.get('@type')
        if kind == 'JobPosting' or isinstance(kind, list) and 'JobPosting' in kind:
            yield value
        for key in ('@graph', 'itemListElement', 'item', 'mainEntity', 'props', 'pageProps', 'data', 'jobs', 'jobPosting'):
            child = value.get(key)
            if isinstance(child, (dict, list)):
                yield from _job_postings(child)


def _location(data) -> str:
    locations = data if isinstance(data, list) else [data]
    names = []
    for place in locations:
        address = place.get('address') if isinstance(place, dict) else None
        if isinstance(address, dict):
            names.extend(value for label in ('addressLocality', 'addressRegion', 'addressCountry')
                         if isinstance(value := address.get(label), str) and value)
    return '、'.join(dict.fromkeys(names))


def _public_json(url, metrics=None):
    args = {'report': lambda state, info: metrics('api_transport', state, {'url': url, **info})} if metrics else {}
    raw, status = read_public(url, 'application/json', **args)
    try:
        value = json.loads(raw)
    except ValueError:
        value = None
    return (value if isinstance(value, dict) else {}), status


def _workday_route(url):
    parts = urlsplit(url)
    host = WORKDAY_HOST.fullmatch(parts.hostname or '')
    route = WORKDAY_PATH.fullmatch(parts.path.rstrip('/'))
    if (parts.scheme == 'https' and host and route
            and not re.search(r'(?:^|/)\.{1,2}(?:/|$)|%(?:2e|2f|5c)|\\', route[2], re.I)):
        return parts.hostname, host[1], route[1], route[2]
    return None


def _workday_detail(url, route, metrics, known_title, known_text):
    from job_discovery import public_link

    host, tenant, site, path = route
    payload, status = _public_json(f'https://{host}/wday/cxs/{tenant}/{site}{path}', metrics)
    if status in (401, 403, 429):
        return OfficialRead(reason=f'招聘网站限制了本次读取（HTTP {status}）。请通过原始链接查看。', stop=True)
    info = payload.get('jobPostingInfo')
    if status != 200 or not isinstance(info, dict) or not isinstance(info.get('externalUrl'), str):
        return None
    reference = public_link(info['externalUrl'])
    if not reference or _workday_route(reference) != route:
        return OfficialRead(reason='招聘接口返回的岗位与原始链接不一致。', stop=True)
    if info.get('posted') is False:
        closed = Job(known_title or str(info.get('title') or '已失效岗位'), known_text, url, 'expired')
        return OfficialRead(closed, '官网显示该岗位已失效。', True)
    if info.get('posted') is not True or info.get('canApply') is not True:
        return OfficialRead(reason='官网暂未确认该岗位可申请。请通过原始链接核对。', stop=True)
    title, description = info.get('title'), info.get('jobDescription')
    if isinstance(title, str) and isinstance(description, str):
        place = info['location'] if isinstance(info.get('location'), str) else ''
        kind = info.get('timeType')
        if isinstance(kind, str) and kind:
            description = f'<p>岗位性质：{escape(kind)}</p>{description}'
        if job := _jd(title, description, place, url, 'workday-json'):
            return OfficialRead(job)
    return OfficialRead(reason='Workday 公开接口未提供可核对的岗位正文。', stop=True)


def smartrecruiters_job(entry, identifier, expected_url=None):
    from job_discovery import official_detail

    if (entry.adapter != 'smartrecruiters' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,50}', entry.board or '')
            or not re.fullmatch(r'\d{8,22}', identifier)):
        return None
    row, _ = _public_json(f'{SMARTRECRUITERS_ROOT}{entry.board}/postings/{identifier}')
    if str(row.get('id')) != identifier or row.get('active') is not True or row.get('visibility') != 'PUBLIC':
        return None
    url = official_detail(str(row.get('postingUrl') or ''))
    match = recruitment_source(url) if url else None
    if (not match or match[1] != entry or expected_url and expected_url != url or not isinstance(row.get('name'), str)):
        return None
    job_ad = row.get('jobAd')
    sections = job_ad.get('sections') if isinstance(job_ad, dict) else None
    if not isinstance(sections, dict):
        return None
    texts = []
    for name in ('jobDescription', 'qualifications', 'additionalInformation'):
        data = sections.get(name)
        if isinstance(data, dict) and isinstance(data.get('text'), str) and data['text'].strip():
            texts.append(('<h3>任职要求</h3>' if name == 'qualifications' else '') + data['text'])
    location = row.get('location')
    place = '、'.join(str(location[key]) for key in ('city', 'region', 'country')
                     if isinstance(location, dict) and location.get(key))
    return _jd(row['name'], '<br>'.join(texts), place, url, 'smartrecruiters-json')


def smartrecruiters_jobs(entry, title_pattern, employment_type, *, keyword=None, observe=None, metrics=None, session=None, early=False):
    if (entry.adapter != 'smartrecruiters' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,50}', entry.board or '')
            or not recruitment_source(entry.url)):
        return []
    query = {'limit': 40 if keyword else 100, 'destination': 'PUBLIC'}
    if keyword:
        query['q'] = keyword
    url = f'{SMARTRECRUITERS_ROOT}{entry.board}/postings?{urlencode(query)}'
    read = (lambda: _public_json(url, metrics)) if metrics else (lambda: _public_json(url))
    (row, status), reused = session.read(url, read) if session else (read(), False)
    listings = row.get('content')
    if not isinstance(listings, list):
        if metrics:
            metrics('api_parse', 'invalid_payload' if status == 200 else 'not_read', {'url': url})
        if observe:
            observe(f'http_{status}' if status else 'network_or_size_limit', 0)
        return []
    if observe:
        observe('no_openings' if row.get('totalFound') == 0 else 'read', len(listings))
    jobs = []
    ids = set()
    candidates = duplicates = 0
    if early:
        listings = sorted(listings[:100], key=lambda row: opportunity_title_priority(row.get('name'))
                          if isinstance(row, dict) else 1)
    for item in listings[:100]:
        if not isinstance(item, dict) or not isinstance(item.get('name'), str) or not title_pattern.search(item['name']):
            continue
        intern = bool(INTERNSHIP.search(item['name']))
        if (employment_type == 'internship' and not intern) or (employment_type == 'full_time' and intern):
            continue
        identifier = str(item.get('id') or '')
        if identifier in ids:
            duplicates += 1
            continue
        ids.add(identifier)
        candidates += 1
        if session:
            job, _ = session.read((urlsplit(url).path, identifier), lambda: smartrecruiters_job(entry, identifier))
        else:
            job = smartrecruiters_job(entry, identifier)
        if job:
            jobs.append(job)
        if len(jobs) >= 3 or candidates >= 4:
            break
    if metrics:
        metrics('api_parse', 'read' if jobs else 'no_confirmed_details' if candidates else 'no_relevant_titles',
                {'url': url, 'rows': len(listings), 'matched_links': candidates, 'jd_read': len(jobs),
                 'duplicates': duplicates, 'cache_hit': reused, 'format': 'json'})
    return jobs


def lever_jobs(entry, title_pattern, employment_type, *, expected_url=None, observe=None, metrics=None, session=None, early=False):
    from job_discovery import official_detail

    slug = entry.search_path.strip('/')
    if (entry.host != 'jobs.lever.co' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,50}', slug)
            or not recruitment_source(entry.url)):
        return []
    identifier = urlsplit(expected_url).path.rsplit('/', 1)[-1] if expected_url else ''
    if identifier and official_detail(expected_url) != expected_url:
        return []
    tail = f'/{identifier}?mode=json' if identifier else '?mode=json&limit=40'
    endpoint = f'https://api.lever.co/v0/postings/{slug}{tail}'
    args = {'report': lambda s, info: metrics('api_transport', s, {'url': endpoint, **info})} if metrics else {}
    read = lambda: read_public(endpoint, 'application/json', **args)
    (body, status), reused = session.read(endpoint, read) if session else (read(), False)
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None
    rows = [payload] if isinstance(payload, dict) and identifier else payload if isinstance(payload, list) else []
    if observe:
        observe('read' if rows else 'no_openings' if payload == [] else
                f'http_{status}' if status else 'network_or_size_limit', len(rows))
    jobs = []
    ids = set()
    matched = duplicates = 0
    if early:
        rows = sorted(rows[:40], key=lambda row: opportunity_title_priority(row.get('text'))
                      if isinstance(row, dict) else 1)
    for row in rows[:40]:
        if not isinstance(row, dict) or not isinstance(title := row.get('text'), str):
            continue
        url = official_detail(str(row.get('hostedUrl') or ''))
        match = recruitment_source(url) if url else None
        if (not match or match[1] != entry or urlsplit(url).path.rsplit('/', 1)[-1] != row.get('id')
                or expected_url and url != expected_url or not title_pattern.search(title)):
            continue
        categories = row.get('categories') if isinstance(row.get('categories'), dict) else {}
        commitment = str(categories.get('commitment') or '')
        intern = bool(INTERNSHIP.search(title + ' ' + commitment))
        if (employment_type == 'internship' and not intern) or (employment_type == 'full_time' and intern):
            continue
        if url in ids:
            duplicates += 1
            continue
        ids.add(url)
        matched += 1
        parts = [row.get('description') or row.get('descriptionPlain')]
        if isinstance(row.get('lists'), list):
            for section in row['lists']:
                if isinstance(section, dict) and isinstance(section.get('content'), str):
                    heading = section.get('text')
                    parts.append((f'<h3>{escape(heading)}</h3>' if isinstance(heading, str) else '') + section['content'])
        if commitment:
            parts.insert(0, '岗位性质：' + escape(commitment))
        if job := _jd(title, '<br>'.join(part for part in parts if isinstance(part, str)),
                      str(categories.get('location') or ''), url, 'lever-json'):
            jobs.append(job)
        if len(jobs) >= 3:
            break
    if metrics:
        state = ('read' if jobs else 'no_confirmed_details' if matched else 'no_relevant_titles' if rows else
                 'no_openings' if payload == [] else 'invalid_payload' if status == 200 else 'not_read')
        metrics('api_parse', state, {'url': endpoint, 'rows': len(rows), 'matched_links': matched,
                'jd_read': len(jobs), 'duplicates': duplicates, 'cache_hit': reused, 'format': 'json' if payload is not None else None})
    return jobs


def _jd(title: str, description: str, location: str, url: str, retrieval: str) -> Job | None:
    text = plain(description)
    if not title.strip() or len(text) < 100 or NOISE.search(text):
        return None
    location_line = f'工作地点：{location}\n' if location else ''
    return Job(title.strip()[:160], (location_line + '职位描述：\n' + text)[:6000], url, retrieval)


def _structured_postings(page: ListingHTML):
    for raw in page.json_ld:
        try:
            yield from _job_postings(json.loads(raw))
        except (ValueError, RecursionError):
            continue


def _visible_posting(page: ListingHTML, url: str) -> Job | None:
    headings = [title for title in dict.fromkeys(page.headings) if title]
    if len(headings) != 1 or re.fullmatch(
        r'(?:job opportunities|find jobs|search jobs|open positions|careers|职位列表|岗位搜索|招聘职位)',
        headings[0], re.I,
    ):
        return None
    title = headings[0]
    body = '\n'.join(line.strip() for line in ''.join(page.text[page.first_heading_end:]).splitlines()
                     if line.strip())[:12000]
    first_heading = JD_HEADING.search(body)
    if first_heading is None:
        return None
    # A generic careers footer is not an open or closed position.
    footer = re.search(r'(?im)^\s*(?:similar jobs|related jobs|equal opportunity employer|相似职位|推荐岗位)\s*$',
                       body[first_heading.end():])
    if footer:
        body = body[:first_heading.end() + footer.start()]
    return job_from_page(url, title[:160], body, 'official-page-html')


def read_official_job(url: str, *, known_title: str = '', known_text: str = '', metrics=None,
                      allow_render=True) -> OfficialRead:
    from job_discovery import official_detail, opening_identity

    owner = recruitment_source(url)
    if not owner or not official_detail(url):
        return OfficialRead(reason='该链接暂未识别为已核验的官方职位详情。')
    if route := _workday_route(url):
        if result := _workday_detail(url, route, metrics, known_title, known_text):
            return result

    transport = None

    def observe_transport(state, info):
        nonlocal transport
        transport = info.get('error_type', state)
        if metrics:
            metrics('detail_transport', state, {'url': url, **info})

    args = {'report': observe_transport}
    greenhouse = owner[1].adapter == 'greenhouse'

    def same_posting(target):
        normalized = official_detail(target)
        if normalized == official_detail(url):
            return True
        registered = recruitment_source(target)
        return bool(greenhouse and normalized and registered and registered[1].adapter == 'greenhouse'
                    and opening_identity(normalized) == opening_identity(url))

    if not allow_render or greenhouse:
        args['follow'] = lambda target: not urlsplit(target).fragment and same_posting(target)
    html, status = read_public(url, 'text/html', **args)
    if status == 410:
        expired = Job(known_title, known_text, url, 'expired') if known_title else None
        return OfficialRead(expired, '官网显示该岗位已失效。', True)
    if status in (401, 403, 429):
        return OfficialRead(reason=f'招聘网站限制了本次读取（HTTP {status}）。请通过原始链接查看。', stop=True)
    if not html:
        detail = {
            'TimeoutError': '连接招聘网站超时，请稍后重试或粘贴 JD。',
            'SSLEOFError': '招聘网站 TLS 连接中断，请打开原始链接核对。',
            'SSLError': '招聘网站 TLS 连接失败，请打开原始链接核对。',
            'SSLCertVerificationError': '招聘网站 TLS 证书无法核验，请打开原始链接核对。',
            'body_limit': '招聘页面超过自动读取上限，请粘贴 JD。',
        }.get(transport, '暂时无法连接招聘网站，请打开原始链接核对。')
        reason = f'招聘页面未返回可读内容（HTTP {status}）。' if status else detail
        return OfficialRead(reason=reason, stop=is_dynamic_posting(url))
    page = ListingHTML(html)
    postings = list(_structured_postings(page))
    if not postings:
        job = _visible_posting(page, url)
        if job:
            return OfficialRead(job)
        if is_dynamic_posting(url):
            if not allow_render:
                return OfficialRead(reason='公开页面未提供可直接核验的正文，请打开原链接或粘贴 JD。', stop=True)
            title, text, reason = read_rendered_posting(url)
            if not reason and NOISE.search(text):
                return OfficialRead(Job(title or known_title, text or known_text, url, 'expired'),
                                    '官网显示该岗位已失效。', True)
            rendered = job_from_page(url, title, text, 'official-page-html')
            return OfficialRead(rendered, reason or ('' if rendered else '浏览器未找到可核对的职位正文。'), True)
        return OfficialRead(reason='招聘页面未返回可单独核对的职位正文。')
    if len(postings) != 1:
        exact = [posting for posting in postings if isinstance(posting.get('url'), str)
                 and same_posting(urljoin(url, posting['url']))]
        if len(exact) != 1:
            return OfficialRead(reason='页面包含多个职位，无法确认该链接对应的职位正文。')
        postings = exact[:1]
    posting = postings[0]
    if isinstance(posting.get('url'), str) and not same_posting(urljoin(url, posting['url'])):
        return OfficialRead(reason='招聘页标明的职位链接与请求的链接不一致。', stop=True)
    title, text = posting.get('title'), posting.get('description')
    if not isinstance(title, str) or not isinstance(text, str):
        return OfficialRead(reason='招聘页缺少职位标题或正文。')
    try:
        deadline = date.fromisoformat(str(posting.get('validThrough', ''))[:10])
    except ValueError:
        deadline = None
    if (deadline and deadline < date.today()) or NOISE.search(plain(text)):
        return OfficialRead(Job(title[:160], known_text or plain(text)[:6000], url, 'expired'),
                            '官网显示该岗位已失效。', True)
    job = _jd(title, text, _location(posting.get('jobLocation')), url, 'official-page-json')
    return OfficialRead(job, '' if job else '公开职位正文信息不足。')


def job_from_official_page(url: str, *, known_title: str = '', known_text: str = '') -> Job | None:
    return read_official_job(url, known_title=known_title, known_text=known_text).job


def official_listing_links(entry: RecruitmentEntry, limit: int = 3, *,
                           title_filter: Callable[[str], bool] | None = None,
                           follow_board: bool = False, observer=None, metrics=None, session=None, early=False,
                           search_phrase='') -> list[tuple[str, str]]:
    from job_discovery import official_detail, public_link

    owner = recruitment_source(entry.url)
    if not owner:
        return []
    def open_page(url):
        if not session:
            return _read_listing(url, observer, metrics)
        value, reused = session.read(('html', url), lambda: _read_listing(url, observer, metrics))
        if reused and observer:
            observer(url, 'cache_hit' if value[0] else 'reused_unavailable')
        return value

    html, listing_url = open_page(entry.url)
    if not html:
        if metrics:
            metrics('listing_parse', 'page_unavailable', {'url': listing_url})
        return []
    page = ListingHTML(html)
    matches = {}

    def collect(contents, base_url):
        structured = [(posting['url'], posting['title']) for posting in _structured_postings(contents)
                      if isinstance(posting.get('url'), str) and isinstance(posting.get('title'), str)]
        recognized = relevant = duplicates = outside_scope = 0
        links = [*structured, *contents.links]
        if early:
            links.sort(key=lambda link: opportunity_title_priority(link[1]))
        for href, title in links:
            url = official_detail(urljoin(base_url, href)) if title else None
            source = recruitment_source(url) if url else None
            if not source or source[0].company_id != owner[0].company_id:
                outside_scope += int(bool(source))
                continue
            recognized += 1
            if title_filter and not title_filter(title):
                continue
            relevant += 1
            if url in matches:
                duplicates += 1
            elif len(matches) < limit:
                matches[url] = title
        if metrics:
            state = 'matched' if relevant else 'no_relevant_titles' if recognized else 'no_detail_links'
            metrics('listing_parse', state, {'url': base_url, 'anchors': len(contents.links), 'structured': len(structured),
                    'detail_links': recognized, 'matched_links': relevant, 'duplicates': duplicates, 'outside_scope': outside_scope})

    collect(page, listing_url)
    if follow_board and len(matches) < limit:
        boards = [
            (href, label) for href, label in page.links
            if BOARD_LABEL.search(' '.join(label.split()))
            or BOARD_PATH.fullmatch(urlsplit(urljoin(listing_url, href)).path)
        ]
        if metrics:
            boards.extend((path, '公開搜尋') for path in page.search_forms)
        for href, _ in boards:
            requested = urljoin(listing_url, href)
            board = public_link(requested)
            parsed = urlsplit(board) if board else None
            if not parsed or parsed.query or parsed.fragment or not BOARD_PATH.fullmatch(parsed.path):
                continue
            source = recruitment_source(board)
            if not source or source[0].company_id != owner[0].company_id or board == public_link(listing_url):
                continue
            if (session or parsed.hostname == 'circleci.com') and urlsplit(requested).path.endswith('/') and not board.endswith('/'):
                board += '/'
            if field := page.search_fields.get(href):
                if search_phrase:
                    board += '?' + urlencode({field: search_phrase[:80]})
            html, board_url = open_page(board)
            if html:
                collect(ListingHTML(html), board_url)
            elif metrics:
                metrics('listing_parse', 'page_unavailable', {'url': board_url})
            break
    return list(matches.items())


def greenhouse_jobs(entry: RecruitmentEntry, role_title: re.Pattern, employment_type: str | None,
                    *, limit: int = 2, metrics=None, session=None, early=False) -> list[Job]:
    from job_discovery import official_detail

    owner = recruitment_source(entry.url)
    if entry.adapter != 'greenhouse' or not owner or not GREENHOUSE_BOARD.fullmatch(entry.board or ''):
        return []
    endpoint = f'{ROOT}{entry.board}/jobs'
    options = {'report': lambda state, info: metrics('api_transport', state, {'url': endpoint, **info})} if metrics else {}
    read = lambda: read_public(endpoint, 'application/json', **options)
    (body, status), reused = session.read(endpoint, read) if session else (read(), False)
    try:
        listing = json.loads(body)
    except ValueError:
        if metrics:
            metrics('api_parse', 'invalid_payload' if status == 200 else 'not_read', {'url': endpoint, 'cache_hit': reused})
        return []
    rows = listing.get('jobs') if isinstance(listing, dict) else None
    if early and isinstance(rows, list):
        rows = sorted(rows, key=lambda row: opportunity_title_priority(row.get('title')) if isinstance(row, dict) else 1)
    results = []
    checked_details = duplicates = 0
    visited = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        title, identifier = str(row.get('title') or ''), row.get('id')
        if type(identifier) is not int or identifier < 1 or not role_title.search(title):
            continue
        intern = bool(INTERNSHIP.search(title))
        if (employment_type == 'internship' and not intern) or (employment_type == 'full_time' and intern):
            continue
        url = official_detail(str(row.get('absolute_url') or ''))
        target = recruitment_source(url) if url else None
        if not target or target[0].company_id != owner[0].company_id:
            continue
        if checked_details >= limit + 1:
            break
        if identifier in visited:
            duplicates += 1
            continue
        visited.add(identifier)
        checked_details += 1
        detail_url = f'{ROOT}{entry.board}/jobs/{identifier}'
        (detail_body, _), _ = session.read(detail_url, lambda: read_public(detail_url, 'application/json')) if session else (
            read_public(detail_url, 'application/json'), False)
        try:
            detail = json.loads(detail_body)
        except ValueError:
            continue
        if not isinstance(detail, dict) or detail.get('id') != identifier or detail.get('absolute_url') != row.get('absolute_url'):
            continue
        location = detail.get('location')
        description = str(detail.get('content') or '')
        place = str(location.get('name') or '') if isinstance(location, dict) else ''
        if place.casefold() in ('hybrid', 'in-office', 'onsite', 'remote'):
            location_line = re.search(r'(?im)^\s*(?:available |office )?locations?\s*:\s*([^\n]{2,110})', plain(description))
            place = location_line[1].strip() if location_line else ''
        if job := _jd(title, description, place, url, 'greenhouse-json'):
            results.append(job)
        if len(results) >= limit:
            break
    if metrics:
        metrics('api_parse', 'read' if results else 'no_confirmed_details' if checked_details else 'no_relevant_titles',
                {'url': endpoint, 'rows': len(rows) if isinstance(rows, list) else 0, 'matched_links': checked_details,
                 'jd_read': len(results), 'duplicates': duplicates, 'cache_hit': reused, 'format': 'json'})
    return results
