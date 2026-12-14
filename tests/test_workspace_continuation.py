import io
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tests.test_bc_career_routes import HEADERS, JD, RESUME
from web_app import create_app


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        app = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(directory.name) / 'profile.sqlite3'})
        self.client = app.test_client()

    def dashboard(self, headers=HEADERS):
        response = self.client.get('/api/career/workbench', headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json

    def post(self, url, **data):
        result = self.client.post(url, headers=HEADERS, json=data)
        self.assertLess(result.status_code, 300, result.json)
        return result.json

    def test_resume_import_without_exposing_its_contents(self):
        base = '/api/profile/import-drafts'
        path = f"{base}/{self.post(base)['draft_id']}"
        self.assertEqual(self.dashboard()['pending_imports'], 0)
        response = self.client.post(path + '/sources', headers=HEADERS,
                                    data={'file': (io.BytesIO(RESUME.encode()), 'private-file.txt')})
        self.assertEqual(response.status_code, 201)
        data = self.dashboard()
        self.assertEqual(data['pending_imports'], 1)
        self.assertNotIn('private-file', str(data))
        self.assertNotIn('LangGraph', str(data))
        self.client.delete(path, headers=HEADERS)
        self.assertEqual(self.dashboard()['pending_imports'], 0)

    def test_manual_jobs_keep_version_and_respect_feedback_and_demo_boundary(self):
        base = '/api/career/opportunities'
        job = self.post(base + '/analyze', title='开发岗', jd=JD)['results'][0]
        data = self.dashboard()
        row, = data['continue_jobs']
        self.assertFalse(data['recent'])
        self.assertEqual(row['source_type'], 'user_provided')
        for field in ('job_id', 'jd_version_id'):
            self.assertEqual(row[field], job[field])
        self.assertNotIn('jd', row)
        self.assertNotIn('LangGraph', str(data))
        self.assertFalse(self.dashboard({**HEADERS, 'X-Career-Demo': '1'})['continue_jobs'])
        self.post(base + '/' + job['job_id'] + '/feedback', reason='not_interested')
        self.assertFalse(self.dashboard()['continue_jobs'])

    def test_next_interview_uses_local_time_and_active_stage(self):
        now = datetime.now()
        for day, stage in [(3, 'interview'), (-1, 'interview'), (1, 'withdrawn'), (2, 'interview')]:
            self.post('/api/career/applications', title=f'Job {day}', stage=stage, notes='private notes',
                      interview_at=(now + timedelta(days=day)).isoformat(timespec='minutes'))
        data = self.dashboard()
        self.assertEqual(data['interview']['title'], 'Job 2')
        self.assertNotIn('private notes', str(data))
        self.assertEqual(data['stages']['interview'], 3)
