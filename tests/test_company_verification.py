import json
import unittest
from collections import Counter
from unittest.mock import patch
from urllib.parse import urlsplit

from company_registry import REGISTRY_FILE, UNVERIFIED_STATES, directory_companies, recruitment_source
from recruitment_browser import is_dynamic_posting


class CompanyVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies']
        cls.audited = [row for row in rows if row.get('verification_history')]
        cls.directory = {row['id']: row for row in directory_companies()}

    def test_new_verification_records_have_single_batches_and_traceable_evidence(self):
        batches = Counter()
        for row in self.audited:
            with self.subTest(company=row['company_id']):
                event = row['verification_history'][-1]
                self.assertEqual(event['release'], 'v2.1')
                self.assertEqual(event['status'], row['verification_status'])
                self.assertTrue(event['checked_at'] and event['reason'] and event['attempts'])
                self.assertEqual(event['previous']['source_grade'], 'pending')
                batches[event['batch']] += 1
                if row['enabled']:
                    self.assertTrue(event['identity']['evidence'])
                    self.assertTrue(row['entries'])
                    for entry in row['entries']:
                        self.assertEqual(entry['host'], urlsplit(entry['url']).hostname)
                        self.assertTrue(entry['evidence_url'].startswith('https://'))
                        self.assertEqual(recruitment_source(entry['url'])[0].company_id, row['company_id'])
        self.assertTrue(batches)
        self.assertEqual(batches, Counter({batch: 25 for batch in range(1, len(batches) + 1)}))

    def test_detailed_pending_statuses_never_expose_a_link_or_an_official_grade(self):
        for row in self.audited:
            with self.subTest(company=row['company_id']):
                projected = self.directory[row['company_id']]
                self.assertEqual(projected['verification_status'], row['verification_status'])
                if row['verification_status'] != 'verified':
                    self.assertEqual(projected['status'], 'pending')
                    self.assertIsNone(projected['grade'])
                    self.assertEqual(projected['entrances'], [])
                    self.assertTrue(projected['verification_note'])

    def test_migrated_directory_keeps_all_existing_company_ids(self):
        self.assertEqual(len(self.directory), 201)
        self.assertGreaterEqual(sum(row['status'] == 'verified' for row in self.directory.values()), 101)

    def test_legacy_and_detailed_unverified_states_share_the_pending_api_contract(self):
        rows = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies']
        pending = next(row for row in rows if not row['enabled'])
        legacy = {key: value for key, value in pending.items() if key != 'verification_status'}
        for status in (None, *UNVERIFIED_STATES):
            with self.subTest(status=status):
                row = legacy if status is None else dict(legacy, verification_status=status)
                with patch('company_registry._registry_rows', return_value=(row,)):
                    card, = directory_companies()
                self.assertEqual(card['status'], 'pending')
                self.assertEqual(card['verification_status'], status or 'needs_review')
                self.assertEqual(card['entrances'], [])

    def test_named_detail_routes_require_a_verified_company_and_a_scoped_board(self):
        for company_id, host, path in (
            ('pony', 'ponyai.jobs.feishu.cn', 'ponycampus'),
            ('bambulab', 'bambulab.jobs.feishu.cn', 'experienced'),
            ('lilith', 'lilithgames.jobs.feishu.cn', 'intern'),
        ):
            if self.directory[company_id]['status'] != 'verified':
                continue
            self.assertTrue(is_dynamic_posting(f'https://{host}/{path}/position/7711190959136278793/detail'))
            self.assertFalse(is_dynamic_posting(f'https://{host}/index/position/7711190959136278793/detail'))
        self.assertFalse(is_dynamic_posting(
            'https://unverified-company.jobs.feishu.cn/ponycampus/position/7711190959136278793/detail',
        ))
