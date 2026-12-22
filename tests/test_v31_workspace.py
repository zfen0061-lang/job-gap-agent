import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app.career.matching import CareerPreferences, analyze_job, recommend_from_profile
from app.career.strategy import application_strategy, source_status
from app.career_state import CareerState
from company_registry import directory_companies, load_registry, shortlist
from jd_sources import Job
from report_features import CandidateProfile
from tests.test_bc_matching import fact
from web_app import create_app


OPTIONS = CareerPreferences(directions=['backend'], scoring_version='v3.0')
HEADERS = {'X-Profile-Request': '1'}


class RecommendationStrategyTests(unittest.TestCase):
    def test_three_strategies_have_distinct_evidence_and_risk(self):
        direct = {'skill': '内容策划', 'facts': [{'status': 'demonstrated'}]}
        unknown = {'status': '待确认', 'label': '毕业届次', 'jd_evidence': '仅面向 2027 届'}
        condition = {'status': '符合已核对条件', 'conditions': []}
        gap = {'skill': '品牌策划'}
        fit = application_strategy([direct], [], [], condition, 'verified')
        stretch = application_strategy([direct], [gap], [], condition, 'verified')
        expand = application_strategy([direct], [gap], [direct], {'status': '待确认', 'conditions': [unknown]}, 'verified')
        self.assertEqual([item['key'] for item in (fit, stretch, expand)], ['match', 'stretch', 'expand'])
        self.assertEqual(stretch['gaps'], ['品牌策划'])
        self.assertEqual(expand['risks'][0]['jd_evidence'], unknown['jd_evidence'])
        self.assertIsNone(application_strategy([direct], [], [], {'status': '不符合已披露条件'}, 'verified'))
        self.assertIsNone(application_strategy([direct], [], [], condition, 'pending'))

    def test_degree_and_origin_matrix_with_unknown_and_unrestricted(self):
        variants = [
            ('associate', 'domestic', None, '不符合'),
            ('bachelor', 'domestic', 'non_key', '符合'),
            ('bachelor', 'domestic', 'general', '符合'),
            ('bachelor', 'domestic', '985', '符合'),
            ('bachelor', 'overseas', None, '符合'),
            ('master', 'domestic', '211', '符合'),
            ('master', 'overseas', None, '符合'),
            ('doctor', 'domestic', None, '符合'),
            (None, None, None, '待确认'),
        ]
        for degree, origin, institution, expected in variants:
            with self.subTest(degree=degree, origin=origin, institution=institution):
                profile = CandidateProfile(degree=degree, degree_origin=origin, institution_type=institution, major='新闻传播')
                for jd, status in [('本科及以上。', expected), ('学历不限。', '符合'), ('负责开发 API。', '未说明')]:
                    outcome = analyze_job(Job('SYNTHETIC 后端开发', jd), [], profile=profile, preferences=OPTIONS)
                    self.assertEqual(outcome['requirements']['degree_requirement']['status'], status)
                cross = analyze_job(Job('SYNTHETIC 后端开发', '欢迎跨专业申请。'), [], profile=profile, preferences=OPTIONS)
                self.assertEqual(cross['requirements']['major_requirement']['status'], '符合')

    def test_true_opening_and_readability_are_independent_of_company_registration(self):
        self.assertEqual(source_status(True, 'pending', ''), {
            'company_entry': 'verified', 'opening': 'unconfirmed', 'jd': 'unavailable'})
        self.assertEqual(source_status(True, 'expired', 'old')['opening'], 'expired')
        self.assertEqual(source_status(True, 'verified', 'JD')['jd'], 'official_read')

    def test_work_rights_and_language_are_explicit_risks_and_are_not_inferred_from_major(self):
        job = Job('SYNTHETIC 国际化后端开发', '本科及以上。\nFull work rights in Australia.\nFluent English communication skills.')
        result = analyze_job(job, [fact(1, '英语专业 本科 2027届', 'education')], preferences=OPTIONS)
        self.assertEqual(result['eligibility']['status'], '待确认')
        self.assertEqual(result['requirements']['work_authorization']['status'], '待确认')
        self.assertEqual(result['requirements']['language_requirement']['status'], '待确认')

    def test_unreadable_details_keep_original_link_and_reason(self):
        url = 'https://careers.tencent.com/jobdesc.html?postId=534891'
        job = Job('SYNTHETIC 后端开发', '', url, 'official-search')
        results = recommend_from_profile([fact(1,'使用 Python 开发服务。')], preferences=OPTIONS,
            discover=lambda *_: ([job], ['SYNTHETIC 后端开发｜招聘站返回 HTTP 403']))
        pending, = results['pending']
        self.assertEqual(pending['url'], url)
        self.assertEqual(pending['verification_note'], '招聘站返回 HTTP 403')
        self.assertEqual(results['results'], [])

    def test_new_directory_contains_prior_ids_and_only_admits_evidenced_entries(self):
        previous = {item.company_id: item for item in load_registry(True)}
        current = {item.company_id: item for item in load_registry(latest=True)}
        self.assertLessEqual(previous.keys(), current.keys())
        for key, old in previous.items():
            if old.enabled:
                self.assertEqual((current[key].enabled, current[key].entries), (True, old.entries))
        for card in directory_companies(latest=True):
            if card['status'] == 'verified':
                self.assertTrue(card['entry_evidence'])
            else:
                self.assertFalse(card['entrances'])
        self.assertGreaterEqual(sum(item.enabled for item in current.values()), 350)
        self.assertEqual(sum(card['identity_verification'] != 'previously_recorded'
                             or card['verification_status'] in ('needs_review', 'no_career_page')
                             for card in directory_companies(latest=True)), len(current) - 221)
        for role in ('risk', 'visual', 'automation'):
            entries = shortlist(role, expanded=True)
            self.assertTrue(entries)
            self.assertTrue(all(company.enabled for company, _ in entries))
        self.assertNotEqual({company.company_id for company, _ in shortlist('risk', expanded=True)},
                            {company.company_id for company, _ in shortlist('visual', expanded=True)})

    def test_dashboard_uses_local_counts_and_prevents_raw_evidence_caching(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            store = CareerState(path / 'career-opportunities.sqlite3')
            store.save_cards([{'title': 'SYNTHETIC demo', 'url': 'https://example.org/job/1', 'jd': 'public example',
                'verification': 'verified', 'checked_at': datetime.now(timezone.utc).isoformat(),
                'application_strategy': {'key': 'match', 'risks': ['private evidence']}}])
            data = store.dashboard()
            self.assertEqual(data['recent'][0]['strategy'], 'match')
            self.assertNotIn('private evidence', str(data))
            with store.connect() as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            app = create_app({'TESTING': True, 'MASTER_RESUME_DB': path/'resume.sqlite3'})
            client = app.test_client()
            response = client.get('/api/career/workbench', headers=HEADERS)
            self.assertEqual(response.status_code, 200)
            self.assertIn('no-store', response.headers['Cache-Control'])
            self.assertEqual(client.get('/api/career/workbench').status_code, 403)
