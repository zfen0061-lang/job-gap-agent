import json
import unittest
from pathlib import Path
from unittest.mock import patch

from app.career.discovery import discover_direction
from app.career.matching import CareerPreferences, analyze_job, career_directions, career_portrait, recommend_from_profile
from career_catalog import ranking_profiles
from company_registry import recruitment_source
from jd_sources import Job
from public_recruiting import official_listing_links
from report_features import CandidateProfile
from tests.test_bc_matching import fact


CASES = Path(__file__).with_name('fixtures') / 'v3' / 'synthetic_cases.json'
SETTINGS = CareerPreferences(scoring_version='v3.0')


class V3MatchingTests(unittest.TestCase):
    def test_synthetic_benchmark_expected_conditions_and_direct_evidence(self):
        data = json.loads(CASES.read_text(encoding='utf-8'))
        self.assertEqual(data['classification'], 'SYNTHETIC')
        self.assertEqual(len(data['personas']), 12)
        self.assertEqual(sum(len(persona['jobs']) for persona in data['personas']), 36)
        for persona in data['personas']:
            facts = [fact(1, persona['education'], 'education'), fact(2, persona['practice']),
                     fact(3, '使用他人的资料制作机器视觉、反洗钱与 A/B 测试文档。', status='repository_backed')]
            profile = CandidateProfile(degree_origin=persona.get('origin'))
            portrait = career_portrait(facts, profile, SETTINGS)
            with self.subTest(persona=persona['id'], check='portrait'):
                self.assertIn(persona['major'], [row['name'] for row in portrait['majors']])
                self.assertIn(persona['direction'], [row['id'] for row in portrait['directions']])
            for title, jd, expected_status, expected_skill in persona['jobs']:
                with self.subTest(persona=persona['id'], synthetic_jd=title):
                    card = analyze_job(Job(title, jd), facts, profile=profile, preferences=SETTINGS)
                    self.assertEqual(card['eligibility']['status'], expected_status)
                    self.assertEqual(card['verification'], 'pending')
                    self.assertIsNone(card['url'])
                    match = next(row for row in card['matched'] if row['skill'] == expected_skill)
                    self.assertIn(match['jd_evidence'], jd)
                    self.assertEqual([(row['fact_id'], row['status']) for row in match['facts']], [(2, 'demonstrated')])
                    self.assertEqual(match['facts'][0]['source_quote'], persona['practice'])
                    self.assertNotIn(3, [ref['fact_id'] for row in card['matched'] for ref in row['facts']])
                    score = card['career_match']
                    self.assertEqual(sum(dim['weight'] for dim in score['dimensions'].values()), 100)
                    self.assertLess(score['known_weight'], 100)
                    if expected_status == '待确认':
                        self.assertIsNone(score['dimensions']['eligibility']['score'])

    def test_manual_major_direction_selection_and_exclusion(self):
        facts = [fact(1, '法学 本科', 'education'), fact(2, '完成合同审查。'), fact(3, '完成术语管理。')]
        self.assertGreaterEqual({row['id'] for row in career_directions(facts, SETTINGS)}, {'legal', 'localization'})
        options = CareerPreferences(scoring_version='v3.0', excluded_directions=['legal'])
        self.assertNotIn('legal', {row['id'] for row in career_directions(facts, options)})
        options = options.model_copy(update={'directions': ['trade', 'localization']})
        portrait = career_portrait(facts, CandidateProfile(major='英语'), options)
        self.assertEqual({row['id'] for row in portrait['directions']}, {'trade', 'localization'})
        self.assertEqual(portrait['majors'][0]['source'], 'manual')
        self.assertEqual(portrait['majors'][0]['facts'], [])
        self.assertEqual(portrait['confirmed_count'], 3)

    def test_explicit_declaration_and_incidental_mentions_do_not_prove_practice(self):
        rows = [fact(1, '熟悉合同审查', 'skill'), fact(2, '记录会议纪要，团队完成合同审查。'),
                fact(3, '计划开展合同审查。'), fact(4, '完成合同审查。', status='source_backed')]
        result = analyze_job(Job('法务实习', '职位要求：合同审查。'), rows, preferences=SETTINGS)
        self.assertEqual([(ref['fact_id'], ref['status']) for ref in result['matched'][0]['facts']], [(1, 'declared')])
        self.assertEqual(result['career_match']['dimensions']['experience']['score'], 0)
        result = analyze_job(Job('法务实习', '需要合同审查实践经验。'), rows, preferences=SETTINGS)
        self.assertEqual(result['matched'], [])
        self.assertEqual(result['gaps'][0]['skill'], '合同审查')

    def test_weight_versions_and_undisclosed_information(self):
        jd = Job('法务实习', '负责合同审查。\n薪资：300元/天。')
        records = [fact(1, '完成合同审查。', 'internship')]
        options = CareerPreferences(scoring_version='v3.0-practice', salary_min=250, salary_unit='day')
        card = analyze_job(jd, records, preferences=options)
        self.assertIsNone(card['salary'])
        self.assertEqual(card['career_match']['score'], 55)
        dimensions = card['career_match']['dimensions']
        self.assertEqual({name: item['weight'] for name, item in dimensions.items()}, ranking_profiles()['v3.0-practice'])
        self.assertIsNone(dimensions['eligibility']['points'])
        self.assertIsNone(dimensions['preferences']['points'])

    def test_three_direction_buckets_rank_known_fit_pending_and_conflict(self):
        links = [f'https://example.invalid/job/{key}' for key in ('fit', 'unknown', 'conflict', 'unverified')]
        rows = [
            Job('法务实习', '岗位要求：合同审查。\n本科及以上。', links[0], 'verified-fetch'),
            Job('法务助理', '岗位要求：合同审查。\n工作地点：深圳', links[1], 'verified-fetch'),
            Job('法务校招', '岗位要求：合同审查。\n硕士及以上。', links[2], 'verified-fetch'),
            Job('法务专员', '岗位要求：合同审查；法律检索。', links[3], 'official-search'),
        ]
        requested = CareerPreferences(directions=['legal', 'manufacturing', 'trade'], scoring_version='v3.0')
        queries = []

        def discover(direction, *_):
            queries.append(direction)
            return (list(reversed(rows)) if direction == 'legal' else []), []

        with patch('app.career.matching.public_link', side_effect=lambda url: url), patch(
            'app.career.matching._verified', side_effect=lambda job, url:
                   'pending' if job.retrieval == 'official-search' else 'verified'):
            result = recommend_from_profile([fact(1, '法学 本科', 'education'), fact(2, '完成合同审查。')],
                                            preferences=requested, discover=discover)
        self.assertCountEqual(queries, ['legal', 'manufacturing', 'trade'])
        self.assertEqual([row['url'] for row in result['results']], links[:2])
        self.assertEqual([row['url'] for row in result['excluded']], links[2:3])
        self.assertEqual([row['url'] for row in result['pending']], links[3:4])
        self.assertTrue(all(row['career_match']['score'] > 0 for row in result['excluded']))

    def test_specialized_search_discloses_only_curated_public_terms(self):
        class PublicSearch:
            def __init__(self):
                self.queries = []

            def post(self, operation, request):
                self.queries.append((operation, request['query']))
                return {'results': []}

        source = PublicSearch()
        with patch('app.career.discovery.official_listing_links', return_value=[]), patch(
            'app.career.discovery.greenhouse_jobs', return_value=[]
        ), patch('app.career.discovery.tencent_internships') as general:
            discover_direction(source, 'clinical', ('医学写作', 'PRIVATE_PERSON@example.invalid'), None, registry=True)
        general.assert_not_called()
        self.assertTrue(source.queries)
        self.assertTrue(all(operation == 'search' and 'site:' in query and '医学写作' in query
                            and 'PRIVATE_PERSON' not in query for operation, query in source.queries))

    def test_curated_source_follows_at_most_one_public_board_hop(self):
        home = 'https://careers.astrazeneca.com/'
        board = home + 'search-jobs/'
        posting = home + 'job/example/clinical-research/1234/567890'
        _, entry = recruitment_source(home)
        documents = {
            home: ('<a href="https://example.invalid/search-jobs/">Search all jobs</a>'
                   '<a href="/search-jobs/?token=placeholder">Search all jobs</a>'
                   '<a href="/search-jobs/">Search all jobs</a>', 200),
            board.rstrip('/'): (f'<a href="{posting}">Clinical Research Associate</a>', 200),
        }
        with patch('public_recruiting.read_public', side_effect=lambda url, _: documents[url]) as read:
            result = official_listing_links(entry, follow_board=True, title_filter=lambda title: 'Clinical' in title)
        self.assertEqual(result, [(posting, 'Clinical Research Associate')])
        self.assertEqual([call.args[0] for call in read.call_args_list], [home, board.rstrip('/')])


if __name__ == '__main__':
    unittest.main()
