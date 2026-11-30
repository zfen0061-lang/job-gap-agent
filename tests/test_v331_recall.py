import io
import json
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from urllib.error import HTTPError
from unittest.mock import Mock, patch

from app.career.discovery import career_title_pattern, discover_direction
from app.career.matching import CareerPreferences, recommend_from_profile
from app.career.recall import SearchSession
from company_registry import recruitment_source
from jd_sources import Job
from public_recruiting import official_listing_links, read_public, smartrecruiters_jobs
from report_features import CandidateProfile
from tests.test_bc_matching import fact


URL = 'https://jobs.smartrecruiters.com/Freshworks/744000123123123-synthetic'
OTHER_URL = 'https://jobs.smartrecruiters.com/Freshworks/744000123123124-synthetic'
PROFILE = CandidateProfile(degree='associate')
OPTIONS = CareerPreferences(directions=['brand'], scoring_version='v3.0')


class RecallTests(unittest.TestCase):
    def test_curated_bilingual_terms_cover_initial_roles(self):
        examples = {'tech_support':'Service Desk Analyst','brand':'社媒运营实习','risk':'Credit Analyst',
                    'agent':'AI Automation Engineer','content':'Community Intern','visual':'Multimedia Producer',
                    'research_support':'Archives Assistant','data':'BI Analyst'}
        for role, name in examples.items():
            with self.subTest(role=role):
                self.assertRegex(name, career_title_pattern(role))

    def test_confirmed_major_allows_one_related_query_with_separate_budget(self):
        facts = [fact(1, '计算机网络技术 高职 2027届', 'education'),
                 fact(2, '使用 SQL 查询数据，部署 Linux。')]
        with patch('app.career.matching.discover_direction', return_value=([], [])) as search:
            result = recommend_from_profile(facts, profile=PROFILE,
                         preferences=CareerPreferences(directions=['tech_support'], scoring_version='v3.0'))
        self.assertEqual([call.args[1] for call in search.call_args_list], ['tech_support','test'])
        self.assertFalse(search.call_args_list[0].kwargs['secondary'])
        self.assertTrue(search.call_args_list[1].kwargs['secondary'])
        self.assertEqual(result['search_summary']['related']['evidence'][0]['fact_id'],1)
        self.assertTrue(result['search_summary']['manual_jd'])

    def test_unconfirmed_or_declined_alternatives_never_trigger_requests(self):
        facts = [fact(1, '计算机网络技术 高职 2027届', 'education', status='source_backed')]
        for confirmed in (facts, [fact(1, '计算机网络技术 高职 2027届', 'education')]):
            with patch('app.career.matching.discover_direction', return_value=([], [])) as search:
                recommend_from_profile(confirmed, preferences=CareerPreferences(
                    directions=['tech_support'], scoring_version='v3.0', excluded_directions=['test','software','backend']))
            self.assertEqual(search.call_count,1)

    def test_variants_in_two_threads_share_only_exact_feed_url(self):
        session = SearchSession()
        fetch = Mock(return_value='market data')
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda key:session.read(key,fetch), ['board-a?q=risk','board-a?q=risk','board-b?q=risk']))
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(sum(repeated for _, repeated in results),1)

    def test_public_same_scope_get_form_and_json_list(self):
        entry = recruitment_source('https://careers.unilever.com/en')[1]
        detail = 'https://careers.unilever.com/en/job/example/marketing-intern-2027/34155/102526840208'
        content = {'@type':'ItemList','itemListElement':[{'@type':'ListItem','item':{
            '@type':'JobPosting','title':'SYNTHETIC Marketing Intern','url':detail}}]}
        home = ('<form method="post" action="/en/search-jobs"></form>'
                '<form action="https://careers.loreal.com/en/search-jobs"></form>'
                '<form method="get" action="/en/search-jobs"></form>')
        listing = f'<script type="application/ld+json">{json.dumps(content)}</script><a href="{detail}">SYNTHETIC Marketing Intern</a>'
        trace = []
        with patch('public_recruiting._LISTINGS', {}), patch('public_recruiting.read_public',
                                                side_effect=[(home,200),(listing,200)]) as fetch:
            results = official_listing_links(entry, follow_board=True, metrics=lambda *row:trace.append(row))
        self.assertEqual(results, [(detail,'SYNTHETIC Marketing Intern')])
        self.assertEqual(fetch.call_count,2)
        self.assertTrue(fetch.call_args_list[1].args[0].endswith('/en/search-jobs'))
        self.assertEqual(trace[-1][2]['duplicates'],1)

    def test_blocked_response_remains_http_denied_even_without_a_page(self):
        trace = []
        entry = recruitment_source('https://careers.unilever.com/en')[1]
        error = HTTPError(entry.url,403,'Forbidden',Message(),io.BytesIO())
        with patch('public_recruiting._LISTINGS',{}), patch('public_recruiting.build_opener') as opener:
            opener.return_value.open.side_effect = error
            results = official_listing_links(entry, follow_board=True, metrics=lambda *row:trace.append(row))
        self.assertEqual(results,[])
        self.assertEqual([row[1] for row in trace],['http_403','page_unavailable'])
        opener.return_value.open.assert_called_once()

    def test_smartrecruiters_listing_duplicate_id_is_not_refetched(self):
        entry = recruitment_source(URL)[1]
        identifier = '744000123123123'
        job = Job('SYNTHETIC Marketing Intern','canonical text',URL,'smartrecruiters-json')
        item = {'id':identifier,'name':job.title}
        metrics = []
        with patch('public_recruiting._public_json', return_value=({'content':[item,item]},200)), \
             patch('public_recruiting.smartrecruiters_job', return_value=job) as detail:
            self.assertEqual(smartrecruiters_jobs(entry,re.compile('Marketing'),None,metrics=lambda *row:metrics.append(row)),[job])
        detail.assert_called_once()
        self.assertEqual(metrics[-1][2]['duplicates'],1)

    def test_early_profiles_get_junior_titles_before_senior_result_limits(self):
        entry = recruitment_source(URL)[1]
        listings = [{'id':str(10000000+i),'name':f'SYNTHETIC Marketing Director {i}'} for i in range(6)]
        listings.append({'id':'744000123123123','name':'SYNTHETIC Marketing Intern'})
        with patch('public_recruiting._public_json',return_value=({'content':listings},200)), \
             patch('public_recruiting.smartrecruiters_job', return_value=None) as details:
            smartrecruiters_jobs(entry,re.compile('Marketing'),None,early=True)
        self.assertEqual(details.call_args_list[0].args[1],'744000123123123')
        self.assertEqual(details.call_count,4)

    def test_confirmed_jd_and_closure_win_over_last_unreadable_duplicate(self):
        entry = recruitment_source(URL)
        verified = Job('SYNTHETIC Marketing Intern','岗位要求：品牌策划。'*20,URL,'smartrecruiters-json')
        unreadable = Job(verified.title,'',URL,'official-search')
        expired = Job(verified.title,verified.text,URL,'expired')
        for items, winning in (([verified,unreadable],verified),([verified,expired,unreadable],expired)):
            with self.subTest(expected=winning.retrieval), patch(
                'app.career.discovery.shortlist', return_value=[entry]), patch(
                'app.career.discovery.smartrecruiters_jobs', return_value=items), patch(
                'app.career.discovery.tencent_internships', return_value=[]), patch(
                'app.career.discovery.baidu_internships', return_value=[]):
                trace=[]
                jobs,_=discover_direction(None,'brand',(),None,registry=True,expanded=True,trace=trace,session=SearchSession())
            self.assertEqual(jobs,[winning])
            self.assertEqual(trace[-1]['duplicates'],len(items)-1)

    def test_unknown_requirements_do_not_masquerade_as_hard_conflict(self):
        facts=[fact(1,'完成品牌策划并写出报告。')]
        text=('岗位职责：每周完成品牌策划与复盘、收集活动数据并输出报告。\n' * 5
              + '任职要求：本科及以上。')
        verified=Job('SYNTHETIC Marketing Intern',text,URL,'smartrecruiters-json')
        pending=Job('SYNTHETIC Marketing Specialist',text,OTHER_URL,'official-search')
        result=recommend_from_profile(facts,profile=PROFILE,preferences=OPTIONS,discover=lambda *_:([verified,pending],[]))
        summary=result['search_summary']
        self.assertEqual(len(result['excluded']),1)
        self.assertEqual(len(result['pending']),1)
        by_status={row['state']:row for row in summary['candidates']}
        self.assertEqual(by_status['hard_conflict']['conflicts'][0]['label'],'学历')
        self.assertEqual(by_status['source_unconfirmed']['title'],pending.title)
        self.assertIn('毕业届次',by_status['hard_conflict']['not_disclosed'])
