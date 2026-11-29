import unittest
from unittest.mock import Mock, patch

from app.career.discovery import discover_direction, verify_job
from app.career.matching import CareerPreferences, WEIGHTS, analyze_job, career_directions, recommend_from_profile
from jd_sources import Job
from report_features import CandidateProfile


def fact(fid, text, category='project', status='user_confirmed'):
    return {'fact_id': fid, 'text': text, 'status': status, 'category': category, 'experience': '候选人项目',
            'source_id': 1, 'source_line': fid, 'source_filename': 'private-profile.txt', 'source_quote': text,
            'revision': 2}


def job(title='后端开发实习', identifier=100000, body=None, retrieval='tencent-json', host='careers.tencent.com'):
    url = f'https://{host}/jobdesc.html?postId={identifier}' if host == 'careers.tencent.com' else (
        f'https://{host}/job/detail/{identifier}'
    )
    body = body or (f'岗位职责：负责 FastAPI 和 Python 服务的开发，维护稳定的在线接口和业务逻辑。{identifier} '
                    '任职要求：熟悉 FastAPI 和 Python 开发。工作过程关注可维护性和用户反馈，'
                    '按照开发文档完成交付，定期跟进实际需求和项目上线情况。\n工作地点：深圳')
    return Job(title, body, url, retrieval)


class CareerMatchingTests(unittest.TestCase):
    def test_infers_multiple_directions_from_confirmed_evidence_only(self):
        facts = [fact(1, '使用 LangGraph 构建工作流。'), fact(2, '使用 FastAPI 开发接口。'),
                 fact(3, '使用 SQL 查询数据。'), fact(4, '独立开展用户研究并整理反馈。'),
                 fact(5, '使用 pytest 测试接口。', status='source_backed')]
        rows = career_directions(facts)
        self.assertEqual({row['id'] for row in rows}, {'agent', 'backend', 'data', 'product_ops'})
        self.assertNotIn(5, [source['fact_id'] for row in rows for source in row['evidence']])
        self.assertEqual(career_directions([fact(6, '使用 pytest 测试接口。', status='repository_backed')]), [])

    def test_skills_are_cited_and_unconfirmed_keywords_are_excluded(self):
        facts = [fact(1, '使用 FastAPI 开发接口。'), fact(2, '使用 Python 开发接口。', status='inferred')]
        result = analyze_job(job(), facts)
        self.assertEqual(result['verification'], 'verified')
        self.assertIn('Python', [item['skill'] for item in result['gaps']])
        match = next(item for item in result['matched'] if item['skill'] == 'FastAPI')
        self.assertIn('FastAPI', match['jd_evidence'])
        self.assertEqual(match['facts'][0]['fact_id'], 1)
        self.assertEqual(match['facts'][0]['source_quote'], facts[0]['source_quote'])
        self.assertEqual(result['project_matches'][0]['facts'][0]['fact_id'], 1)
        self.assertEqual({key: entry['weight'] for key, entry in result['dimensions'].items()}, WEIGHTS)
        self.assertLess(result['known_weight'], 100)
        self.assertIsNone(result['dimensions']['availability']['points'])

    def test_explicit_api_maintenance_preserves_current_project_name(self):
        confirmed = fact(1, '使用 LangGraph 构建 Agent 工作流并维护 FastAPI API。')
        confirmed.update(project_id=8, project_name='新项目名')
        ignored = fact(2, '计划维护 FastAPI API。')
        result = analyze_job(job(), [confirmed, ignored])
        project = next(row for row in result['project_matches'] if row['skill'] == 'FastAPI')
        ref, = project['facts']
        self.assertEqual((ref['fact_id'], ref['project_id'], ref['project']), (1, 8, '新项目名'))
        self.assertIn('FastAPI', project['jd_evidence'])

    def test_hard_condition_exclusion_separate_from_high_score(self):
        source_job = job()
        jd = source_job.text + '\n仅面向 2028 届。\n本科及以上。\n每周至少 4 天。\n实习 3 个月。'
        source_job = Job(source_job.title, jd, source_job.url, source_job.retrieval)
        facts = [fact(1, '使用 FastAPI 和 Python 开发接口。')]
        profile = CandidateProfile(degree='bachelor', graduation_year=2027, cities=['深圳'], days_per_week=5, months=4)
        result = recommend_from_profile(facts, profile=profile,
                                        discover=lambda *_: ([source_job], []))
        self.assertEqual(result['results'], [])
        card, = result['excluded']
        self.assertGreater(card['score'], 0)
        self.assertEqual(card['eligibility']['status'], '不符合已披露条件')
        self.assertTrue(any(row['label'] == '毕业届次' and row['status'] == '不符合'
                            for row in card['eligibility']['conditions']))

    def test_unconfirmed_opening_status_and_expiration_are_not_top_results(self):
        facts = [fact(1, '使用 FastAPI 开发接口。')]
        openings = [job(identifier=100001), job(identifier=100002, retrieval='official-search'),
                    job(identifier=100003, retrieval='expired')]
        results = recommend_from_profile(facts, discover=lambda *_: (openings, []))
        self.assertEqual([row['verification'] for row in results['results']], ['verified'])
        self.assertEqual([row['verification'] for row in results['pending']], ['pending'])
        self.assertEqual([row['verification'] for row in results['expired']], ['expired'])

    def test_expired_result_wins_when_discovery_paths_disagree(self):
        facts = [fact(1, '使用 FastAPI 开发接口。')]
        active = job()
        expired = Job(active.title, active.text, active.url, 'expired')
        result = recommend_from_profile(facts, discover=lambda *_: ([active, expired], []))
        self.assertEqual(result['results'], [])
        self.assertEqual([item['url'] for item in result['expired']], [active.url])

    def test_duplicate_jobs_and_company_concentration_are_limited_without_padding(self):
        facts = [fact(1, '使用 FastAPI 开发接口。'), fact(2, '使用 Python 开发接口。')]
        companies = ['careers.tencent.com', 'zhaopin.meituan.com', 'campus.alibaba.com', 'zhaopin.jd.com']
        openings = [job(identifier=100001 + company_no * 10 + number,
                        retrieval='fetch', host=hostname)
                    for company_no, hostname in enumerate(companies) for number in range(4)]
        results = recommend_from_profile(facts, discover=lambda *_: (openings + openings, []))
        self.assertEqual(len(results['results']), 10)
        self.assertEqual(len({row['url'] for row in results['results']}), 10)
        self.assertLessEqual(max(sum(row['company'] == company for row in results['results'])
                                for company in {row['company'] for row in results['results']}), 3)

    def test_pasted_job_without_source_is_never_verified(self):
        result = analyze_job(Job('指定岗位', '岗位职责：负责 FastAPI 开发。', retrieval='user_provided'),
                             [fact(1, '使用 FastAPI 开发接口。')])
        self.assertEqual(result['verification'], 'pending')
        self.assertEqual(result['source_type'], 'user_provided')
        self.assertIsNone(result['url'])
        self.assertIn('FastAPI', {item['skill'] for item in result['matched']})

    def test_pasted_text_with_official_url_cannot_claim_verified_status(self):
        vacancy = job(retrieval='user_provided')
        result = analyze_job(vacancy, [fact(1, '使用 FastAPI 开发接口。')])
        self.assertEqual(result['verification'], 'pending')
        self.assertEqual(result['source_type'], 'user_provided')
        self.assertEqual(result['url'], vacancy.url)

    def test_equivalent_degree_and_remote_work_do_not_create_false_hard_exclusion(self):
        vacancy = job()
        redirected = Job(vacancy.title, vacancy.text.replace('工作地点：深圳', '工作地点：深圳，可远程')
                         + '\n本科及以上，或拥有等效实践经验。', vacancy.url, vacancy.retrieval)
        profile = CandidateProfile(degree='associate', cities=['南京'])
        result = analyze_job(redirected, [fact(1, '使用 FastAPI 开发接口。')], profile=profile)
        self.assertEqual(result['eligibility']['status'], '待确认')
        self.assertEqual(result['location'], '深圳，可远程')
        self.assertNotIn('不符合', [item['status'] for item in result['eligibility']['conditions']])

    def test_search_payload_sends_only_bounded_public_direction_and_terms(self):
        source = Mock()
        source.post.return_value = {'results': []}
        with patch('app.career.discovery.tencent_internships', return_value=[]), patch(
            'app.career.discovery.baidu_internships', return_value=[]
        ):
            discover_direction(source, 'data', ('SQL', 'PRIVATE full profile data'), 'internship')
        self.assertEqual(source.post.call_count, 2)
        for call in source.post.call_args_list:
            operation, payload = call.args
            self.assertEqual(operation, 'search')
            self.assertIn('数据分析', payload['query'])
            self.assertIn('SQL', payload['query'])
            self.assertNotIn('PRIVATE', payload['query'])

    def test_baidu_listing_rows_without_detail_confirmation_remain_pending(self):
        base = 'https://talent.baidu.com/jobs/detail/INTERN/'
        listings = [Job('后端开发实习', job(identifier=100001 + number).text,
                        base + f'{number:08d}-1111-2222-3333-123456789abc', 'baidu-page-json')
                    for number in range(5)]
        with patch('app.career.discovery.tencent_internships', return_value=[]), patch(
            'app.career.discovery.baidu_internships', return_value=listings
        ), patch('app.career.discovery.verify_job', side_effect=lambda item, _: item) as checker:
            results, _ = discover_direction(None, 'backend', (), 'internship')
        self.assertEqual(checker.call_count, 2)
        self.assertEqual([item.retrieval for item in results], ['baidu-page-json'] * 2 + ['official-search'] * 3)

    def test_explicit_expiration_from_official_source_is_retained(self):
        source = Mock()
        source.post.return_value = {'title': '官网', 'content': '该职位已下线'}
        opening = job(retrieval='official-search')
        expired = verify_job(opening, source)
        self.assertEqual(expired.retrieval, 'expired')
        self.assertEqual(expired.text, opening.text)
        self.assertEqual(analyze_job(expired, [])['verification'], 'expired')

    def test_explicit_directions_override_inference_without_using_unconfirmed_facts(self):
        settings = CareerPreferences(directions=['data', 'product_ops'])
        source = Mock(return_value=([], []))
        result = recommend_from_profile([fact(1, '使用 SQL 查询数据。', status='source_backed')],
                                        preferences=settings, discover=source)
        self.assertEqual({direction['id'] for direction in result['directions']}, {'data', 'product_ops'})
        self.assertTrue(all(not direction['evidence'] for direction in result['directions']))
        self.assertEqual([call.args[1] for call in source.call_args_list], [(), ()])
