import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from urllib.parse import urlsplit

from career_catalog import role_terms, roles
from company_registry import recruitment_source, shortlist, site_groups
from jd_sources import INTERNSHIP, NOISE, DeepSeekJobSource, Job, job_from_page
from job_discovery import (
    baidu_internships, baidu_row, baidu_state, fetch_public_job, official_detail, opening_identity, public_link,
    tencent_internships,
)
from public_recruiting import (greenhouse_jobs, job_from_official_page, official_listing_links, read_official_job,
                              lever_jobs, smartrecruiters_job, smartrecruiters_jobs)
from recruitment_browser import is_dynamic_posting
from .recall import ROLE_SYNONYMS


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
for role_id, role in roles().items():
    PUBLIC_TOPICS[role_id] = (role['label'], role['query_en'])
    PUBLIC_ENGLISH[role_id] = role['query_en']
    DIRECT_TITLES[role_id] = role['title_pattern']
# Provider queries use public, predefined role terms. All returned titles are checked locally.
PUBLIC_POSTING_KEYWORDS = {
    'agent': 'AI', 'backend': 'backend', 'software': 'engineer', 'tech_support': 'support',
    'test': 'test', 'data': 'data analyst', 'product_ops': 'product', 'brand': 'marketing',
    'risk': 'risk analyst', 'energy_operations': 'energy',
}
NATIVE_RECRUITING_KEYWORDS = {
    'tech_support': '技术支持', 'brand': '市场营销', 'risk': '风控',
    'content': '内容', 'research_support': '研究助理',
}
EXPANDED_TITLES = {
    'tech_support': r'|Support Engineer|Support Specialist|Systems Implementation|IT Support',
    'brand': r'|Corporate (?:PR|Communications)|Marketing (?:Specialist|Coordinator|Manager|Intern|& Communications)',
    'agent': r'|\bAI\s*(?:&\s*Automation\s*)?(?:Engineer|Developer|Intern)|RAG',
    'data': r'|Analytics (?:Analyst|Intern)|数据运营分析',
    'visual': r'|\b(?:Graphic Designer|Creative Designer|UX Designer|UI Designer|Visual Designer)\b',
    'risk': r'|Risk (?:Management|Intern)|Compliance (?:Analyst|Intern)|信用风险',
    'research_support': r'|Research Associate|Research Intern|资料研究',
}

def career_title_pattern(direction):
    aliases = ROLE_SYNONYMS.get(direction)
    configured = DIRECT_TITLES[direction] + EXPANDED_TITLES.get(direction, '')
    return re.compile(configured + ('|' + aliases[0] if aliases else ''), re.I)

SEARCH_DOMAINS = (
    'site:jobs.bytedance.com OR site:careers.tencent.com OR site:talent.baidu.com',
    'site:campus.alibaba.com OR site:zhaopin.meituan.com OR site:careers.trip.com '
    'OR site:job.xiaohongshu.com OR site:zhaopin.jd.com',
)


def _baidu_detail(url: str) -> dict:
    detail = baidu_state(url).get('detailData')
    return detail if isinstance(detail, dict) else {}


def verify_job(job: Job, source: DeepSeekJobSource | None, *, read_official: bool = False,
               on_read_failure: Callable[[str], None] | None = None, static_only=False) -> Job:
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
    if job.retrieval in ('tencent-json', 'official-page-json', 'official-page-html', 'greenhouse-json',
                         'smartrecruiters-json', 'lever-json', 'workday-json'):
        return job
    if read_official and static_only:
        opened = read_official_job(url, known_title=job.title, known_text=job.text, allow_render=False)
        if opened.job:
            return opened.job
        if opened.reason and on_read_failure is not None:
            on_read_failure(f'{job.title[:120]}｜{opened.reason}')
        return Job(job.title, job.text, url, 'official-search')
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


def load_career_job(source: DeepSeekJobSource | None, link: str, *, static_only=False) -> Job:
    url = public_link(link)
    if not url:
        raise ValueError('请提供公开 HTTPS 岗位链接，或粘贴 JD。')
    parsed = urlsplit(url)
    if (registered := recruitment_source(url)) and registered[1].adapter == 'smartrecruiters' and official_detail(url):
        if posting := smartrecruiters_job(registered[1], parsed.path.split('/')[2].split('-')[0], url):
            return posting
    if parsed.hostname == 'jobs.lever.co' and registered and official_detail(url):
        postings = lever_jobs(registered[1], re.compile('.'), None, expected_url=url)
        if postings:
            return postings[0]
    if parsed.hostname == 'talent.baidu.com' and official_detail(url):
        detail = _baidu_detail(url)
        if detail.get('isValid') is False:
            raise ValueError('招聘页面已失效，不能用于推荐。可以粘贴旧 JD 做参考分析。')
        scope = parsed.path.split('/')[3].upper()
        job = baidu_row(detail.get('postInfo'), url, scope=scope, engineering_only=False)
        if job and detail.get('isValid') is True:
            return job
    if official_detail(url):
        local = read_official_job(url, **({'allow_render': False} if static_only else {}))
        if local.job and local.job.retrieval != 'expired':
            return local.job
        if local.stop or source is None:
            raise ValueError(local.reason or '暂时无法读取该来源的公开 JD。请粘贴原文后继续。')
    if source is None or static_only:
        raise ValueError('暂时无法读取该来源的公开 JD。请粘贴原文后继续。')
    return fetch_public_job(source, url, try_official=False)


def _source_priority(job):
    if job.retrieval == 'expired':
        return 3
    return 2 if job.text and job.retrieval in ('tencent-json', 'baidu-page-json', 'official-page-json',
           'official-page-html', 'greenhouse-json', 'smartrecruiters-json', 'lever-json', 'workday-json',
           'fetch', 'verified-fetch') else 1


def discover_direction(source: DeepSeekJobSource | None, direction: str, terms: tuple[str, ...],
                       employment_type: str | None, *, registry: bool = False,
                       cities: tuple[str, ...] = (), expanded: bool = False,
                       trace: list[dict] | None = None, preferred_scope: str | None = None,
                       industries=(), company_types=(), session=None, secondary=False, early=False,
                       company_id=None) -> tuple[list[Job], list[str]]:
    started = perf_counter()
    topic, keyword = PUBLIC_TOPICS[direction]
    specialized = roles().get(direction)
    allowed_terms = set(role_terms(specialized)) if specialized else PUBLIC_TERMS
    search_terms = ' '.join(term for term in terms if term in allowed_terms)
    role_type = {'internship': '实习', 'full_time': '全职招聘'}.get(employment_type, '招聘')
    notices = []
    direct = []
    flags = {'preferred_scope': preferred_scope} if preferred_scope else {}
    if industries or company_types:
        flags.update(preferred_industries=industries, preferred_types=company_types)
    if early:
        flags['early'] = True
    if secondary:
        flags['limit'] = 5
    if company_id:
        flags['company_id'] = company_id
    entries = shortlist(direction, cities, expanded=expanded, **flags) if registry else ()
    def event(stage, status, *, start=None, inputs=1, outputs=0, host=None, **detail):
        if trace is not None:
            trace.append({'direction': direction, 'stage': stage, 'status': status, 'input': inputs,
                          'output': outputs, 'success': outputs if status in ('read', 'redirect_read', 'cache_hit', 'selected', 'verified') else 0,
                          'failure': inputs if status.startswith(('http_', 'failed', 'network', 'limited', 'quota')) else 0,
                          'ms': round((perf_counter() - start) * 1000) if start is not None else None, 'host': host,
                          **detail})

    selected_ids = {company.company_id for company, _ in entries}
    aliases = ROLE_SYNONYMS.get(direction)
    if session:
        event('keywords', 'selected', start=started, inputs=len(terms), outputs=int(bool(aliases)),
              query_cn=aliases[2] if aliases else keyword, query_en=aliases[1] if aliases else PUBLIC_ENGLISH[direction],
              secondary=secondary)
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
    title_pattern = career_title_pattern(direction) if expanded else re.compile(DIRECT_TITLES[direction], re.I)

    def acceptable(title, url):
        intern = bool(INTERNSHIP.search(title) or '/INTERN/' in url.upper())
        return (employment_type != 'internship' or intern) and (employment_type != 'full_time' or not intern)

    def read_entry(entry):
        tick = perf_counter()
        adapter = ('lever' if entry.host == 'jobs.lever.co' else 'workday_site'
                   if entry.host.endswith('.myworkdayjobs.com') else entry.adapter)
        owner = recruitment_source(entry.url)
        source = {'adapter': adapter, 'company': owner[0].name_zh if owner else None, 'entry_url': entry.url,
                  'company_id': owner[0].company_id if owner else None}
        event('source_entry', 'attempted', start=tick, host=entry.host, **source)

        def metrics(stage, status, detail):
            event(stage, status, start=tick, host=entry.host, **source, **detail)

        opts = {'metrics': metrics, 'session': session, 'early': early} if session else {}
        if entry.adapter == 'smartrecruiters':
            vendor_keyword = (aliases[1] if session and aliases else PUBLIC_POSTING_KEYWORDS.get(direction) or global_topic)
            jobs = smartrecruiters_jobs(
                entry, title_pattern, employment_type, keyword=vendor_keyword if expanded else None,
                observe=lambda status, rows: event('official_api', status, start=tick, outputs=rows, host=entry.host, **source),
                **opts,
            )
            event('jd_read', 'read' if jobs else 'no_verified_rows', start=tick, outputs=len(jobs), host=entry.host)
            return jobs
        if expanded and entry.host == 'jobs.lever.co':
            rows = lever_jobs(entry, title_pattern, employment_type, observe=lambda status, count:
                              event('official_api', status, start=tick, outputs=count, host=entry.host, **source), **opts)
            event('jd_read', 'read' if rows else 'no_verified_rows', start=tick, outputs=len(rows), host=entry.host)
            return rows
        if entry.adapter == 'greenhouse':
            rows = greenhouse_jobs(entry, title_pattern, employment_type, **opts)
            event('official_api', 'read' if rows else 'no_verified_rows', start=tick, outputs=len(rows), host=entry.host)
            return rows
        flags = {'follow_board': True} if specialized or expanded else {}
        observed = []
        if trace is not None:
            def observe_page(url, status):
                observed.append(status)
                event('official_site', status, start=tick, outputs=int(status in ('read', 'redirect_read', 'cache_hit')),
                      host=urlsplit(url).hostname, url=url, **source)
            flags['observer'] = observe_page
        if session:
            flags.update(metrics=metrics, session=session, early=early,
                         search_phrase=(aliases[2] if entry.scope == 'china' else aliases[1]) if aliases else '')
        links = official_listing_links(entry, title_filter=lambda title: bool(title_pattern.search(title)), **flags)
        reachable = not observed or any(status in ('read', 'redirect_read', 'cache_hit') for status in observed)
        event('listing', 'read' if links else 'no_matching_links' if reachable else 'page_unavailable',
              start=tick, outputs=len(links), host=entry.host, **source)
        postings = []
        for link, title in links:
            if not acceptable(title, link):
                continue
            if expanded:
                detail_start = perf_counter()
                if session:
                    reading, reused = session.read(('official-detail', link), lambda: read_official_job(
                        link, known_title=title, metrics=metrics, allow_render=False))
                    if reused:
                        event('detail_transport', 'cache_hit', host=urlsplit(link).hostname, url=link, **source)
                else:
                    reading = read_official_job(link, known_title=title)
                posting = reading.job
                reason = reading.reason
                code = re.search(r'HTTP (\d{3})', reason)
                state = ('expired' if posting and posting.retrieval == 'expired' else 'read' if posting else
                         'http_' + code[1] if code else 'timeout' if '超时' in reason else
                         'tls_error' if 'TLS' in reason else 'body_limit' if '读取上限' in reason else
                         'network_or_size_limit' if '无法连接' in reason else 'unreadable')
                event('jd_read', state, start=detail_start, outputs=int(state == 'read'), host=urlsplit(link).hostname,
                      url=link, reason=reason or None, **source)
                if not posting:
                    notices.append(f'{title[:120]}｜{reading.reason or "公开入口可见，职位正文待核对。"}')
                    posting = Job(title, '', link, 'official-search')
            else:
                posting = job_from_official_page(link, known_title=title)
            if posting:
                postings.append(posting)
            if len(postings) == 2:
                break
        return postings

    def read_native(adapter, host, **kwargs):
        tick = perf_counter()
        owner_id = 'tencent' if host == 'careers.tencent.com' else 'baidu'
        details = {'company': '腾讯' if owner_id == 'tencent' else '百度', 'company_id': owner_id,
                   'adapter': 'tencent-json' if owner_id == 'tencent' else 'baidu-page-json'}
        def fetch():
            opts = {'observe': lambda stage, status: event(stage, status, start=tick, host=host, **details)} if session else {}
            return adapter(topic, **kwargs, **opts)
        rows, reused = session.read(('native', host, tuple(kwargs.items())), fetch) if session else (fetch(), False)
        relevant = [row for row in rows if title_pattern.search(row.title)] if expanded else rows
        event('official_api', 'read' if relevant else 'no_relevant_titles' if rows else 'no_verified_rows',
              start=tick, inputs=len(rows), outputs=len(relevant), host=host,
              query=kwargs.get('keyword'), scope=kwargs.get('scope','INTERN'), cache_hit=reused, **details)
        return relevant

    native_keyword = NATIVE_RECRUITING_KEYWORDS.get(direction) if specialized and expanded else keyword if not specialized else None
    if session and direction not in NATIVE_RECRUITING_KEYWORDS and aliases:
        native_keyword = aliases[2]
    if company_id in ('baidu', 'tencent') and not native_keyword:
        native_keyword = keyword
    with ThreadPoolExecutor(max_workers=3 if secondary else 4) as pool:
        calls = []
        if native_keyword and employment_type != 'full_time':
            if company_id in (None, 'tencent'):
                selected_ids.add('tencent')
                calls.append(pool.submit(read_native, tencent_internships, 'careers.tencent.com', keyword=native_keyword, limit=2))
            if company_id in (None, 'baidu') and (not secondary or company_id == 'baidu'):
                selected_ids.add('baidu')
                calls.append(pool.submit(read_native, baidu_internships, 'talent.baidu.com', keyword=native_keyword))
        if (company_id in (None, 'baidu') and native_keyword and employment_type != 'internship'
                and (not secondary or employment_type == 'full_time' or company_id == 'baidu')):
            selected_ids.add('baidu')
            calls.append(pool.submit(read_native, baidu_internships, 'talent.baidu.com', keyword=native_keyword, scope='SOCIAL'))
        event('registry', 'selected', start=started, inputs=len(selected_ids), outputs=len(selected_ids),
              secondary=secondary, company_ids=sorted(selected_ids))
        if registry:
            api_entries = [entry for _, entry in entries if entry.adapter in ('greenhouse', 'smartrecruiters')
                           or expanded and entry.host == 'jobs.lever.co']
            page_entries = [entry for _, entry in entries if entry.adapter == 'official-page' and entry not in api_entries]
            calls.extend(pool.submit(read_entry, entry) for entry in (
                api_entries[:1 if secondary or not expanded else 2] +
                page_entries[:(3 if secondary else 6 if expanded else 4 if specialized else 2)]
            ))
        candidates = {}

        def search(spec):
            tick = perf_counter()
            label, kind, domain = spec
            query = f'{label} {kind} {search_terms} {domain}'
            try:
                response = source.post('search', {'query': query, 'count': 10, 'need_content': True})
            except RuntimeError as error:
                code = re.search(r'HTTP (\d{3})', str(error))
                status = {'402': 'quota_insufficient', '429': 'limited', '401': 'http_401', '403': 'http_403'}.get(
                    code[1] if code else '', 'failed_request')
                event('public_search', status, start=tick)
                notices.append(f'{topic} 的公开搜索请求未完成（{status}）。')
                return []
            rows = response.get('results') if isinstance(response, dict) else None
            event('public_search', 'read' if rows else 'empty', start=tick, outputs=len(rows) if isinstance(rows,list) else 0,
                  provider='brave' if getattr(source, 'search_only', None) is True else 'configured_search')
            return rows if isinstance(rows, list) else []

        indexed_count = 0
        if source:
            groups = search_groups[:(1 if secondary else 2)] if session else search_groups
            for group in pool.map(search, groups):
                indexed_count += len(group)
                for row in group[:10]:
                    if not isinstance(row, dict):
                        continue
                    url = official_detail(str(row.get('url') or ''))
                    title = str(row.get('title') or '').strip()
                    body = str(row.get('content') or '')
                    owner = recruitment_source(url) if url and registry else None
                    if not url or (registry and (not owner
                                   or company_id and owner[0].company_id != company_id
                                   or session and owner[0].company_id not in selected_ids)):
                        if session:
                            event('candidate_intake', 'unrecognized_or_outside_scope', host=None)
                        continue
                    if not acceptable(title, url):
                        if session:
                            event('candidate_intake', 'employment_type_filtered', url=url, host=urlsplit(url).hostname)
                        continue
                    identity = opening_identity(url)
                    if NOISE.search(body) and title:
                        candidate = Job(title, body[:6000], url, 'official-search' if registry else 'expired')
                    else:
                        candidate = job_from_page(url, title, body, 'official-search')
                        if not candidate and registry and title_pattern.search(title):
                            candidate = Job(title, '', url, 'official-search')
                    if candidate:
                        previous = candidates.get(identity)
                        # Snippet presence never upgrades verification. Prefer its more useful title.
                        if previous is None or (not title_pattern.search(previous.title) and title_pattern.search(candidate.title)):
                            candidates[identity] = candidate
                    elif session:
                        event('candidate_intake', 'unrelated_or_missing_title', url=url, host=urlsplit(url).hostname)
            if not candidates:
                notices.append(f'{topic} 暂未从公开检索中获得可回查的岗位正文。')
        else:
            event('public_search', 'not_configured', inputs=0)
        for future in calls:
            direct.extend(future.result())
        if registry:
            direct = [job for job in direct if job.url and recruitment_source(job.url)]
        direct_by_url = {}
        for job in direct:
            if not job.url:
                continue
            identity = opening_identity(job.url)
            current = direct_by_url.get(identity)
            if current is None or _source_priority(job) > _source_priority(current):
                direct_by_url[identity] = job
        search_only = [job for identity, job in candidates.items() if identity not in direct_by_url]
        verified_direct = [item for item in direct_by_url.values() if item.retrieval != 'official-search']
        unreadable_direct = [item for item in direct_by_url.values() if item.retrieval == 'official-search']
        # Keep bounded source candidates visible while capping expensive detail reads.
        available = verified_direct + search_only + unreadable_direct
        retry_direct = [item for item in unreadable_direct if opening_identity(item.url) in candidates]
        to_read = (search_only + retry_direct)[: (3 if secondary else 5 if registry else 2)]
        selected = {job.url for job in to_read}
        selected.update(job.url for job in [item for item in available if item.retrieval == 'baidu-page-json'][:2])

        def verify_candidate(job):
            if job.url in selected:
                if registry:
                    tick = perf_counter()
                    host = urlsplit(job.url).hostname
                    owner = recruitment_source(job.url)
                    company = {'company_id': owner[0].company_id, 'company': owner[0].name_zh} if owner else {}
                    def read():
                        event('detail_request', 'attempted', start=tick, host=host, **company)
                        return verify_job(job, source, read_official=True, on_read_failure=notices.append,
                                          **({'static_only': True} if session else {}))
                    checked, _ = session.read(('verify', job.url), read) if session else (read(), False)
                    status = ('expired' if checked.retrieval == 'expired' else 'unreadable'
                              if checked.retrieval == 'official-search' else 'read')
                    event('jd_read', status, start=tick, outputs=int(status == 'read'), host=host, **company)
                    return checked
                return verify_job(job, source)
            if job.retrieval in ('baidu-page-json', 'official-search'):
                if session and (job.retrieval == 'baidu-page-json' or job in search_only):
                    notices.append(f'{job.title[:120]}｜达到本轮详情读取上限，已保留官方链接供核对。')
                    event('candidate_intake', 'detail_budget', url=job.url, host=urlsplit(job.url).hostname)
                return Job(job.title, job.text, job.url, 'official-search')
            return job

        results = list(pool.map(verify_candidate, available))
        event('candidate_merge', 'selected', start=started, inputs=len(direct) + len(candidates), outputs=len(results), indexed_rows=indexed_count,
              unique=len(direct_by_url) + len(search_only), duplicates=len(direct) + len(candidates) - len(direct_by_url) - len(search_only),
              jd_read=sum(bool(job.text) and _source_priority(job) == 2 for job in results))
        return results, notices
