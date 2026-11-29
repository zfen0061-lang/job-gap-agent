import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from company_registry import recruitment_source, shortlist, site_groups
from jd_sources import INTERNSHIP, NOISE, DeepSeekJobSource, Job, job_from_page
from job_discovery import (
    baidu_internships, baidu_row, baidu_state, fetch_public_job, official_detail, public_link,
    tencent_internships,
)
from public_recruiting import greenhouse_jobs, job_from_official_page, official_listing_links, read_official_job
from recruitment_browser import is_dynamic_posting


# Search queries never contain user-written text, contact details or preferences.
PUBLIC_TOPICS = {
    'agent': ('AI Agent 应用研发', 'Agent'),
    'backend': ('后端开发', '后端'),
    'data': ('数据分析', '数据分析'),
    'product_ops': ('AI 产品运营', '产品运营'),
    'test': ('测试开发', '测试'),
    'software': ('软件开发', '开发'),
}
PUBLIC_TERMS = {'Python', 'Java', 'SQL', 'LangGraph', 'RAG', 'Pandas', 'FastAPI', 'pytest'}
PUBLIC_ENGLISH = {'agent': 'AI agent engineer', 'backend': 'backend engineer', 'data': 'data analyst',
                  'product_ops': 'product operations', 'test': 'software test engineer',
                  'software': 'software developer'}
DIRECT_TITLES = {
    'agent': r'Agent|人工智能|大模型|智能体|LLM',
    'backend': r'backend|后端|服务端', 'data': r'data (analyst|analytic)|数据分析|分析师',
    'product_ops': r'product|operations|产品|运营', 'test': r'test|quality|测试|质量',
    'software': r'engineer|developer|研发|开发|工程',
}
SEARCH_DOMAINS = (
    'site:jobs.bytedance.com OR site:careers.tencent.com OR site:talent.baidu.com',
    'site:campus.alibaba.com OR site:zhaopin.meituan.com OR site:careers.trip.com '
    'OR site:job.xiaohongshu.com OR site:zhaopin.jd.com',
)


def _baidu_detail(url: str) -> dict:
    detail = baidu_state(url).get('detailData')
    return detail if isinstance(detail, dict) else {}


def verify_job(job: Job, source: DeepSeekJobSource | None, *, read_official: bool = False,
               on_read_failure: Callable[[str], None] | None = None) -> Job:
    url = official_detail(job.url) if job.url else None
    if not url or job.retrieval == 'expired':
        return job
    parsed = urlsplit(url)
    if parsed.hostname == 'talent.baidu.com':
        detail = _baidu_detail(url)
        if detail.get('isValid') is False:
            return Job(job.title, job.text, url, 'expired')
        scope = parsed.path.split('/')[3].upper()
        verified = baidu_row(detail.get('postInfo'), url, scope=scope, engineering_only=False)
        if verified and detail.get('isValid') is True:
            return verified
        if not source:
            return Job(job.title, job.text, url, 'official-search')
    if job.retrieval in ('tencent-json', 'official-page-json', 'official-page-html', 'greenhouse-json'):
        return job
    if read_official:
        if is_dynamic_posting(url) or parsed.hostname == 'www.hairobotics.com':
            attempt = read_official_job(url, known_title=job.title, known_text=job.text)
            if attempt.stop and not attempt.job and on_read_failure is not None:
                on_read_failure(f'{job.title[:120]}｜{attempt.reason}')
            if attempt.job or attempt.stop:
                return attempt.job or job
        elif direct := job_from_official_page(url, known_title=job.title, known_text=job.text):
            return direct
    if not source:
        return job
    try:
        fetch = source.post('fetch', {'url': url})
    except RuntimeError:
        return job
    if not isinstance(fetch, dict):
        return job
    for key in ('url', 'final_url'):
        if fetch.get(key) and official_detail(str(fetch[key])) != url:
            return job
    title = str(fetch.get('title') or '').strip()
    body = str(fetch.get('content') or '')
    if NOISE.search(body):
        return Job(job.title, job.text, url, 'expired')
    return job_from_page(url, title, body, 'fetch') or job


def load_career_job(source: DeepSeekJobSource | None, link: str) -> Job:
    url = public_link(link)
    if not url:
        raise ValueError('请提供公开 HTTPS 岗位链接，或粘贴 JD。')
    parsed = urlsplit(url)
    if parsed.hostname == 'talent.baidu.com' and official_detail(url):
        detail = _baidu_detail(url)
        if detail.get('isValid') is False:
            raise ValueError('招聘页面已失效，不能用于推荐。可以粘贴旧 JD 做参考分析。')
        scope = parsed.path.split('/')[3].upper()
        job = baidu_row(detail.get('postInfo'), url, scope=scope, engineering_only=False)
        if job and detail.get('isValid') is True:
            return job
    if official_detail(url):
        local = read_official_job(url)
        if local.job and local.job.retrieval != 'expired':
            return local.job
        if local.stop or source is None:
            raise ValueError(local.reason or '暂时无法读取该来源的公开 JD。请粘贴原文后继续。')
    if source is None:
        raise ValueError('暂时无法读取该来源的公开 JD。请粘贴原文后继续。')
    return fetch_public_job(source, url, try_official=False)


def discover_direction(source: DeepSeekJobSource | None, direction: str, terms: tuple[str, ...],
                       employment_type: str | None, *, registry: bool = False,
                       cities: tuple[str, ...] = ()) -> tuple[list[Job], list[str]]:
    topic, keyword = PUBLIC_TOPICS[direction]
    search_terms = ' '.join(term for term in terms if term in PUBLIC_TERMS)
    role_type = {'internship': '实习', 'full_time': '全职招聘'}.get(employment_type, '招聘')
    notices = []
    direct = []
    entries = shortlist(direction, cities) if registry else ()
    china = tuple(pair for pair in entries if pair[1].scope == 'china')
    international = tuple(pair for pair in entries if pair[1].scope == 'global')
    global_topic = PUBLIC_ENGLISH[direction]
    global_type = 'internship' if employment_type == 'internship' else 'jobs'
    search_groups = (
        [(topic, role_type, group) for group in site_groups(
            china, max_chars=125 - len(topic + role_type + search_terms),
        )]
        + [(global_topic, global_type, group) for group in site_groups(
            international, max_chars=125 - len(global_topic + global_type + search_terms),
        )]
    ) if registry else [(topic, role_type, group) for group in SEARCH_DOMAINS]
    title_pattern = re.compile(DIRECT_TITLES[direction], re.I)

    def acceptable(title, url):
        intern = bool(INTERNSHIP.search(title) or '/INTERN/' in url.upper())
        return (employment_type != 'internship' or intern) and (employment_type != 'full_time' or not intern)

    def read_entry(entry):
        if entry.adapter == 'greenhouse':
            return greenhouse_jobs(entry, title_pattern, employment_type)
        return [
            posting for link, title in official_listing_links(entry, title_filter=lambda title: bool(title_pattern.search(title)))
            if acceptable(title, link)
            and (posting := job_from_official_page(link, known_title=title))
        ][:2]

    with ThreadPoolExecutor(max_workers=4) as pool:
        calls = []
        if employment_type != 'full_time':
            calls.extend((
                pool.submit(tencent_internships, topic, keyword=keyword, limit=2),
                pool.submit(baidu_internships, topic, keyword=keyword),
            ))
        if employment_type != 'internship':
            calls.append(pool.submit(baidu_internships, topic, keyword=keyword, scope='SOCIAL'))
        if registry:
            page_entries = [entry for _, entry in entries if entry.adapter == 'official-page']
            api_entries = [entry for _, entry in entries if entry.adapter == 'greenhouse']
            calls.extend(pool.submit(read_entry, entry) for entry in (api_entries[:1] + page_entries[:2]))
        candidates = {}

        def search(spec):
            label, kind, domain = spec
            query = f'{label} {kind} {search_terms} {domain}'
            try:
                response = source.post('search', {'query': query, 'count': 10, 'need_content': True})
            except RuntimeError:
                return []
            rows = response.get('results') if isinstance(response, dict) else None
            return rows if isinstance(rows, list) else []

        if source:
            for group in pool.map(search, search_groups):
                for row in group[:10]:
                    if not isinstance(row, dict):
                        continue
                    url = official_detail(str(row.get('url') or ''))
                    title = str(row.get('title') or '').strip()
                    body = str(row.get('content') or '')
                    if not url or url in candidates or (registry and not recruitment_source(url)):
                        continue
                    if not acceptable(title, url):
                        continue
                    if NOISE.search(body) and title:
                        candidates[url] = Job(title, body[:6000], url, 'official-search' if registry else 'expired')
                    elif job := job_from_page(url, title, body, 'official-search'):
                        candidates[url] = job
                    elif registry and title_pattern.search(title):
                        candidates[url] = Job(title, '', url, 'official-search')
            if not candidates:
                notices.append(f'{topic} 暂未从公开检索中获得可回查的岗位正文。')
        for future in calls:
            direct.extend(future.result())
        if registry:
            direct = [job for job in direct if job.url and recruitment_source(job.url)]
        direct_by_url = {official_detail(job.url) or job.url: job for job in direct if job.url}
        search_only = [job for url, job in candidates.items() if url not in direct_by_url]
        available = (list(direct_by_url.values()) + search_only)[:12]
        selected = {job.url for job in [item for item in available if item.retrieval == 'official-search'][:(5 if registry else 2)]}
        selected.update(job.url for job in [item for item in available if item.retrieval == 'baidu-page-json'][:2])

        def verify_candidate(job):
            if job.url in selected:
                if registry:
                    return verify_job(job, source, read_official=True, on_read_failure=notices.append)
                return verify_job(job, source)
            if job.retrieval == 'baidu-page-json':
                return Job(job.title, job.text, job.url, 'official-search')
            return job

        return list(pool.map(verify_candidate, available)), notices
