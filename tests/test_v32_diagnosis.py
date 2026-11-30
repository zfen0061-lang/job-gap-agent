import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from app.career.diagnosis import diagnose
from app.career.discovery import discover_direction
from app.career.matching import CareerPreferences, analyze_job
from app.career.strategy import application_advice
from career_catalog import load_catalog
from company_registry import directory_companies, recruitment_source
from jd_sources import Job
from public_recruiting import smartrecruiters_job, smartrecruiters_jobs
from report_features import CandidateProfile
from tests.test_bc_matching import fact
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
FIXTURE = Path(__file__).with_name('fixtures') / 'v32' / 'personas.json'
SCORE = 'v3.0'


class DiagnosisTests(unittest.TestCase):
    def test_eight_personas_confirmed_diagnosis_and_target_differences(self):
        personas = json.loads(FIXTURE.read_text(encoding='utf-8-sig'))
        self.assertEqual(len(personas), 8)
        for persona in personas:
            with self.subTest(persona=persona['id']):
                records = [fact(1, persona['education'], 'education'), fact(2, persona['practice']),
                           fact(3, '完成' + persona['gap'], status='source_backed')]
                options = CareerPreferences(directions=[persona['direction']], scoring_version=SCORE)
                profile = CandidateProfile(degree_origin=persona.get('origin'), institution_type=persona.get('school'))
                listing = Job(persona['title'], f"岗位要求：{persona['skill']}、{persona.get('jd_gap', persona['gap'])}。\n学历不限。")
                report = diagnose(records, profile, options, job=listing)
                self.assertEqual(report['portrait']['degree'], persona['degree'])
                self.assertTrue(report['portrait']['majors'])
                self.assertEqual(report['directions'][0]['id'], persona['direction'])
                self.assertTrue(report['company_pool'])
                self.assertEqual(len(report['dimensions']), 6)
                self.assertEqual(report['plan'][-1]['days'][-1], 90)
                requirements = {row['skill']: row for row in report['requirements']}
                self.assertEqual(requirements[persona['skill']]['state'], 'demonstrated')
                self.assertEqual(requirements[persona['skill']]['facts'][0]['fact_id'], 2)
                self.assertEqual(requirements[persona['gap']]['state'], 'absent')
                other = diagnose(records, profile, options, days=30,
                                 job=Job('SYNTHETIC 另一个岗位', f"岗位要求：{persona['gap']}。"))
                self.assertNotEqual(report['score'], other['score'])
                self.assertEqual(other['plan'][-1]['days'][-1], 30)

    def test_open_major_and_secondary_vocational_eligibility(self):
        options = CareerPreferences(scoring_version=SCORE)
        profile = CandidateProfile(major='海岸与滨海艺术研究', school_name='虚构技术学校', school_country='澳大利亚',
                                   institution_type='tier_two', academic_track='vocational', degree='vocational')
        report = diagnose([], profile, options)
        self.assertEqual(report['portrait']['majors'][0]['name'], profile.major)
        self.assertEqual(report['portrait']['education_profile']['school_country'], '澳大利亚')
        self.assertIsNone(report['score'])
        for jd, status in [('专科及以上。', '不符合'), ('中职及以上。', '符合')]:
            card = analyze_job(Job('SYNTHETIC 技术支持', jd), [], profile=profile, preferences=options)
            self.assertEqual(card['requirements']['degree_requirement']['status'], status)
        self.assertGreaterEqual(len(load_catalog(True)['groups']), 22)

    def test_expanded_jd_hard_conditions_distinguish_requirements_from_preferences(self):
        options = CareerPreferences(scoring_version=SCORE)
        profile = CandidateProfile(degree='bachelor', experience_years=0)
        listing = Job('SYNTHETIC Research Intern', "Currently in the PhD degree in NLP, "
                      "or hold a Master's degree with a PhD offer.")
        self.assertEqual(analyze_job(listing, [], profile=profile, preferences=options)
                         ['requirements']['degree_requirement']['status'], '不符合')
        for heading, expected in [('Required qualifications', '不符合'), ('Preferred qualifications', '待确认')]:
            with self.subTest(heading=heading):
                listing = Job('SYNTHETIC Research Intern', heading + "\nAdvanced degree (Master’s or MBA in Marketing).")
                self.assertEqual(analyze_job(listing, [], profile=profile, preferences=options)
                                 ['requirements']['degree_requirement']['status'], expected)
        listing = Job('SYNTHETIC Marketing Director',
                      '25–30 years of progressive marketing and communications leadership experience.')
        self.assertEqual(analyze_job(listing, [], profile=profile, preferences=options)
                         ['requirements']['experience_requirement']['status'], '不符合')
        self.assertEqual(analyze_job(listing, [], preferences=options)
                         ['requirements']['experience_requirement']['status'], '待确认')

    def test_course_can_suggest_direction_without_confirming_a_skill(self):
        records = [fact(1, '历史学 本科 2027届，课程：资料研究。', 'education')]
        options = CareerPreferences(scoring_version=SCORE)
        report = diagnose(records, CandidateProfile(), options, job=Job('SYNTHETIC 研究助理', '岗位要求：资料研究。'))
        self.assertIn('research_support', [row['id'] for row in report['directions']])
        self.assertEqual(report['requirements'][0]['state'], 'absent')

    def test_application_advice_compares_evidence_not_total_score(self):
        base = {'verification':'verified', 'eligibility':{'conditions':[]}, 'score':97}
        for strategy, expected in [('match', 'apply'), ('stretch', 'stretch'), ('expand', 'review')]:
            self.assertEqual(application_advice({**base, 'application_strategy':{'key':strategy}})['key'],expected)
        self.assertEqual(application_advice({**base, 'verification':'expired'})['key'],'skip')

    def test_diagnosis_only_saves_local_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            app = create_app({'TESTING': True, 'MASTER_RESUME_DB':Path(folder)/'profile.sqlite3'})
            with app.test_client() as client:
                upload = client.post('/api/profile/import',headers=HEADERS,data={'resume':(
                    io.BytesIO('SYNTHETIC\n教育经历\n历史学 本科 2027届\n项目经历\n完成资料研究并输出档案报告。'.encode()),'SYNTHETIC.txt')})
                self.assertEqual(upload.status_code,201)
                for row in client.get('/api/profile',headers=HEADERS).json['facts']:
                    if row['category'] in ('education','project'):
                        updated = client.patch(f"/api/profile/facts/{row['fact_id']}",headers=HEADERS,json={'revision':row['revision']})
                        self.assertEqual(updated.status_code,200)
                before = client.get('/api/profile',headers=HEADERS).json
                with patch('app.career_routes.job_source',side_effect=AssertionError('no external call')):
                    response = client.post('/api/career/diagnosis',headers=HEADERS,json={
                        'direction':'research_support','days':60,'title':'SYNTHETIC 研究助理',
                        'jd':'要求资料研究，补充档案整理。','save':True})
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json['plan'][-1]['days'][-1],60)
                history = client.get('/api/career/diagnosis',headers=HEADERS)
                self.assertEqual(len(history.json['history']),1)
                self.assertIn('no-store',history.headers['Cache-Control'])
                self.assertNotIn('档案报告',str(history.json))
                self.assertEqual(client.get('/api/profile',headers=HEADERS).json,before)
                self.assertEqual(client.get('/api/career/diagnosis').status_code,403)


class RecruitmentContractTests(unittest.TestCase):
    def test_registry_overlays_preserve_older_editions(self):
        old = directory_companies(latest=True)
        current = directory_companies(reviewed=True)
        self.assertEqual(len(old),463)
        self.assertGreaterEqual(sum(row['status']=='verified' for row in current),350)
        self.assertEqual(len({row['id'] for row in current}),len(current))
        self.assertLessEqual({row['id'] for row in old},{row['id'] for row in current})
        self.assertFalse(any(row['entrances'] for row in current if row['status']!='verified'))

    def test_public_api_requires_active_posting_for_same_employer(self):
        url = 'https://jobs.smartrecruiters.com/Freshworks/744000123123123-synthetic'
        _, entry = recruitment_source(url)
        row = {'id':'744000123123123','name':'SYNTHETIC Software Engineer','active':True,'visibility':'PUBLIC',
               'postingUrl':url,'jobAd':{'sections':{'jobDescription':{'text':'Build internal software. ' * 12}}}}
        with patch('public_recruiting._public_json',side_effect=[({'totalFound':1,'content':[row]},200),(row,200)]) as fetch:
            jobs = smartrecruiters_jobs(entry,re.compile('Engineer'),None,keyword='software engineer')
        self.assertIn('destination=PUBLIC&q=software+engineer',fetch.call_args_list[0].args[0])
        self.assertEqual([job.url for job in jobs],[url])
        for update in ({'visibility':'INTERNAL'}, {'postingUrl':url.replace('Freshworks','EgisGroup')}):
            with patch('public_recruiting._public_json',return_value=({**row,**update},200)):
                self.assertIsNone(smartrecruiters_job(entry,row['id']))

    def test_search_trace_distinguishes_rate_limit_from_empty_results(self):
        source = Mock()
        source.post.side_effect = RuntimeError('DeepSeek search HTTP 429。')
        trace=[]
        with patch('app.career.discovery.official_listing_links',return_value=[]), patch(
             'app.career.discovery.smartrecruiters_jobs',return_value=[]), patch(
             'app.career.discovery.greenhouse_jobs',return_value=[]), patch(
             'app.career.discovery.lever_jobs',return_value=[]), patch(
             'app.career.discovery.baidu_internships', return_value=[]) as baidu, patch(
             'app.career.discovery.tencent_internships', return_value=[]) as tencent:
            jobs, _ = discover_direction(source,'brand',(),None,registry=True,expanded=True,trace=trace)
        self.assertEqual(jobs,[])
        tencent.assert_called_once_with('品牌、公关与市场', keyword='市场营销', limit=2)
        self.assertEqual({call.kwargs['keyword'] for call in baidu.call_args_list}, {'市场营销'})
        self.assertTrue(any(point['status']=='limited' and point['stage']=='public_search' for point in trace))
