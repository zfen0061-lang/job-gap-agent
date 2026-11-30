import io
import tempfile
import unittest
from pathlib import Path

from app.career.matching import CareerPreferences, analyze_job
from jd_sources import Job
from tests.test_bc_matching import fact
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
SCORING = CareerPreferences(scoring_version='v3.0')


class V3GrowthTests(unittest.TestCase):
    def test_transfer_and_growth_are_specific_to_the_job_with_separate_evidence(self):
        examples = [
            ('AI 产品运营', '内容策划', 'A/B 测试', '完成内容策划。', '用户反馈'),
            ('制造项目管理', '工艺设计', '进度管理', '完成工艺设计。', '工程项目'),
            ('国际贸易专员', '术语管理', '贸易单证', '完成术语管理。', '目标市场'),
            ('数据分析师', '风险建模', 'SQL', '完成风险建模。', '指标异常'),
        ]
        for title, skill, gap, phrase, project_keyword in examples:
            with self.subTest(job=title):
                jd = f'岗位要求：{skill}。\n岗位要求：{gap} 项目实践经验。'
                records = [fact(1, phrase), fact(2, f'熟悉{gap}', 'skill'), fact(3, f'完成{gap}。', status='inferred')]
                result = analyze_job(Job(title, jd), records, preferences=SCORING)
                plan = result['growth_plan']
                source = next(row for row in plan['transferable'] if row['skill'] == skill)
                self.assertEqual([item['fact_id'] for item in source['facts']], [1])
                self.assertIn(source['jd_evidence'], jd)
                missing = next(row for row in plan['needs_evidence'] if row['skill'] == gap)
                self.assertEqual([(item['fact_id'], item['status']) for item in missing['facts']], [(2, 'declared')])
                self.assertIn(project_keyword, plan['project']['title'])
                self.assertEqual(len(plan['project']['steps']), 3)

    def test_student_status_requires_confirmed_current_enrollment_without_inference(self):
        job = Job('酒店实习', 'To be considered for an internship, you must be a current college or university student.')
        archived = [fact(1, '旅游管理 本科 2027届', 'education'),
                    fact(2, '旅游管理 本科在读', 'education', 'source_backed')]
        card = analyze_job(job, archived, preferences=SCORING)
        self.assertEqual(card['requirements']['student_requirement']['status'], '待确认')
        self.assertIsNone(card['career_match']['dimensions']['eligibility']['score'])
        verified = analyze_job(job, [*archived, fact(3, '旅游管理 本科在读', 'education')], preferences=SCORING)
        self.assertEqual(verified['requirements']['student_requirement']['status'], '符合')
        self.assertEqual(verified['requirements']['student_requirement']['facts'][0]['fact_id'], 3)

    def test_portrait_and_growth_work_through_existing_profile_flow(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(temporary) / 'profile.sqlite3'})
            client = app.test_client()
            source = 'SYNTHETIC\n教育经历\n英语专业 本科 2027届\n项目经历\n完成术语管理并输出术语表。\n'
            uploaded = client.post('/api/profile/import', headers=HEADERS,
                                   data={'resume': (io.BytesIO(source.encode()), 'SYNTHETIC.txt')})
            self.assertEqual(uploaded.status_code, 201)
            overview = client.get('/api/career/overview?coverage=v3', headers=HEADERS).get_json()
            self.assertEqual(len(overview['career_groups']), 12)
            self.assertEqual(overview['portrait']['confirmed_count'], 0)
            for entry in overview['facts']:
                if entry['category'] in ('education', 'project'):
                    response = client.patch(f"/api/profile/facts/{entry['fact_id']}", headers=HEADERS,
                                            json={'revision': entry['revision']})
                    self.assertEqual(response.status_code, 200)
            archive = client.get('/api/profile', headers=HEADERS).get_json()
            options = {'profile': {'major': '英语'}, 'preferences': {'directions': ['trade'], 'scoring_version': 'v3.0'}}
            portrait = client.post('/api/career/portrait', headers=HEADERS, json=options).get_json()
            self.assertEqual(portrait['majors'][0]['source'], 'manual')
            self.assertEqual([row['id'] for row in portrait['directions']], ['trade'])
            response = client.post('/api/career/opportunities/analyze', headers=HEADERS, json={
                **options, 'title': 'SYNTHETIC 国际贸易专员', 'jd': '岗位要求：术语管理。\n岗位要求：贸易单证实践经验。'})
            self.assertEqual(response.status_code, 200)
            card, = response.get_json()['results']
            self.assertEqual(card['verification'], 'pending')
            self.assertIsNone(card['url'])
            self.assertEqual(card['growth_plan']['needs_evidence'][0]['skill'], '贸易单证')
            self.assertEqual(client.get('/api/profile', headers=HEADERS).get_json(), archive)
            legacy = client.get('/api/career/overview', headers=HEADERS).get_json()
            self.assertNotIn('portrait', legacy)
            self.assertEqual(len(legacy['directions']), 6)
