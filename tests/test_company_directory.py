import json
import unittest
from collections import Counter
from hashlib import sha256

from company_registry import REGISTRY_FILE
from web_app import create_app


class CompanyDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.client = create_app({'TESTING': True}).test_client()
        self.headers = {'X-Profile-Request': '1'}

    def test_directory_projects_all_companies_from_the_same_registry(self):
        registry = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies']
        response = self.client.get('/api/career/companies', headers=self.headers)
        self.assertEqual(response.status_code, 200)
        rows = response.get_json()['companies']
        self.assertEqual({row['id'] for row in rows}, {row['company_id'] for row in registry})
        self.assertEqual(len(rows), 201)
        expected = Counter(r['source_grade'] if r['enabled'] else None for r in registry)
        self.assertEqual(Counter(row['grade'] for row in rows), expected)
        # The original approved entries carry no V2.1 history and remain an exact migration baseline.
        originals = [r for r in registry if r['enabled'] and not r.get('verification_history')]
        self.assertEqual(Counter(r['source_grade'] for r in originals), {'A': 98, 'S': 1, 'B': 2})
        snapshot = json.dumps(originals, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
        self.assertEqual(sha256(snapshot).hexdigest(), 'fe2ae7636be429fa71d0d038219ae8d3f4f51e0a2d054769174847e1c510ff58')
        for row in rows:
            with self.subTest(company=row['id']):
                self.assertTrue(row['name'] and row['industry'] and row['category'])
                self.assertIn(row['market'], ('domestic', 'international'))
                self.assertNotIn('candidate_entries', row)
                if row['status'] == 'pending':
                    self.assertEqual(row['entrances'], [])
                    self.assertIsNone(row['internship'])
                    self.assertIsNone(row['campus'])
                else:
                    self.assertTrue(row['entrances'])
                    self.assertTrue(all(entry['url'].startswith('https://') for entry in row['entrances']))

    def test_company_page_is_linked_from_both_search_surfaces_and_api_is_local(self):
        for path in ('/', '/career'):
            with self.client.get(path) as response:
                self.assertIn('href="/companies"', response.get_data(as_text=True))
        with self.client.get('/companies') as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn('<h1>企业目录</h1>', response.get_data(as_text=True))
        response = self.client.get('/api/career/companies', headers={
            **self.headers, 'Origin': 'https://other.example',
        })
        self.assertEqual(response.status_code, 403)
