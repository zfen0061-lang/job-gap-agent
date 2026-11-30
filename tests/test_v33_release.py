import io
import json
import tempfile
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader

from app.career.diagnosis import diagnose
from app.career.freshness import job_freshness
from app.career.matching import CareerPreferences, recommend_from_profile
from app.career_state import CareerState
from company_registry import matches_company_type, recruitment_source
from jd_sources import Job
from public_recruiting import _read_listing, lever_jobs
from report_features import CandidateProfile
from tests.test_bc_matching import fact
from tests import test_de_routes
from web_app import create_app


JD_URL = 'https://jobs.smartrecruiters.com/Freshworks/744000123123123-example'
HEADERS = {'X-Profile-Request': '1'}
OPTIONS = CareerPreferences(scoring_version='v3.0')


def card(checked_at, state='verified', jd='Synthetic candidate job description.'):
    return {'title': 'SYNTHETIC Marketing Specialist', 'url': JD_URL, 'jd': jd, 'checked_at': checked_at,
            'verification': state, 'application_strategy': {'key': 'match'}, 'source_type': 'official'}


class FreshnessTests(unittest.TestCase):
    def test_thresholds_use_last_successful_read_and_never_infer_job_expiration(self):
        now = datetime.now(timezone.utc)
        for age, expected in ((0, 'fresh'), (3, 'fresh'), (4, 'recheck'), (7, 'recheck'),
                              (8, 'stale'), (14, 'stale'), (15, 'archived')):
            data = card((now - timedelta(days=age)).isoformat())
            self.assertEqual(job_freshness(data, now=now)['state'], expected)
        self.assertEqual(job_freshness(card(now.isoformat(), 'pending'), now=now)['state'], 'unknown')

    def test_recheck_preserves_snapshot_and_tracks_changed_jd(self):
        with tempfile.TemporaryDirectory() as root:
            store = CareerState(Path(root) / 'jobs.sqlite3')
            now = datetime.now(timezone.utc)
            original, = store.save_cards([card((now - timedelta(days=15)).isoformat())])
            self.assertEqual(store.dashboard()['recent'], [])
            self.assertTrue(store.favor(original['job_id'], original['jd_version_id'], True))
            newer, = store.save_cards([card(now.isoformat(), jd='New synthetic description.')])
            self.assertEqual(newer['job_id'], original['job_id'])
            self.assertNotEqual(newer['jd_version_id'], original['jd_version_id'])
            self.assertTrue(newer['freshness']['jd_changed'])
            self.assertEqual(newer['freshness']['first_seen_at'], original['checked_at'])
            closed = card((now + timedelta(seconds=1)).isoformat(), 'expired', newer['jd'])
            store.save_cards([closed])
            self.assertFalse(store.dashboard()['recent'])
            self.assertEqual(store.saved_jobs()[0]['freshness']['state'], 'expired')
            self.assertEqual(store.job_version(original['job_id'], original['jd_version_id'])['jd'], original['jd'])

    def test_missing_link_is_distinct_from_official_closure_and_feedback_is_reversible(self):
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / 'jobs.sqlite3'
            store = CareerState(db)
            saved, = store.save_cards([card(datetime.now(timezone.utc).isoformat())])
            with store.connect(write=True) as handle:
                legacy = json.dumps({'verification':'verified', 'source_type':'official'})
                handle.execute('UPDATE career_job_versions SET metadata=?', (legacy,))
            with patch('app.career_routes.load_career_job', side_effect=ValueError('页面没有返回正文（HTTP 404）。')):
                app = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3',
                                  'CAREER_JOBS_DB': db})
                client = app.test_client()
                base = '/api/career/opportunities/' + saved['job_id']
                response = client.post(base+'/recheck', headers=HEADERS, json={'jd_version_id': saved['jd_version_id']})
                self.assertEqual(response.status_code, 200, response.get_json())
                updated = response.get_json()['job']
                self.assertEqual(updated['freshness']['state'], 'missing')
                self.assertEqual(updated['verification'], 'pending')
                self.assertTrue(updated['freshness']['last_read_at'])
                self.assertEqual(client.post(base+'/feedback', headers=HEADERS, json={'reason':'no'}).status_code, 400)
                feedback = client.post(base+'/feedback', headers=HEADERS, json={'reason':'not_interested'})
                self.assertTrue(feedback.get_json()['hidden_from_search'])
                self.assertEqual(store.job_version(saved['job_id'], saved['jd_version_id'])['feedback'], 'not_interested')
                cleared = client.post(base+'/feedback', headers=HEADERS, json={'reason':None})
                self.assertFalse(cleared.get_json()['hidden_from_search'])
                self.assertIsNone(store.job_version(saved['job_id'], saved['jd_version_id'])['feedback'])


class SearchAndDiagnosisTests(unittest.TestCase):
    def test_listing_follow_is_bounded_to_a_verified_employer_scope(self):
        home = 'https://jobs.smartrecruiters.com/Freshworks'
        registered = recruitment_source(home)
        self.assertIsNotNone(registered)
        company = registered[0]
        self.assertTrue(matches_company_type(company, [company.category]))
        self.assertEqual(matches_company_type(company, ['international']),
                         company.ownership == 'international' or company.category == 'international')
        def response(url, accept, *, follow):
            self.assertFalse(follow('https://jobs.smartrecruiters.com/EgisGroup/jobs'))
            self.assertFalse(follow('http://jobs.smartrecruiters.com/Freshworks/'))
            self.assertFalse(follow('https://jobs.smartrecruiters.com/Freshworks/?return=https://example.com'))
            self.assertTrue(follow(home + '/'))
            return 'fixture only', 200
        trace = []
        with patch('public_recruiting._LISTINGS', {}), patch('public_recruiting.read_public', side_effect=response):
            self.assertEqual(_read_listing(home, lambda *row: trace.append(row))[1], home+'/')
        self.assertEqual(trace[0][1], 'redirect_read')

    def test_public_lever_requires_registered_board_posting_and_matching_identifier(self):
        entry = recruitment_source('https://jobs.lever.co/vesync')[1]
        identifier = '39c20207-0bc0-4b57-bbd1-e1c98935f120'
        url = 'https://jobs.lever.co/vesync/' + identifier
        row = {'id':identifier,'text':'SYNTHETIC Graphic Designer','hostedUrl':url,
               'categories':{'commitment':'Full-time','location':'Synthetic city'},
               'description':'Design original graphical materials and deliver reviewed assets. '*5}
        altered = {**row, 'id':'00000000-0000-0000-0000-000000000000'}
        with patch('public_recruiting.read_public',return_value=(json.dumps([altered,row]),200)):
            jobs = lever_jobs(entry,re.compile('Designer'),None)
        self.assertEqual([job.url for job in jobs],[url])
        self.assertEqual(jobs[0].retrieval,'lever-json')
        with patch('public_recruiting.read_public',return_value=(json.dumps(row),200)):
            self.assertEqual(lever_jobs(entry,re.compile('Designer'),None,expected_url=url)[0].url,url)

    def test_recall_accepts_the_same_qualified_role_title_after_discovery(self):
        job = Job('Marketing Specialist', '岗位要求：品牌策划。负责制定品牌策划与活动方案。实践项目需要参与媒体投放与复核效果。'*3,
                  JD_URL, 'smartrecruiters-json')
        archive = [fact(1, '完成品牌策划并输出市场报告。')]
        result = recommend_from_profile(archive, preferences=CareerPreferences(directions=['brand'], scoring_version='v3.0'),
                                        discover=lambda *_: ([job], []))
        self.assertEqual([row['title'] for row in result['results']], ['Marketing Specialist'])

    def test_unrecorded_practice_is_not_a_zero_or_a_perfect_score(self):
        result = diagnose([fact(1, '技能：熟悉 Python。', 'skill')], CandidateProfile(), OPTIONS,
                          job=Job('SYNTHETIC 软件开发', '岗位要求：Python。本科及以上。'))
        axes = {row['key']: row for row in result['dimensions']}
        self.assertIsNone(axes['work']['coverage'])
        self.assertIsNone(axes['projects']['coverage'])
        self.assertIsNone(axes['education']['coverage'])
        self.assertLess(axes['skills']['coverage'], 100)
        self.assertFalse(axes['skills']['satisfied'])


class PreviewTests(unittest.TestCase):
    def test_preview_and_export_use_same_review_and_fact_gate(self):
        fixture = test_de_routes.ResumeGrowthAPITests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        draft = fixture.create(fixture.job())
        path = f'/api/career/resumes/{draft["id"]}/export'
        self.assertEqual(fixture.post(path, {}, {'mode':'standard', 'preview':'1'}).status_code,400)
        reviewed = fixture.review(draft).get_json()['version']
        path = f'/api/career/resumes/{reviewed["id"]}/export'
        before = fixture.archive.snapshot()
        preview = fixture.post(path, {}, {'mode':'standard', 'preview':'1'})
        exported = fixture.post(path, {}, {'mode':'standard', 'format':'pdf'})
        self.assertEqual(preview.status_code,200)
        self.assertTrue(preview.headers['Content-Disposition'].startswith('inline'))
        self.assertTrue(json.loads(preview.headers['X-Resume-Quality'])['passed'])
        expected = lambda response: [p.extract_text() for p in PdfReader(io.BytesIO(response.data)).pages]
        self.assertEqual(expected(preview),expected(exported))
        with patch('app.resume_intelligence.fidelity.preview_pages',return_value=[b'first-page']):
            pages = fixture.post(path, {}, {'mode':'standard','preview':'pages'})
        self.assertEqual(pages.get_json()['pages'], ['Zmlyc3QtcGFnZQ=='])
        self.assertIsNone(pages.get_json()['pdf'])
        self.assertIn('no-store', pages.headers['Cache-Control'])
        self.assertEqual(fixture.archive.snapshot(),before)
