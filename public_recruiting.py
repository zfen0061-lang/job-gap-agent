import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from html import unescape
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from company_registry import RecruitmentEntry, recruitment_source
from jd_sources import INTERNSHIP, JD_HEADING, NOISE, Job, job_from_page
from recruitment_browser import is_dynamic_posting, read_rendered_posting


ROOT = 'https://boards-api.greenhouse.io/v1/boards/'
GREENHOUSE_BOARD = re.compile(r'[a-z0-9][a-z0-9_-]{1,50}')
MAX_BODY = 1_800_000


@dataclass(frozen=True)
class OfficialRead:
    job: Job | None = None
    reason: str = ''
    stop: bool = False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_public(url: str, accept: str) -> tuple[str, int | None]:
    # Callers provide a configured entry, a checked same-company detail, or a fixed API host.
    request = Request(url, headers={'Accept': accept, 'User-Agent': 'JobGapAgent/2.0 (public job listings)'})
    try:
        with build_opener(NoRedirect()).open(request, timeout=5) as response:
            body = response.read(MAX_BODY + 1)
            if len(body) <= MAX_BODY:
                return body.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'), response.status
    except HTTPError as error:
        return '', error.code
    except (OSError, URLError, ValueError, LookupError):
        pass
    return '', None


class ListingHTML(HTMLParser):
    def __init__(self, content: str):
        super().__init__()
        self.links: list[tuple[str, str]] = []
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
        if tag == 'script' and (attrs.get('type') or '').casefold() == 'application/ld+json':
            self._script = []
        if tag in ('script', 'style'):
            self._hidden = True
        if tag == 'h1':
            self._heading = []
        if tag == 'a' and attrs.get('href'):
            self._link = (attrs['href'], [])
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
        if value.get('@graph'):
            yield from _job_postings(value['@graph'])


def _location(data) -> str:
    locations = data if isinstance(data, list) else [data]
    names = []
    for place in locations:
        address = place.get('address') if isinstance(place, dict) else None
        if isinstance(address, dict):
            names.extend(value for label in ('addressLocality', 'addressRegion', 'addressCountry')
                         if isinstance(value := address.get(label), str) and value)
    return '、'.join(dict.fromkeys(names))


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


def read_official_job(url: str, *, known_title: str = '', known_text: str = '') -> OfficialRead:
    from job_discovery import official_detail

    if not recruitment_source(url) or not official_detail(url):
        return OfficialRead(reason='该链接暂未识别为已核验的官方职位详情。')
    html, status = read_public(url, 'text/html')
    if status == 410:
        expired = Job(known_title, known_text, url, 'expired') if known_title else None
        return OfficialRead(expired, '官网显示该岗位已失效。', True)
    if status in (401, 403, 429):
        return OfficialRead(reason=f'招聘网站限制了本次读取（HTTP {status}）。请通过原始链接查看。', stop=True)
    if not html:
        reason = f'招聘页面未返回可读内容（HTTP {status}）。' if status else '招聘网站暂不可达或返回内容超过读取上限。'
        return OfficialRead(reason=reason, stop=is_dynamic_posting(url))
    page = ListingHTML(html)
    postings = list(_structured_postings(page))
    if not postings:
        job = _visible_posting(page, url)
        if job:
            return OfficialRead(job)
        if is_dynamic_posting(url):
            title, text, reason = read_rendered_posting(url)
            if not reason and NOISE.search(text):
                return OfficialRead(Job(title or known_title, text or known_text, url, 'expired'),
                                    '官网显示该岗位已失效。', True)
            rendered = job_from_page(url, title, text, 'official-page-html')
            return OfficialRead(rendered, reason or ('' if rendered else '浏览器未找到可核对的职位正文。'), True)
        return OfficialRead(reason='招聘页面未返回可单独核对的职位正文。')
    if len(postings) != 1:
        return OfficialRead(reason='页面包含多个职位，无法确认该链接对应的职位正文。')
    posting = postings[0]
    if isinstance(posting.get('url'), str):
        canonical = official_detail(urljoin(url, posting['url']))
        if canonical != official_detail(url):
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
                           title_filter: Callable[[str], bool] | None = None) -> list[tuple[str, str]]:
    from job_discovery import official_detail

    owner = recruitment_source(entry.url)
    if not owner:
        return []
    html, _ = read_public(entry.url, 'text/html')
    page = ListingHTML(html)
    structured = [(posting['url'], posting['title']) for posting in _structured_postings(page)
                  if isinstance(posting.get('url'), str) and isinstance(posting.get('title'), str)]
    matches = {}
    for href, title in [*structured, *page.links]:
        if not title or title_filter and not title_filter(title):
            continue
        url = official_detail(urljoin(entry.url, href))
        source = recruitment_source(url) if url else None
        if source and source[0].company_id == owner[0].company_id:
            matches.setdefault(url, title)
            if len(matches) >= limit:
                break
    return list(matches.items())


def greenhouse_jobs(entry: RecruitmentEntry, role_title: re.Pattern, employment_type: str | None,
                    *, limit: int = 2) -> list[Job]:
    from job_discovery import official_detail

    owner = recruitment_source(entry.url)
    if entry.adapter != 'greenhouse' or not owner or not GREENHOUSE_BOARD.fullmatch(entry.board or ''):
        return []
    body, _ = read_public(f'{ROOT}{entry.board}/jobs', 'application/json')
    try:
        listing = json.loads(body)
    except ValueError:
        return []
    rows = listing.get('jobs') if isinstance(listing, dict) else None
    results = []
    checked_details = 0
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
        checked_details += 1
        detail_body, _ = read_public(f'{ROOT}{entry.board}/jobs/{identifier}', 'application/json')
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
    return results
