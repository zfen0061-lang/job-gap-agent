from io import BytesIO
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from app.career.diagnosis import diagnose
from app.career.matching import CareerPreferences, _search_summary, recommend_from_profile
from app.career.model_settings import ModelFailure, model_completion
from app.resume_profile.extractor import parse_resume
from app.resume_profile.models import FactUpdate
from app.resume_profile.repository import ProfileRepository
from company_registry import shortlist
from jd_sources import Job
from report_features import CandidateProfile
from tests.test_bc_matching import fact
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
PREFS = CareerPreferences(scoring_version='v3.0', directions=['software'])


class PartialDiagnosisTests(TestCase):
    def test_archive_scope_preserves_unknown_dimensions_and_education_separation(self):
        result = diagnose([
            fact(1, '计算机网络技术 高职 2027届，课程 Python。', 'education'),
            fact(2, '负责整理实验记录并交付测试报告。'),
            fact(3, '使用 Python 开发接口。', status='source_backed'),
        ], CandidateProfile(), PREFS)
        axes = {entry['key']: entry for entry in result['dimensions']}
        self.assertIsNone(result['score'])
        self.assertEqual(axes['education']['preparation'], 100)
        self.assertIsNotNone(axes['projects']['preparation'])
        self.assertIsNone(axes['work']['coverage'])
        self.assertIsNone(axes['work']['preparation'])
        self.assertIn('没有这类经历可以留空', axes['work']['missing_details'][0])
        targeted = diagnose([fact(1, '本科 计算机科学，课程 Python。', 'education')],
                            CandidateProfile(), PREFS, job=Job('SYNTHETIC 开发岗', '岗位要求：Python。'))
        self.assertEqual(targeted['requirements'][0]['state'], 'absent')
        self.assertIsNone(targeted['score'])


class ResumeManagerTests(TestCase):
    def test_original_copies_are_immutable_and_review_remains_explicit(self):
        with TemporaryDirectory() as root:
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'}).test_client()
            base = '/api/career/resumes'
            original = b'SYNTHETIC resume\nSkills\nPython\n'
            newer = b'SYNTHETIC resume updated\nSkills\nPython and SQL\n'
            def upload(data):
                return client.post(base + '/originals', headers=HEADERS, data={'file': (BytesIO(data), 'sample.txt')})

            one, two = upload(original), upload(newer)
            self.assertEqual((one.status_code, two.status_code), (201, 201))
            first, second = one.json['digest'], two.json['digest']
            self.assertNotEqual(first, second)
            self.assertEqual(upload(original).json['digest'], first)
            self.assertEqual(len(client.get(base, headers=HEADERS).json['originals']), 2)
            uri = base + '/originals/' + first
            response = client.get(uri, headers=HEADERS)
            self.assertEqual(response.data, original)
            self.assertIn('attachment', response.headers['Content-Disposition'])
            self.assertEqual(client.get(uri).status_code, 403)
            self.assertEqual(client.post(uri + '/review', headers=HEADERS).status_code, 201)
            self.assertFalse(client.get('/api/profile', headers=HEADERS).json['stats']['confirmed'])
            self.assertEqual(client.delete(uri, headers=HEADERS).status_code, 204)
            self.assertEqual(client.get(base + '/originals/' + second, headers=HEADERS).data, newer)

    def test_existing_pasted_job_is_a_manager_target(self):
        with TemporaryDirectory() as root:
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'}).test_client()
            response = client.post('/api/career/opportunities/analyze', headers=HEADERS,
                                   json={'title': 'SYNTHETIC 初级开发', 'jd': '岗位职责：使用 Python 完成接口开发。'})
            job = response.json['results'][0]
            choices = client.get('/api/career/resumes', headers=HEADERS).json['jobs']
            self.assertEqual(choices[0]['jd_version_id'], job['jd_version_id'])
            self.assertIn('粘贴岗位 JD', client.get('/career/resumes').get_data(as_text=True))


class SearchScopeTests(TestCase):
    def test_scope_separates_cache_selected_network_entry_and_failure(self):
        def event(stage, status, company_id=None, **details):
            return {'stage': stage, 'status': status, 'company_id': company_id, 'output': 0, **details}
        trace = [
            event('registry', 'selected', company_ids=['circleci', 'freshworks', 'cloudflare', 'tencent']),
            event('listing_transport', 'cache_hit', 'circleci'),
            event('official_site', 'cache_hit', 'circleci'),
            event('api_transport', 'http_429', 'freshworks'),
            event('api_transport', 'ok', 'tencent'),
        ]
        summary = _search_summary(trace, {'results': []}, [
            {'state': 'evidence_gap', 'verified_jd': True,
             'url': 'https://circleci.com/careers/jobs/8420901002/?gh_jid=8420901002'},
        ], None)['scope']
        self.assertEqual((summary['selected'], summary['requested'], summary['entry_read'], summary['jd'], summary['failed']),
                         (4, 2, 2, 1, 1))
        self.assertEqual(summary['total'] - summary['not_selected'], 4)

    def test_named_company_and_extra_direction_are_bounded(self):
        self.assertEqual({company.company_id for company, _ in shortlist('brand', expanded=True, company_id='circleci')},
                         {'circleci'})
        prefs = PREFS.model_copy(update={'company_id': 'circleci', 'expand_regions': True, 'include_related': True})
        with patch('app.career.matching.discover_direction', return_value=([], [])) as discovery:
            recommend_from_profile([fact(1, '使用 Python 和 FastAPI 开发 Agent 应用。')],
                                   profile=CandidateProfile(cities=['杭州']), preferences=prefs)
        self.assertGreaterEqual(discovery.call_count, 1)
        self.assertLessEqual(discovery.call_count, 2)
        self.assertTrue(all(call.kwargs['company_id'] == 'circleci' and not call.kwargs['cities']
                            for call in discovery.call_args_list))

    def test_interest_does_not_hide_a_job(self):
        with TemporaryDirectory() as root:
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'}).test_client()
            job = client.post('/api/career/opportunities/analyze', headers=HEADERS,
                              json={'title': 'SYNTHETIC 开发岗', 'jd': '岗位要求：Python。'}).json['results'][0]
            url = '/api/career/opportunities/' + job['job_id'] + '/feedback'
            self.assertFalse(client.post(url, headers=HEADERS, json={'reason': 'interested'}).json['hidden_from_search'])
            self.assertTrue(client.post(url, headers=HEADERS, json={'reason': 'not_interested'}).json['hidden_from_search'])


class ModelSettingsTests(TestCase):
    def test_model_lifecycle_uses_only_mocked_or_local_data_and_keeps_keys_out_of_responses(self):
        with TemporaryDirectory() as root, patch('app.career.model_settings.model_completion', return_value='OK') as model:
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'}).test_client()
            url, key = '/api/settings/model', 'SYNTHETIC_TEST_CREDENTIAL_341'
            self.assertEqual(client.get(url).status_code, 403)
            saved = client.put(url, headers=HEADERS, json={'model': 'deepseek-flash', 'api_key': key})
            self.assertTrue(saved.json['configured'])
            self.assertFalse(saved.json['connected'])
            self.assertNotIn(key, saved.get_data(as_text=True))
            tested = client.post(url + '/test', headers=HEADERS, json={'model': 'deepseek-flash'})
            self.assertTrue(tested.json['connected'])
            self.assertEqual(model.call_args.args[2], [{'role': 'user', 'content': 'Reply with OK.'}])
            self.assertNotIn(key, tested.get_data(as_text=True))
            changed = client.put(url, headers=HEADERS, json={'model': 'deepseek-v4-pro'})
            self.assertFalse(changed.json['connected'])
            removed = client.delete(url, headers=HEADERS)
            self.assertFalse(removed.json['configured'])
            self.assertNotIn(key, (Path(root) / 'deepseek-settings.json').read_text())
            self.assertEqual(client.get('/career/diagnosis').status_code, 200)

    def test_provider_errors_are_categorized_without_leaking_response_or_key(self):
        options = ((401, 'authentication'), (402, 'balance'), (404, 'model'), (429, 'rate_limited'))
        for status, code in options:
            with self.subTest(status=status), patch('app.career.model_settings.build_opener') as opener:
                opener.return_value.open.side_effect = HTTPError('https://api.deepseek.com', status,
                                                                 'SYNTHETIC_PROVIDER_BODY', Message(), BytesIO())
                with self.assertRaises(ModelFailure) as current:
                    model_completion('SYNTHETIC_TEST_CREDENTIAL_341', 'deepseek-flash', [], max_tokens=8)
                self.assertEqual(current.exception.code, code)
                self.assertNotIn('SYNTHETIC', str(current.exception))

    def test_fictional_key_failure_leaves_base_workflow_available(self):
        with TemporaryDirectory() as root, patch('app.career.model_settings.model_completion',
                                                  side_effect=ModelFailure('authentication', '认证失败')):
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'}).test_client()
            key = 'SYNTHETIC_INVALID_CREDENTIAL_341'
            response = client.post('/api/settings/model/test', headers=HEADERS, json={'api_key': key})
            self.assertEqual(response.status_code, 502)
            self.assertEqual(response.json['code'], 'authentication')
            self.assertNotIn(key, response.get_data(as_text=True))
            self.assertFalse(client.get('/api/settings/model', headers=HEADERS).json['connected'])
            result = client.post('/api/career/opportunities/analyze', headers=HEADERS,
                                 json={'title': 'SYNTHETIC Analyst', 'jd': '岗位要求：使用 SQL 汇总数据。'})
            self.assertEqual(result.status_code, 200)

    def test_resume_ai_suggestion_cannot_persist_or_add_invented_claims(self):
        with TemporaryDirectory() as root:
            profile = Path(root) / 'profile.sqlite3'
            archive = ProfileRepository(profile)
            archive.import_resume(parse_resume('sample.txt', '项目经历\nSYNTHETIC 演示项目\n使用 Python 开发接口。'.encode()))
            for item in archive.snapshot()['facts']:
                archive.update_fact(item['fact_id'], FactUpdate(revision=item['revision']))
            client = create_app({'TESTING': True, 'MASTER_RESUME_DB': profile}).test_client()
            client.put('/api/settings/model', headers=HEADERS, json={'api_key': 'SYNTHETIC_LOCAL_CREDENTIAL'})
            job = client.post('/api/career/opportunities/analyze', headers=HEADERS,
                              json={'title': 'SYNTHETIC 开发岗', 'jd': '岗位职责：使用 Python 开发接口。'}).json['results'][0]
            draft = client.post('/api/career/resumes', headers=HEADERS, json={
                'job_id': job['job_id'], 'jd_version_id': job['jd_version_id'],
            }).json['version']
            item = next(line for section in draft['data']['draft']['sections'] for line in section['items']
                        if line['section'] == 'projects' and not line.get('heading'))
            path = f"/api/career/resumes/{draft['id']}"
            before = client.get(path, headers=HEADERS).json
            with patch('app.resume_intelligence.routes.model_completion', return_value='{"text":"主导融资，增长 999%。"}'):
                response = client.post(path + '/ai-rewrite', headers=HEADERS, json={'item_id': item['id']})
            self.assertEqual(response.status_code, 502)
            self.assertEqual(response.json['code'], 'facts')
            self.assertEqual(client.get(path, headers=HEADERS).json, before)
