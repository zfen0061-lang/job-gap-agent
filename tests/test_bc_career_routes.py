import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.resume_profile.importers import CandidateBundle, CandidateFact
from jd_sources import Job
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
BASE = '/api/career/opportunities'
RESUME = (
    '专业技能\n熟悉 LangGraph、Python、Flask 和 SQL。\n'
    '项目经历\n实习助手 | 个人项目\n使用 LangGraph 构建 Agent 工作流。\n使用 Flask 开发并维护后端 API。\n'
)
REAL_DOMAIN = 'https://talent.baidu.com/jobs/detail/INTERN/'
AGENT_URL = REAL_DOMAIN + 'aaaaaaaa-1111-2222-3333-aaaaaaaaaaaa'
BACKEND_URL = REAL_DOMAIN + 'bbbbbbbb-1111-2222-3333-bbbbbbbbbbbb'
JD = (
    '工作地点：深圳\n岗位职责：使用 LangGraph 设计求职智能体工作流，设计模型服务接口，'
    '协作交付岗位检索项目。\n任职要求：本科及以上学历，熟悉 LangGraph 和 Python，有实际项目经验者优先。'
)


class CareerRouteTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.directions = []
        self.app = create_app({
            'TESTING': True, 'MASTER_RESUME_DB': self.root / 'profile.sqlite3',
            'CAREER_SOURCE_FACTORY': lambda: None, 'CAREER_DISCOVER': self.discover,
        })
        self.client = self.app.test_client()

    def discover(self, role, terms, employment):
        self.directions.append((role, terms, employment))
        items = {
            'agent': Job('AI Agent 开发实习生', JD, AGENT_URL, 'baidu-page-json'),
            'backend': Job('Flask 后端实习生',
                           '工作地点：深圳\n岗位职责：开发 Flask API 并维护 Python 后端服务，支持业务交付。\n'
                           '任职要求：本科及以上学历，熟悉 Flask 与数据库接口，熟悉工程化测试。'
                           '能编写清晰的接口文档，并参与服务联调和迭代验收。', BACKEND_URL, 'baidu-page-json'),
        }
        return ([items[role]] if role in items else []), []

    def get(self, path):
        return self.client.get(path, headers=HEADERS)

    def post(self, path, data):
        return self.client.post(path, headers=HEADERS, json=data)

    def begin(self, name='profile.txt', content=RESUME):
        opened = self.post('/api/profile/import-drafts', {})
        self.assertEqual(opened.status_code, 201)
        path = '/api/profile/import-drafts/' + str(opened.get_json()['draft_id'])
        staged = self.client.post(path + '/sources', headers=HEADERS,
                                  data={'file': (io.BytesIO(content.encode()), name)})
        self.assertEqual(staged.status_code, 201, staged.get_json())
        return path, staged.get_json()['sources'][0]['facts']

    def save_profile(self):
        path, facts = self.begin()
        selections = [{'candidate_id': row['candidate_id'], **(
            {'project_name': row['experience']} if row['experience'] else {}
        )} for row in facts]
        applied = self.post(path + '/apply', {'selections': selections})
        self.assertEqual(applied.status_code, 200, applied.get_json())
        return applied.get_json()

    def test_new_page_is_available_and_private(self):
        with self.client.get('/career') as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn('根据我的档案找工作', response.get_data(as_text=True))
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(self.client.get('/api/career/overview').status_code, 403)
        other = self.client.get('/api/career/overview', headers={**HEADERS, 'Origin': 'https://remote.test'})
        self.assertEqual(other.status_code, 403)
        self.assertEqual(self.client.get('/api/demo').status_code, 200)

    def test_stage_then_confirm_and_search_multiple_directions(self):
        path, rows = self.begin()
        self.assertEqual(self.get('/api/career/overview').get_json()['stats']['facts'], 0)
        self.assertEqual(self.post(BASE + '/search', {}).status_code, 400)
        options = {'profile': {'degree': 'bachelor', 'cities': ['深圳']}, 'preferences': {'employment_type': 'internship'}}
        checked = self.post(path + '/apply', {'selections': [
            {'candidate_id': row['candidate_id'], 'confirm': row['category'] != 'skill',
             **({'project_name': row['experience']} if row['experience'] else {})} for row in rows
        ]})
        self.assertEqual(checked.status_code, 200, checked.get_json())
        response = self.post(BASE + '/search', options)
        self.assertEqual(response.status_code, 200, response.get_json())
        result = response.get_json()
        self.assertEqual({row['url'] for row in result['results']}, {AGENT_URL, BACKEND_URL})
        self.assertTrue({'agent', 'backend'} <= {row[0] for row in self.directions})
        self.assertTrue(all(row['verification'] == 'verified' and row['jd'] for row in result['results']))
        confirmed = {row['fact_id'] for row in self.get('/api/career/overview').get_json()['facts']
                     if row['status'] == 'user_confirmed'}
        self.assertTrue(all(fact['fact_id'] in confirmed for job in result['results']
                            for match in job['matched'] for fact in match['facts']))
        self.assertEqual(self.get('/api/career/overview').get_json()['job_options']['profile']['cities'], ['深圳'])

    def test_pasted_jd_and_favorite_use_a_stable_local_version(self):
        self.save_profile()
        file_result = self.client.post(BASE + '/document', headers=HEADERS,
                                       data={'file': (io.BytesIO(JD.encode()), 'job.md')})
        self.assertEqual(file_result.status_code, 200)
        input_data = {'title': '指定岗位', 'url': AGENT_URL, 'jd': file_result.get_json()['jd']}
        first, = self.post(BASE + '/analyze', input_data).get_json()['results']
        repeated, = self.post(BASE + '/analyze', input_data).get_json()['results']
        self.assertEqual(first['verification'], 'pending')
        self.assertEqual(first['source_type'], 'user_provided')
        self.assertEqual(first['jd_version_id'], repeated['jd_version_id'])
        self.assertEqual(first['job_id'], repeated['job_id'])
        toggle = BASE + '/' + first['job_id'] + '/favorite'
        selected = self.post(toggle, {'jd_version_id': first['jd_version_id'], 'favorite': True})
        self.assertEqual(selected.get_json(), {'favorite': True})
        favorite, = self.get(BASE + '/favorites').get_json()['results']
        self.assertTrue(favorite['cached'])
        self.assertEqual(favorite['jd'], first['jd'])
        self.assertNotIn('matched', favorite)
        self.assertNotIn('实习助手', str(favorite))
        self.assertEqual(self.post(toggle, {'jd_version_id': first['jd_version_id'], 'favorite': False}).status_code, 200)
        self.assertEqual(self.get(BASE + '/favorites').get_json()['results'], [])

    def test_recruitment_unavailable_and_expired_are_distinct(self):
        for error, bucket in [(RuntimeError('暂时无法读取页面。'), 'pending'), (ValueError('招聘页面已失效。'), 'expired')]:
            with self.subTest(bucket=bucket):
                with patch('app.career_routes.load_career_job', side_effect=error):
                    result = self.post(BASE + '/analyze', {'url': AGENT_URL}).get_json()
                self.assertEqual(result['results'], [])
                row, = result[bucket]
                self.assertEqual(row['url'], AGENT_URL)
                self.assertEqual(row['jd'], '')
                self.assertNotIn('job_id', row)

    def test_rejects_oversized_or_sensitive_preference_before_storage_or_search(self):
        self.save_profile()
        for value in ('技' * 101, '   ', 'DEEPSEEK_API_KEY=' + 'sk-' + 'x' * 32):
            with self.subTest(length=len(value)):
                response = self.post(BASE + '/search', {'preferences': {'skills': [value]}})
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(value, response.get_data(as_text=True))
        self.assertEqual(self.directions, [])
        self.assertFalse((self.root / 'career-opportunities.sqlite3').exists())

    def test_overview_suggests_one_question_and_respects_skip(self):
        self.save_profile()
        first = self.get('/api/career/overview').get_json()['suggested_question']
        self.assertEqual(first['question']['key'], 'contribution')
        endpoint = f"/api/profile/projects/{first['project']['project_id']}/question-response"
        self.assertEqual(self.post(endpoint, {'key': first['question']['key']}).status_code, 204)
        updated = self.get('/api/career/overview').get_json()['suggested_question']
        self.assertEqual(updated['question']['key'], 'challenge')

    def test_github_draft_cannot_be_confirmed_as_personal(self):
        with patch('app.career_routes.fetch_github') as importer:
            importer.return_value = CandidateBundle(
                'owner/repo', 'github', 'repository-1',
                (CandidateFact('project', 'repo', '项目使用 LangGraph。', '项目使用 LangGraph。', 1,
                               'https://github.com/owner/repo/blob/' + 'a' * 40 + '/README.md#L1', 'repository_backed'),),
            )
            opened = self.post('/api/profile/import-drafts', {}).get_json()
            path = '/api/profile/import-drafts/' + str(opened['draft_id'])
            staged = self.post(path + '/sources', {'kind': 'github', 'text': 'https://github.com/owner/repo'})
        self.assertEqual(staged.status_code, 201, staged.get_json())
        candidate = staged.get_json()['sources'][0]['facts'][0]
        result = self.post(path + '/apply', {'selections': [
            {'candidate_id': candidate['candidate_id'], 'confirm': True, 'project_name': '仓库示例'}
        ]})
        self.assertEqual(result.status_code, 200, result.get_json())
        row, = self.get('/api/career/overview').get_json()['facts']
        self.assertEqual(row['status'], 'repository_backed')
        self.assertEqual(self.post(BASE + '/search', {}).status_code, 400)
