import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.career.matching import CareerPreferences, analyze_job, career_portrait
from app.career_state import CareerState
from jd_sources import Job
from public_recruiting import read_official_job
from report_features import CandidateProfile
from tests.test_bc_matching import fact
from web_app import create_app


WORKDAY = 'https://tencent.wd1.myworkdayjobs.com/Tencent_Careers/job/London/SYNTHETIC-Intern_R123456'
DESCRIPTION = '<p>Design Python interfaces and write tests for data services. </p>' * 6


class RecruitingPolishTests(unittest.TestCase):
    def test_workday_requires_the_same_public_opening_and_confirmed_apply_status(self):
        info = {'externalUrl': WORKDAY, 'title': 'SYNTHETIC Software Intern',
                'jobDescription': DESCRIPTION, 'location': 'London', 'timeType': 'Full time',
                'posted': True, 'canApply': True}
        for changed, expected in (({}, 'workday-json'), ({'posted': False}, 'expired'),
                                  ({'canApply': False}, None),
                                  ({'externalUrl': WORKDAY.replace('R123456', 'R123457')}, None)):
            with self.subTest(changed=changed), patch('public_recruiting._public_json', return_value=(
                    {'jobPostingInfo': {**info, **changed}}, 200)) as fetch:
                result = read_official_job(WORKDAY, allow_render=False)
                self.assertEqual(result.job.retrieval if result.job else None, expected)
                self.assertEqual(fetch.call_args.args[0], WORKDAY.replace(
                    '/Tencent_Careers/', '/wday/cxs/tencent/Tencent_Careers/'))
                if expected == 'workday-json':
                    self.assertEqual(result.job.url, WORKDAY)
                    self.assertIn('工作地点：London', result.job.text)

    def test_throttling_and_tls_failures_are_not_treated_as_closed(self):
        with patch('public_recruiting._public_json', return_value=({}, 429)), patch(
                'public_recruiting.read_public') as html:
            result = read_official_job(WORKDAY, allow_render=False)
        html.assert_not_called()
        self.assertIn('HTTP 429', result.reason)
        self.assertIsNone(result.job)

        def tls_error(_url, _accept, *, report):
            report('transport_error', {'error_type': 'SSLEOFError'})
            return '', None

        circleci = 'https://circleci.com/careers/jobs/8420901002/?gh_jid=8420901002'
        with patch('public_recruiting.read_public', side_effect=tls_error):
            result = read_official_job(circleci)
        self.assertIn('TLS', result.reason)
        self.assertIsNone(result.job)

    def test_recheck_events_keep_verified_text_version_and_latest_condition_separate(self):
        with tempfile.TemporaryDirectory() as root:
            state = CareerState(Path(root) / 'jobs.sqlite3')
            now = datetime.now(timezone.utc)
            base = {'title': 'SYNTHETIC Software Intern', 'url': WORKDAY, 'jd': 'Original JD',
                    'source_type': 'official', 'verification': 'verified',
                    'checked_at': now.isoformat()}
            original, = state.save_cards([base])
            self.assertTrue(state.favor(original['job_id'], original['jd_version_id'], True))
            pending, = state.save_cards([{**base, 'verification': 'pending', 'link_check': 'unreachable',
                                          'checked_at': (now + timedelta(seconds=1)).isoformat()}])
            self.assertNotEqual(original['jd_version_id'], pending['jd_version_id'])
            self.assertEqual(state.saved_jobs()[0]['freshness']['state'], 'unknown')
            self.assertEqual(state.saved_jobs()[0]['latest_jd_version_id'], original['jd_version_id'])
            self.assertEqual(state.job_version(original['job_id'], original['jd_version_id'])['verification'],
                             'verified')
            update, = state.save_cards([{**base, 'jd': 'Updated JD',
                                         'checked_at': (now + timedelta(seconds=2)).isoformat()}])
            self.assertTrue(update['freshness']['jd_changed'])
            self.assertEqual(state.saved_jobs()[0]['latest_jd_version_id'], update['jd_version_id'])
            with closing(sqlite3.connect(state.path)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_pasted_jd_remains_usable_with_no_model_or_search_key(self):
        with tempfile.TemporaryDirectory() as root, patch('app.career_routes.read_api_key', return_value=''), \
             patch('web_app.read_api_key', return_value=''), patch('app.career_routes.load_career_job') as fetch:
            app = create_app({'TESTING': True, 'MASTER_RESUME_DB': Path(root) / 'profile.sqlite3'})
            client = app.test_client()
            response = client.post('/api/career/opportunities/analyze', headers={'X-Profile-Request': '1'},
                                   json={'title': 'SYNTHETIC Python Intern', 'jd': '岗位要求：使用 Python 开发服务。'})
        fetch.assert_not_called()
        self.assertEqual(response.status_code, 200, response.json)
        result = response.json['results'][0]
        self.assertEqual(result['source_type'], 'user_provided')
        self.assertNotEqual(result['verification'], 'verified')


class EducationBoundariesTests(unittest.TestCase):
    def test_undisclosed_education_is_independent_of_school_route_and_experience(self):
        cohorts = [
            ('vocational', {'academic_track': 'vocational'}), ('associate', {'academic_track': 'higher_vocational'}),
            ('associate', {}), ('bachelor', {'academic_track': 'top_up'}), ('bachelor', {'institution_type': 'general'}),
            ('bachelor', {'institution_type': 'tier_one'}), ('bachelor', {'institution_type': 'tier_two'}),
            ('bachelor', {'institution_type': 'non_key', 'career_stage': 'new_graduate'}),
            ('bachelor', {'institution_type': '211'}), ('master', {'institution_type': '985'}),
            ('doctor', {'degree_origin': 'domestic'}), ('master', {'degree_origin': 'domestic'}),
            ('bachelor', {'degree_origin': 'overseas'}), ('master', {'degree_origin': 'overseas'}),
            ('doctor', {'degree_origin': 'overseas'}), ('bachelor', {'academic_track': 'joint_program'}),
            ('bachelor', {'career_stage': 'career_change'}), ('bachelor', {'career_stage': 'experienced', 'experience_years': 4}),
        ]
        job = Job('SYNTHETIC Software Engineer', '岗位职责：使用 Python 开发应用接口。', None, 'user_provided')
        evidence = [fact(1, '使用 Python 开发并部署接口。')]
        for degree, traits in cohorts:
            with self.subTest(degree=degree, **traits):
                profile = CandidateProfile(degree=degree, **traits)
                result = analyze_job(job, evidence, profile=profile, preferences=CareerPreferences(scoring_version='v3.0'))
                conditions = {row['label']: row['status'] for row in result['eligibility']['conditions']}
                for field in ('学历', '院校背景', '专业', '毕业届次'):
                    self.assertEqual(conditions[field], '未说明')
                self.assertTrue(result['matched'])

    def test_top_up_does_not_borrow_an_earlier_degrees_cohort(self):
        profile = CandidateProfile(degree='bachelor', academic_track='top_up')
        preferences = CareerPreferences()
        earlier = fact(1, '高职 软件技术 2025届', 'education')
        self.assertIsNone(career_portrait([earlier], profile, preferences)['graduation_year'])
        new = fact(2, '本科 软件工程 2027届', 'education')
        self.assertEqual(career_portrait([earlier, new], profile, preferences)['graduation_year'], 2027)
