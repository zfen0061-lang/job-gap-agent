import unittest
from unittest.mock import Mock, patch

from agent import demo_analysis_json, jd_text, my_resume
from jd_sources import Job
from job_discovery import job_source_metadata
from job_recommendations import recommend_jobs
from report_features import CandidateProfile
from web_app import create_app


class JobSourceTests(unittest.TestCase):
    def setUp(self):
        self.url = 'https://jobs.bytedance.com/campus/position/7644766035905136901/detail'
        self.other_url = 'https://jobs.bytedance.com/campus/position/7615512105395947829/detail'
        self.job = Job('真实岗位测试桩', jd_text, self.url, 'fetch')
        self.client = create_app().test_client()
        self.payload = {'title': self.job.title, 'jd': self.job.text, 'resume': my_resume, 'source_url': self.url}
        key = patch('web_app.read_api_key', return_value='fixture')
        provider = patch('web_app.model_request', return_value=lambda _: demo_analysis_json())
        key.start()
        provider.start()
        self.addCleanup(key.stop)
        self.addCleanup(provider.stop)

    def fetch_receipt(self):
        with patch('web_app.fetch_public_job', return_value=self.job):
            response = self.client.post('/api/job', json={'url': self.url})
        self.assertEqual(response.get_json(), {'title': self.job.title, 'text': self.job.text, 'url': self.url})
        return response.headers['X-Job-Source-Receipt']

    def check_source(self, payload):
        response = self.client.post('/api/check', json=payload)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()['report']['sources'][0]

    def test_typing_an_official_link_cannot_confirm_manually_pasted_content(self):
        source = self.check_source(self.payload)
        self.assertEqual((source['url'], source['source_type']), (self.url, 'user_provided'))

    def test_fetched_content_retains_official_source_with_adding_receipt_header(self):
        source = self.check_source({**self.payload, 'source_receipt': self.fetch_receipt()})
        self.assertEqual((source['url'], source['source_type'], source['retrieval']), (self.url, 'official', 'fetch'))

    def test_edited_content_is_marked_and_cannot_claim_the_official_receipt(self):
        token = self.fetch_receipt()
        for change in ({'jd': jd_text + ' 用户补充。'}, {'title': '用户已改标题'}):
            with self.subTest(change=change):
                source = self.check_source({**self.payload, **change, 'source_receipt': token})
                self.assertEqual(source['source_type'], 'user_edited')

    def test_changed_url_and_tampered_receipt_are_unverified(self):
        token = self.fetch_receipt()
        for extra in ({'source_url': self.other_url, 'source_receipt': token}, {'source_receipt': token + 'x'}):
            with self.subTest(extra=extra):
                self.assertEqual(self.check_source({**self.payload, **extra})['source_type'], 'user_provided')

    def test_snapshot_and_third_party_fetch_are_distinct_from_official_evidence(self):
        self.assertEqual(job_source_metadata(Job('快照', jd_text, self.url, 'snapshot'))['source_type'], 'snapshot')
        job = Job('公开平台', jd_text, 'https://example.org/job_detail/123456', 'public-fetch')
        self.assertEqual(job_source_metadata(job)['source_type'], 'public_page')

    def test_recommendation_filters_unverified_sources_and_preserves_legacy_fields(self):
        unverified = Job('假定有出处', jd_text, self.other_url)
        with patch('job_recommendations.discover_jobs', return_value=('AI Agent', [self.job, unverified], [])):
            result = recommend_jobs(Mock(), lambda _: demo_analysis_json(), my_resume, CandidateProfile())
        self.assertEqual(len(result['results']), 1)
        card = result['results'][0]
        self.assertEqual(card['report']['sources'][0]['url'], self.url)
        self.assertEqual(card['report']['sources'][0]['source_type'], 'official')
        self.assertEqual(card['match_evidence'][0]['skill_evidence']['status'], 'declared')
        self.assertIn('match_percentage', card['report'])
        self.assertIn('待确认', {condition['status'] for condition in card['report']['eligibility'][0]['conditions']})

    def test_provider_error_does_not_trigger_per_job_fallback(self):
        other = Job('第二个模拟岗位', jd_text, self.other_url, 'fetch')
        provider = Mock(side_effect=RuntimeError('模拟 401'))
        with patch('job_recommendations.discover_jobs', return_value=('AI Agent', [self.job, other], [])):
            result = recommend_jobs(Mock(), provider, my_resume, CandidateProfile())
        provider.assert_called_once()
        self.assertEqual(result['results'], [])
        self.assertTrue(any('模拟 401' in notice for notice in result['notices']))
