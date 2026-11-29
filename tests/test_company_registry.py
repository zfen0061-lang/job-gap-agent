import json
import re
import unittest
from datetime import date
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from app.career.discovery import discover_direction
from app.career.matching import CareerPreferences, analyze_job, recommend_from_profile
from company_registry import REGISTRY_FILE, load_registry, recruitment_source, shortlist, site_groups
from jd_sources import Job
from job_discovery import official_detail
from public_recruiting import greenhouse_jobs, job_from_official_page
from report_features import CandidateProfile


BASE = (
    '工作地点：杭州\n岗位职责：使用 Python 开发岗位匹配应用，维护接口、数据校验和服务。'
    '参与项目开发，明确用户需求并编写自动化检查。\n任职要求：具备 Python 项目开发实践，'
    '能够解释指标定义、定位问题并维护软件模块。\n实习要求：至少三个月，每周至少四天。'
)
FACTS = [{'fact_id': 1, 'category': 'project', 'status': 'user_confirmed', 'text': '使用 Python 开发岗位匹配应用。'}]


def sample(number, requirements='', retrieval='fetch'):
    url = f'https://careers.tencent.com/jobdesc.html?postId={100000 + number}'
    return Job(f'软件开发实习 {number}', BASE + '\n' + requirements, url, retrieval)


class CompanyCatalogTests(unittest.TestCase):
    def test_catalog_has_audit_evidence_and_unique_recruiting_owners(self):
        rows = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))['companies']
        ids = {row['company_id'] for row in rows}
        self.assertGreaterEqual(len(rows), 200)
        self.assertEqual(len(ids), len(rows))
        for row in rows:
            self.assertIn(row['parent_company_id'], ids | {None})
            if row['source_grade'] == 'pending':
                self.assertFalse(row['enabled'])
                self.assertEqual(row['entries'], [])
            else:
                self.assertTrue(row['entries'])
                for entry in row['entries']:
                    self.assertEqual(urlsplit(entry['url']).hostname, entry['host'])
                    self.assertTrue(entry['evidence_url'].startswith('https://'))
                    self.assertTrue(entry['last_success_at'])
                    self.assertIn(entry['scope'], ('china', 'global'))

    def test_direction_search_is_bounded_and_market_sources_stay_distinct(self):
        entries = shortlist('agent', ('杭州',), as_of=date(2026, 11, 29))
        self.assertLessEqual(len(entries), 10)
        self.assertGreater(len({company.category for company, _ in entries}), 2)
        self.assertTrue(all(recruitment_source(entry.url) for _, entry in entries))
        groups = site_groups(entries)
        self.assertTrue(all(1 <= query.count('site:') <= 5 for query in groups))
        tenant = recruitment_source('https://boards.greenhouse.io/cloudflare/jobs/8245197')
        self.assertEqual((tenant[0].company_id, tenant[1].scope, tenant[1].grade), ('cloudflare', 'global', 'B'))
        self.assertIsNone(official_detail('https://boards.greenhouse.io/other/jobs/8245197'))

    def test_discovery_never_promotes_an_unregistered_result(self):
        source = Mock()
        source.post.return_value = {'results': [
            {'url': 'https://example.com/job_detail/123456', 'title': '软件开发实习', 'content': BASE},
            {'url': sample(1).url, 'title': sample(1).title, 'content': '该职位已下线'},
        ]}
        with patch('app.career.discovery.tencent_internships', return_value=[]), patch(
            'app.career.discovery.baidu_internships', return_value=[]
        ), patch('app.career.discovery.official_listing_links', return_value=[]), patch(
            'app.career.discovery.greenhouse_jobs', return_value=[]
        ), patch('app.career.discovery.job_from_official_page', return_value=None):
            jobs, _ = discover_direction(source, 'software', ('Python', 'private description'), 'internship',
                                         registry=True)
        self.assertEqual([job.url for job in jobs], [sample(1).url])
        self.assertEqual(analyze_job(jobs[0], FACTS)['verification'], 'pending')
        searches = [args[1]['query'] for args, _ in source.post.call_args_list if args[0] == 'search']
        self.assertTrue(searches)
        self.assertTrue(all('private description' not in q and q.count('site:') <= 5 for q in searches))

    def test_open_posting_json_requires_a_single_canonical_job_and_current_deadline(self):
        first = sample(1)
        posting = {'@type': 'JobPosting', 'title': first.title, 'url': first.url, 'description': BASE,
                   'jobLocation': {'address': {'addressLocality': '杭州'}}, 'validThrough': '2099-04-30'}

        def html(value):
            return '<script type="application/ld+json">' + json.dumps(value) + '</script>'

        with patch('public_recruiting.read_public', return_value=(html({'@graph': [posting]}), 200)):
            job = job_from_official_page(first.url)
        self.assertEqual(job.retrieval, 'official-page-json')
        self.assertIn('杭州', job.text)
        for invalid in ([posting, posting], {**posting, 'url': sample(9).url}):
            with self.subTest(invalid=invalid), patch('public_recruiting.read_public', return_value=(html(invalid), 200)):
                self.assertIsNone(job_from_official_page(first.url))
        with patch('public_recruiting.read_public', return_value=(html({**posting, 'validThrough': '2000-01-01'}), 200)):
            self.assertEqual(job_from_official_page(first.url).retrieval, 'expired')

    def test_official_html_reader_requires_one_job_heading_and_real_description(self):
        first = sample(5)
        posting = '<main><h1>' + first.title + '</h1><article><p>' + BASE + '</p></article></main>'
        with patch('public_recruiting.read_public', return_value=(posting, 200)):
            job = job_from_official_page(first.url)
        self.assertEqual(job.retrieval, 'official-page-html')
        with patch('public_recruiting.read_public', return_value=(posting + '<h1>另一个职位</h1>', 200)):
            self.assertIsNone(job_from_official_page(first.url))

    def test_public_board_reads_only_matching_board_details(self):
        company = next(company for company in load_registry() if company.company_id == 'cloudflare')
        entry = next(entry for entry in company.entries if entry.adapter == 'greenhouse')
        good = {'id': 8245197, 'title': 'Software Engineer Intern',
                'absolute_url': 'https://boards.greenhouse.io/cloudflare/jobs/8245197'}
        wrong = {**good, 'id': 12, 'absolute_url': 'https://boards.greenhouse.io/other/jobs/12'}
        with patch('public_recruiting.read_public', side_effect=[
            (json.dumps({'jobs': [wrong, good]}), 200),
            (json.dumps({**good, 'content': BASE, 'location': {'name': 'In-Office'}}), 200),
        ]) as read:
            jobs = greenhouse_jobs(entry, re.compile('Software Engineer'), 'internship')
        self.assertEqual(len(jobs), 1)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(jobs[0].retrieval, 'greenhouse-json')
        self.assertNotIn('工作地点：In-Office', jobs[0].text)


class EligibilityCatalogTests(unittest.TestCase):
    def test_degrees_do_not_depend_on_companies_or_education_ranking(self):
        different = [
            ('associate', '专科及以上学历', '符合'), ('associate', '本科及以上学历', '不符合'),
            ('bachelor', '本科及以上学历', '符合'), ('bachelor', '硕士及以上学历', '不符合'),
            ('master', '硕士及以上学历', '符合'), ('doctor', '硕士及以上学历', '符合'),
            ('master', '仅限本科生', '不符合'),
        ]
        for index, (degree, jd, expected) in enumerate(different):
            with self.subTest(degree=degree, jd=jd):
                card = analyze_job(sample(index, jd), FACTS, profile=CandidateProfile(degree=degree))
                self.assertEqual(card['requirements']['degree_requirement']['status'], expected)
                self.assertIn(jd, card['requirements']['degree_requirement']['jd_evidence'])

    def test_institution_overseas_major_and_experience_need_explicit_evidence(self):
        job = sample(5, '任职仅限985或211高校。\n接受海外高校毕业生。\n专业仅限计算机专业。\n至少2年全职工作经验。')
        profiles = [
            (CandidateProfile(degree='bachelor', institution_type='non_key', degree_origin='domestic',
                              major='数学', experience_years=0), ['不符合', '待确认', '不符合', '不符合']),
            (CandidateProfile(degree='bachelor', institution_type='general', degree_origin='overseas',
                              major='计算机科学与技术'), ['待确认', '符合', '符合', '待确认']),
            (CandidateProfile(degree='master', institution_type='985', degree_origin='overseas',
                              major='计算机科学与技术', experience_years=2), ['符合'] * 4),
            (CandidateProfile(degree='master', institution_type='211', major='计算机科学与技术'), ['符合', '待确认', '符合', '待确认']),
        ]
        keys = ('institution_requirement', 'overseas_degree_acceptance', 'major_requirement', 'experience_requirement')
        for profile, expected in profiles:
            with self.subTest(profile=profile):
                card = analyze_job(job, FACTS, profile=profile)
                self.assertEqual([card['requirements'][key]['status'] for key in keys], expected)

    def test_no_statement_is_distinct_from_an_explicitly_unrestricted_degree(self):
        missing = analyze_job(sample(2), FACTS)['requirements']['degree_requirement']
        unrestricted = analyze_job(sample(3, '学历不限。'), FACTS)['requirements']['degree_requirement']
        preferred = analyze_job(sample(4, '985或211院校优先。'), FACTS,
                                profile=CandidateProfile(institution_type='non_key'))
        self.assertEqual(missing['status'], '未说明')
        self.assertEqual(unrestricted['status'], '符合')
        self.assertNotEqual(preferred['eligibility']['status'], '不符合已披露条件')

    def test_english_degree_evidence_uses_education_context(self):
        ordinary = sample(6, 'Developers work with a high degree of autonomy.')
        enrollment = sample(7, "Are enrolled in a Bachelor's degree or above in Computer Science.")
        field = 'degree_requirement'
        requirement = analyze_job(ordinary, FACTS)['requirements'][field]
        self.assertEqual((requirement['status'], requirement['jd_evidence']), ('未说明', ''))
        requirement = analyze_job(enrollment, FACTS)['requirements'][field]
        self.assertEqual(requirement['status'], '待确认')
        self.assertIn("Bachelor's degree", requirement['jd_evidence'])

    def test_realistic_ranking_keeps_conflicts_out_and_shows_disclosed_salary_only(self):
        apply = sample(1, '任职要求：专科及以上学历。薪资：200-300元/天。')
        too_high = sample(2, '硕士及以上学历，且需要指导项目组。')
        result = recommend_from_profile(FACTS, profile=CandidateProfile(degree='associate', months=3, days_per_week=4,
                                            cities=['杭州']), preferences=CareerPreferences(directions=['software']),
                                        discover=lambda *_: ([apply, too_high, apply], []))
        self.assertEqual(len(result['results']), 1)
        self.assertEqual(len(result['excluded']), 1)
        self.assertEqual(result['results'][0]['source_grade'], 'S')
        self.assertEqual(result['results'][0]['salary'], '200-300元/天')
        self.assertEqual(result['results'][0]['recommendation_tier'], '匹配岗位')
        self.assertIsNone(result['excluded'][0]['salary'])


if __name__ == '__main__':
    unittest.main()
