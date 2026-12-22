import tempfile
import unittest
from unittest.mock import patch
import json
from pathlib import Path

from company_registry import directory_companies, recruitment_source
from web_app import create_app


class TestAssistant(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(tmp.name)/'test.db'}).test_client()
        self.headers = {'X-Profile-Request': '1'}
        self.job = dict(title='Agent 研发', jobId='abc_123', jd='使用 Python 开发智能体。', company='测试小公司')

    def test_distinct_sources(self):
        leads = self.client.get('/api/career/companies?coverage=all', headers=self.headers).json['companies']
        self.assertEqual(len(leads), len({x['id'] for x in leads}))
        self.assertGreater(len(leads), 1500)
        self.assertGreater(sum(x['status'] == 'verified' for x in leads), 370)
        self.assertTrue(all('entrances' not in x for x in leads if x['status'] == 'yc'))
        self.assertIsNone(recruitment_source('https://www.ycombinator.com/companies/test/jobs'))
        self.assertEqual(recruitment_source('https://join.fanruan.com/')[0].company_id, 'fanruan')
        self.assertGreater(len(directory_companies(reviewed=True)),473)

    @patch('app.career.finance.HTTPSConnection')
    @patch('app.career.finance.read_api_key',return_value='')
    def test_annual_report_is_opt_in(self, read_key, connection):
        url = '/api/career/companies/byd/reports'
        self.assertEqual(self.client.post(url).status_code,403)
        self.assertTrue(self.client.post(url,headers=self.headers).json['setup'])
        connection.assert_not_called()
        read_key.return_value = 'synthetic'
        res = connection.return_value.getresponse.return_value
        res.status = 200
        row = dict(thscode='002594.SZ',period='annual',fiscal_year=2025,currency='CNY',net_profit=-200)
        res.read.return_value = json.dumps({'code':0,'data':{'item':[row]}})
        report = self.client.post(url,headers=self.headers).json['reports'][0]
        self.assertIsNone(report['operating_income'])
        self.assertEqual(report['net_profit'],-200)
        res.read.return_value = '{"code":1234,"message":"synthetic"}'
        failure = self.client.post(url,headers=self.headers)
        self.assertEqual(failure.status_code,400)
        self.assertNotIn('synthetic',str(failure.json))
        self.assertEqual(self.client.post(url,headers={**self.headers,'X-Career-Demo':'1'}).status_code,404)

    def test_review_is_ephemeral_and_saving_keeps_source_separate(self):
        body = {'jobs':[self.job]}
        url = '/api/career/apply/review'
        review = self.client.post(url, headers=self.headers, json=body).json['results'][0]
        self.assertNotIn('job_id', review)
        self.assertFalse(review['recommended'])
        get = lambda: self.client.get('/api/career/companies?coverage=all', headers=self.headers).json['companies']
        self.assertFalse(any(x['status']=='local' for x in get()))
        saved = self.client.post(url, headers=self.headers, json=dict(body, save=True)).json['results'][0]
        self.assertEqual(get()[-1]['name'], self.job['company'])
        self.assertEqual(get()[-1]['status'], 'local')
        data = {key:saved[key] for key in ('job_id','jd_version_id')}
        self.client.post('/api/career/applications',headers=self.headers,json=dict(data,stage='applied'))
        duplicate = self.client.post(url, headers=self.headers, json=body).json['results'][0]
        self.assertTrue(duplicate['reason'])

    def test_demo_and_input_boundaries(self):
        h = dict(self.headers, **{'X-Career-Demo':'1'})
        self.client.post('/api/career/demo/start',headers=h)
        url = '/api/career/apply/plan'
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertEqual(self.client.get(url,headers=self.headers).json['skills'],[])
        plan = self.client.get(url,headers=h).json
        self.assertIn('Python',plan['greeting'])
        self.assertNotIn('fact_id',str(plan))
        url = '/api/career/apply/review'
        for job in (dict(self.job,jobId='../../unsafe'),dict(self.job,cookie='test')):
            self.assertEqual(self.client.post(url,headers=h,json={'jobs':[job]}).status_code,400)
        review = self.client.post(url,headers=h,json={'jobs':[self.job]}).json['results'][0]
        self.assertIn('Python',review['known'])
        self.assertTrue(review['recommended'])
        job = dict(self.job,jd="岗位职责：使用 Python 实现资料检索。")
        known = self.client.post(url,headers=h,json={'jobs':[job]}).json['results'][0]['known']
        self.assertIn('资料检索',known)
