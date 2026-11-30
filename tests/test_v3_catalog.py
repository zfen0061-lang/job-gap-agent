import hashlib
import json
import unittest
from collections import Counter
from urllib.parse import urlsplit

from career_catalog import DEFAULT_SCORING, RANKING_FIELDS, load_catalog, roles
from company_registry import EXPANSION_FILE, REGISTRY_FILE, recruitment_source, shortlist
from web_app import create_app


class V3CatalogTests(unittest.TestCase):
    def test_registry_extension_preserves_the_released_company_file_exactly(self):
        original = REGISTRY_FILE.read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         '002f22bf6fafbba2a508ce22361cf20aa9637b97f44c0ae03051d412d947a9e4')
        baseline = json.loads(original)['companies']
        additions = json.loads(EXPANSION_FILE.read_bytes())['companies']
        self.assertEqual(len(additions), 149)
        self.assertEqual(len({row['company_id'] for row in baseline + additions}), 350)
        self.assertEqual(sum(row['enabled'] for row in baseline), 151)
        self.assertGreaterEqual(len({row['industry'] for row in additions}), 20)
        for row in additions:
            self.assertNotIn('SYNTHETIC', row['name_zh'])
            self.assertTrue(row['identity_checked'])
            self.assertEqual(urlsplit(row['official_website']).scheme, 'https')
            self.assertEqual(row['verification_status'] == 'verified', row['enabled'])
            self.assertEqual(bool(row['entries']), row['enabled'])
            self.assertIsNone(row['last_job_found_at'])
            if row['enabled']:
                for entry in row['entries']:
                    self.assertIn(entry['grade'], ('A', 'B'))
                    self.assertEqual(recruitment_source(entry['url'])[0].company_id, row['company_id'])
            else:
                self.assertIsNone(row['source_grade'])
                self.assertIsNone(row['career_page_url'])

    def test_expanded_directory_and_legacy_api_are_both_available(self):
        with create_app({'TESTING': True}).test_client() as client:
            headers = {'X-Profile-Request': '1'}
            legacy = client.get('/api/career/companies', headers=headers).json['companies']
            current = client.get('/api/career/companies?coverage=v3', headers=headers).json['companies']
        self.assertEqual(len(legacy), 201)
        self.assertEqual(len(current), 350)
        self.assertEqual([row['id'] for row in legacy], [row['id'] for row in current[:201]])
        for row in current:
            if row['status'] == 'pending':
                self.assertEqual(row['entrances'], [])
                self.assertIsNone(row['career_page_url'])

    def test_taxonomy_and_weights_cover_all_twelve_groups(self):
        catalog = load_catalog()
        self.assertEqual(len({group['id'] for group in catalog['groups']}), 12)
        for group in catalog['groups']:
            self.assertGreaterEqual(len(group['fields']), 2)
        for role in roles().values():
            self.assertTrue(role['skills'] and role['tools'] and role['transferable'] and role['steps'])
        self.assertEqual(list(catalog['ranking'][DEFAULT_SCORING]), list(RANKING_FIELDS))
        self.assertEqual(list(catalog['ranking'][DEFAULT_SCORING].values()), [25, 20, 15, 15, 15, 10])

    def test_specialized_source_rotation_uses_verified_industries(self):
        serious_roles = ('legal', 'risk', 'brand', 'clinical', 'logistics')
        for name in serious_roles:
            with self.subTest(name=name):
                entries = shortlist(name)
                self.assertTrue(entries)
                self.assertLessEqual(len(entries), 10)
                self.assertTrue(all(row.enabled and row.industry in roles()[name]['industries'] for row, _ in entries))
