import json
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from company_registry import REGISTRY_FILE
from jd_sources import load_jobs
from job_discovery import job_source_metadata, official_detail, public_link


class ReleaseDataTests(unittest.TestCase):
    def test_original_sample_jobs_are_marked_and_have_no_public_posting_url(self):
        sample = Path(__file__).resolve().parents[1] / 'sample_jobs.json'
        jobs = load_jobs(sample, 10)
        self.assertEqual(len(jobs), 10)
        for job in jobs:
            with self.subTest(title=job.title):
                self.assertTrue(job.title.startswith('[SYNTHETIC]'))
                self.assertTrue(job.text.startswith('SYNTHETIC '))
                self.assertEqual(urlsplit(job.url).hostname, 'demo.jobs.invalid')
                self.assertEqual(job_source_metadata(job)['source_type'], 'synthetic')
                self.assertIsNone(public_link(job.url))
                self.assertIsNone(official_detail(job.url))

    def test_public_registry_keeps_source_counts_and_omits_raw_detail_payloads(self):
        records = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies']
        self.assertEqual(len(records), 201)
        self.assertEqual(Counter(r['source_grade'] for r in records if r['enabled']), {'S': 1, 'A': 142, 'B': 8})
        self.assertEqual(len({entry['host'] for r in records for entry in r['entries']}), 174)
        self.assertEqual(Counter(r.get('verification_status', 'verified') for r in records),
                         {'verified': 151, 'needs_review': 37, 'no_career_page': 13})
        for row in records:
            for event in row.get('verification_history', []):
                with self.subTest(company=row['company_id']):
                    self.assertTrue(event['attempts'])
                    self.assertTrue(all(set(attempt) == {'kind', 'result', 'count'} for attempt in event['attempts']))
                    self.assertTrue(set(event['job_detail']) <= {'status', 'method', 'body_characters', 'previous_attempt'})
                    self.assertNotIn('title', event['job_detail'].get('previous_attempt', {}))
