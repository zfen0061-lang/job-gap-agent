import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.career_state import CareerState
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
DEMO = {**HEADERS, 'X-Career-Demo': '1'}
API = '/api/career/'


class ReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = {'TESTING': True, 'MASTER_RESUME_DB': self.root / 'profile.sqlite3'}
        self.client = create_app(self.config).test_client()

    def get(self, name, demo=False):
        return self.client.get(API + name, headers=DEMO if demo else HEADERS)

    def post(self, name, payload=None, demo=False):
        return self.client.post(API + name, headers=DEMO if demo else HEADERS, json=payload)

    def start(self):
        reply = self.post('demo/start')
        self.assertEqual(reply.status_code, 200, reply.get_json())
        self.assertGreater(reply.get_json()['stats']['confirmed'], 5)
        with patch('app.career_routes.job_source', side_effect=AssertionError('demo must stay offline')):
            found = self.post('opportunities/search', {}, True)
        self.assertEqual(found.status_code, 200)
        return found.get_json()['results'][0]

    def test_demo_is_fictional_offline_and_isolates_versions_favorites_and_archive(self):
        job = self.start()
        self.assertEqual(job['verification'], 'demo')
        self.assertIsNone(job['url'])
        self.assertTrue(job['matched'] and job['project_matches'] and job['experience_matches'])
        self.assertTrue(all(ref['category'] in ('work', 'internship')
                            for match in job['experience_matches'] for ref in match['facts']))
        profile = self.client.get('/api/profile', headers=DEMO).get_json()
        self.assertTrue(all('虚构' in item['filename'] for item in profile['sources']))
        self.assertEqual(self.client.get('/api/profile', headers=HEADERS).get_json()['stats']['facts'], 0)
        self.assertFalse((self.root / 'profile.sqlite3').exists())
        keys = {key: job[key] for key in ('job_id', 'jd_version_id')}
        self.assertEqual(self.post('resumes', keys, False).status_code, 404)
        version = self.post('resumes', keys, True)
        self.assertEqual(version.status_code, 201, version.get_json())
        self.assertEqual(self.post(f"opportunities/{job['job_id']}/favorite",
                                   {'jd_version_id': job['jd_version_id'], 'favorite': True}, True).status_code, 200)
        self.assertEqual(self.get('opportunities/favorites').get_json()['results'], [])
        self.assertEqual(self.get('resumes').get_json()['versions'], [])
        self.client = create_app(self.config).test_client()
        self.assertEqual(len(self.get('opportunities/favorites', True).get_json()['results']), 1)
        listed, = self.get('resumes', True).get_json()['versions']
        self.assertFalse(listed['outdated'])
        used_id = int(next(iter(version.get_json()['version']['data']['facts'])))
        archived = next(row for row in profile['facts'] if row['fact_id'] == used_id)
        edit = self.client.patch('/api/profile/facts/' + str(used_id), headers=DEMO, json={
            'revision': archived['revision'], 'text': archived['text'] + '（演示更新）',
        })
        self.assertEqual(edit.status_code, 200)
        self.assertTrue(self.get('resumes', True).get_json()['versions'][0]['outdated'])
        self.assertFalse((self.root / 'profile.sqlite3').exists())
        self.assertEqual(self.post('opportunities/analyze', {'url': 'https://example.test/jobs/1'}, True).status_code, 400)

    def test_tracking_from_saved_job_updates_and_persists_history(self):
        job = self.start()
        keys = {key: job[key] for key in ('job_id', 'jd_version_id')}
        result = self.post('applications', keys, True)
        self.assertEqual(result.status_code, 201, result.get_json())
        ident = result.get_json()['id']
        self.assertTrue(self.post('applications', keys, True).get_json()['existing'])
        payload = {**keys, 'stage': 'interview', 'applied_on': '2026-11-28',
                   'interview_at': '2026-12-01T15:00', 'notes': '准备作品演示', 'revision': 1}
        endpoint = API + 'applications/' + str(ident)
        self.assertEqual(self.client.patch(endpoint, headers=DEMO, json=payload).status_code, 200)
        self.assertEqual(self.client.patch(endpoint, headers=DEMO, json=payload).status_code, 409)
        self.client = create_app(self.config).test_client()
        record, = self.get('applications', True).get_json()['records']
        self.assertEqual(record['stage'], 'interview')
        self.assertEqual(record['interview_at'], payload['interview_at'])
        self.assertEqual([step['stage'] for step in record['history']], ['saved', 'interview'])
        self.assertEqual(self.get('applications').get_json()['records'], [])

    def test_feedback_is_local_private_and_manageable(self):
        self.assertEqual(self.client.get(API + 'feedback').status_code, 403)
        rejected = self.post('feedback', {'kind': 'bug', 'message': 'timeout', 'diagnostic': 'Token: ' + 'ghp_' + 'x' * 30})
        self.assertEqual(rejected.status_code, 400)
        self.assertNotIn('ghp_', rejected.get_data(as_text=True))
        for message in ('联系 person@example.test', '用 Bearer ' + 'some-token'):
            self.assertEqual(self.post('feedback', {'kind': 'bug', 'message': message}).status_code, 400)
        created = self.post('feedback', {'kind': 'experience', 'message': '首屏导航清楚'})
        self.assertEqual(created.get_json()['status'], 'saved_locally')
        self.client = create_app(self.config).test_client()
        saved, = self.get('feedback').get_json()['records']
        self.assertEqual(saved['message'], '首屏导航清楚')
        self.assertEqual(self.get('feedback', True).get_json()['records'], [])
        self.assertEqual(self.client.delete(API + 'feedback/' + str(saved['id']), headers=HEADERS).status_code, 204)
        self.assertEqual(self.get('feedback').get_json()['records'], [])

    def test_existing_database_can_be_read_before_migration_and_backed_up(self):
        db_path = self.root / 'career-opportunities.sqlite3'
        store = CareerState(db_path)
        stored, = store.save_cards([{'title': '旧岗位', 'url': None, 'jd': '旧 JD', 'checked_at': '2026-11-28'}])
        store.favor(stored['job_id'], stored['jd_version_id'], True)
        with closing(sqlite3.connect(db_path)) as old, old:
            old.execute('DROP TABLE career_applications')
            old.execute('DROP TABLE career_feedback')
        self.assertEqual(self.get('opportunities/favorites').get_json()['results'][0]['title'], '旧岗位')
        self.assertEqual(self.get('applications').get_json()['records'], [])
        self.assertEqual(self.post('applications', {'company': '示例', 'title': '新岗位'}).status_code, 201)
        backup_path = self.root / 'backup.sqlite3'
        with closing(sqlite3.connect(db_path)) as src, closing(sqlite3.connect(backup_path)) as backup:
            src.backup(backup)
            self.assertEqual(backup.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.client = create_app({**self.config, 'CAREER_JOBS_DB': backup_path}).test_client()
        self.assertEqual(self.get('applications').get_json()['records'][0]['title'], '新岗位')
        self.assertEqual(len(self.get('opportunities/favorites').get_json()['results']), 1)

    def test_invalid_manual_link_and_dates_do_not_create_tracker(self):
        for fields in ({'url': 'file:///C:/secret'}, {'applied_on': '2026-13-12'}, {'interview_at': '2026-10-10'}):
            self.assertEqual(self.post('applications', {'title': '岗位', **fields}).status_code, 400)
        self.assertEqual(self.get('applications').get_json()['records'], [])
