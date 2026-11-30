import io
import json
import unittest
from email.message import Message
from urllib.error import HTTPError, URLError
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from app.career.discovery import discover_direction
from app.career.matching import CareerPreferences, recommend_from_profile
from app.career.public_search import BraveJobSearch
from app.career.recall import SearchSession
from company_registry import recruitment_source
from job_discovery import official_detail, opening_identity
from jd_sources import Job
from public_recruiting import official_listing_links, read_official_job
from report_features import CandidateProfile
from tests.test_bc_matching import fact


CIRCLE = 'https://circleci.com/careers/'
LINK = CIRCLE + 'jobs/8420901002/?gh_jid=8420901002'
FRESHWORKS = 'https://jobs.smartrecruiters.com/Freshworks/'


class FinalRecruitingTests(unittest.TestCase):
    def test_circleci_list_follow_and_same_opening(self):
        entry = recruitment_source(CIRCLE)[1]
        listing = f'<a href="{LINK}">SYNTHETIC Software Engineer</a>'
        home = '<a href="/careers/jobs/">See open roles</a>'
        with patch('public_recruiting._LISTINGS', {}), patch('public_recruiting.read_public',
                    side_effect=[(home, 200), (listing, 200)]) as get:
            self.assertEqual(official_listing_links(entry, follow_board=True), [(LINK, 'SYNTHETIC Software Engineer')])
        self.assertEqual(get.call_args.args[0], CIRCLE + 'jobs/')
        self.assertEqual(official_detail(LINK.split('?')[0]), LINK)
        self.assertIsNone(official_detail(LINK.replace('=8420901002', '=9999900000')))
        self.assertIsNone(official_detail(CIRCLE + 'jobs/'))

    def test_scoped_visible_get_form_receives_only_curated_term(self):
        site = 'https://careers.unilever.com/en'
        entry = recruitment_source(site)[1]
        home = '<form action="/en/search-jobs" method="get"><input name="q" type="search"><input name="return" type="hidden"></form>'
        with patch('public_recruiting._LISTINGS', {}), patch('public_recruiting.read_public',
                    side_effect=[(home, 200), ('<html></html>', 200)]) as read:
            official_listing_links(entry, follow_board=True, metrics=lambda *_: None, search_phrase='marketing intern')
        query = parse_qs(urlsplit(read.call_args.args[0]).query)
        self.assertEqual(query, {'q': ['marketing intern']})

    def test_json_payload_selects_only_exact_posting(self):
        one = {'@type':'JobPosting','title':'SYNTHETIC Software Engineer','url':LINK,'description':'<p>测试岗位。'*50}
        other = {**one, 'url':LINK.replace('8420901002', '8420901003'), 'title':'SYNTHETIC Other job'}
        payload = {'props':{'pageProps':{'jobs': [one, other]}}}
        with patch('public_recruiting.read_public', return_value=(
                '<script type="application/json">' + json.dumps(payload) + '</script>', 200)):
            result = read_official_job(LINK, allow_render=False)
        self.assertEqual(result.job.title, one['title'])
        self.assertEqual(result.job.url, LINK)

    def test_circleci_public_text_with_actual_responsibility_heading(self):
        body = ("<h1>Software Engineer</h1><p>Canada (Remote), United States (Remote)</p>"
                "<h2>What You'll Do</h2><p>"+"Work with the team to maintain software integrations. "*6+"</p>"
                "<h2>What You'll Bring</h2><p>Experience implementing Python APIs.</p>")
        with patch('public_recruiting.read_public', return_value=(body,200)), patch(
                'public_recruiting.read_rendered_posting') as render:
            result = read_official_job(LINK, allow_render=False)
        self.assertIn("What You'll Bring", result.job.text)
        self.assertEqual(result.job.retrieval,'official-page-html')
        render.assert_not_called()

    def test_greenhouse_redirect_accepts_only_the_same_registered_opening(self):
        original = 'https://boards.greenhouse.io/cloudflare/jobs/7629805?gh_jid=7629805'
        redirected = original.replace('//boards.', '//job-boards.')
        posting = {'@type': 'JobPosting', 'title': 'SYNTHETIC Infrastructure Engineer',
                   'url': redirected, 'description': '<p>Develop production services. ' * 25}
        html = '<script type="application/ld+json">' + json.dumps(posting) + '</script>'
        with patch('public_recruiting.read_public', return_value=(html, 200)) as read:
            result = read_official_job(original, allow_render=False)
        follow = read.call_args.kwargs['follow']
        self.assertTrue(follow(redirected))
        self.assertFalse(follow(redirected.replace('7629805', '7629806')))
        self.assertFalse(follow(redirected.replace('/cloudflare/', '/other/')))
        self.assertEqual(result.job.url, original)
        headers = Message()
        headers['Location'] = redirected
        response = Mock(status=200, headers=Message())
        response.read.return_value = html.encode()
        opened = Mock()
        opened.__enter__ = Mock(return_value=response)
        opened.__exit__ = Mock(return_value=None)
        with patch('public_recruiting.build_opener') as opener:
            opener.return_value.open.side_effect = [
                URLError(TimeoutError()), HTTPError(original, 301, 'Moved', headers, io.BytesIO()), opened,
            ]
            self.assertEqual(read_official_job(original, allow_render=False).job.url, original)
            self.assertEqual([call.args[0].full_url for call in opener.return_value.open.call_args_list],
                             [original, original, redirected])

    def test_brave_sends_query_and_returns_no_snippet(self):
        response = Mock()
        response.read.return_value = json.dumps({'web':{'results':[{
            'url':LINK,'title':'SYNTHETIC Software Engineer','description':'Do not use this as evidence.',
        }]}}).encode()
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=response)
        opener.open.return_value.__exit__ = Mock(return_value=None)
        with patch('app.career.public_search.build_opener', return_value=opener):
            source = BraveJobSearch('SYNTHETIC-test-token')
            result = source.post('search', {'query':'Software engineer site:circleci.com', 'count':30,
                                            'need_content':True,'resume':'NEVER SENT'})
        request = opener.open.call_args.args[0]
        self.assertEqual(parse_qs(urlsplit(request.full_url).query)['count'], ['10'])
        self.assertNotIn('NEVER', request.full_url)
        self.assertEqual(result, {'results': [{'url':LINK,'title':'SYNTHETIC Software Engineer'}]})

    def test_nonretry_429_and_other_source_cannot_erase_same_opening(self):
        response = HTTPError(BraveJobSearch.endpoint,429,'Limited',Message(),io.BytesIO())
        with patch('app.career.public_search.build_opener') as opener:
            opener.return_value.open.side_effect = response
            with self.assertRaisesRegex(RuntimeError, '429'):
                BraveJobSearch('SYNTHETIC-test-token').post('search',{'query':'developer'})
        opener.return_value.open.assert_called_once()
        self.assertEqual(opening_identity(FRESHWORKS+'744000123123123-title-a'),
                         opening_identity(FRESHWORKS+'744000123123123-title-b'))

    def test_distinct_ids_survive_identical_jd(self):
        urls = [FRESHWORKS+'744000123123123-software',FRESHWORKS+'744000123123124-software']
        jd = '岗位职责：负责开发 LangGraph Agent 工作流，使用 Python 和 FastAPI 实现接口。\n' * 5
        jobs = [Job('SYNTHETIC Software Engineer',jd,url,'smartrecruiters-json') for url in urls]
        result = recommend_from_profile([fact(1,'使用 Python 开发服务与 API。')],
                 preferences=CareerPreferences(directions=['software'],scoring_version='v3.0'),
                 discover=lambda *_:(jobs,[]))
        self.assertEqual({item['url'] for item in result['results']},set(urls))

    def test_index_exceeds_read_budget_but_keeps_pending_links(self):
        source = Mock()
        source.post.return_value = {'results':[{'url': FRESHWORKS+f'744000123123{100+i}-marketing',
                                                'title':f'SYNTHETIC Marketing Intern {i}'} for i in range(10)]}
        entry = recruitment_source(FRESHWORKS)
        trace = []
        with patch('app.career.discovery.shortlist', return_value=[entry]), \
             patch('app.career.discovery.smartrecruiters_jobs', return_value=[]), \
             patch('app.career.discovery.tencent_internships', return_value=[]), \
             patch('app.career.discovery.baidu_internships', return_value=[]), \
             patch('app.career.discovery.verify_job', side_effect=lambda job,*_,**__: job) as check:
            jobs, notices = discover_direction(source,'brand',(),None,registry=True,expanded=True,
                                                 trace=trace,session=SearchSession())
        self.assertEqual(len(jobs),10)
        self.assertEqual(check.call_count,5)
        self.assertEqual(sum(row['status']=='detail_budget' for row in trace),5)
        self.assertTrue(any('详情读取上限' in line for line in notices))

    def test_engineering_experience_range_preserves_explicit_conflict_and_unknown(self):
        url = FRESHWORKS + '744000123123123-software'
        quote = '6-8 years of Software Engineering and Coding Experience in Java / Python.'
        jd = 'Qualifications\n' + quote + '\nDesign and develop Python APIs for production systems.\n'
        job = Job('SYNTHETIC Lead Software Engineer', jd, url, 'smartrecruiters-json')
        facts = [fact(1, '使用 Python 开发服务与 API。')]
        prefs = CareerPreferences(directions=['software'], scoring_version='v3.0')

        unknown = recommend_from_profile(facts, profile=CandidateProfile(career_stage='student'),
                                         preferences=prefs, discover=lambda *_: ([job], []))
        decision = unknown['search_summary']['candidates'][0]
        self.assertFalse(unknown['results'])
        self.assertFalse(unknown['excluded'])
        self.assertEqual(decision['state'], 'experience_unconfirmed')
        self.assertEqual(decision['condition_evidence'], quote)
        conflict = recommend_from_profile(facts, profile=CandidateProfile(experience_years=2),
                                          preferences=prefs, discover=lambda *_: ([job], []))
        self.assertFalse(conflict['results'])
        self.assertEqual(conflict['excluded'][0]['eligibility']['status'], '不符合已披露条件')
