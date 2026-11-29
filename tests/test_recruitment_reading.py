import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from app.career.discovery import load_career_job, verify_job
from app.career.matching import CareerPreferences, analyze_job, recommend_from_profile
from jd_sources import Job
from job_discovery import official_detail, public_link
from recruitment_browser import _allow_request, is_dynamic_posting
from web_app import create_app


FEISHU = (
    'https://vrfi1sk8a0.jobs.feishu.cn/379481/position/7593287126134491434/detail',
    'https://xiaopeng.jobs.feishu.cn/campus/position/7699030218883172651/detail',
)
HAI = 'https://www.hairobotics.com/join-us/recruitment/robotics-engineering-manager'
BODY = '岗位职责：负责维护岗位检索工具，使用 Python 实现职位数据清洗、证据核验与结构化报告。' * 5


class RecruitmentReadingTests(unittest.TestCase):
    def test_hai_single_position_route_and_english_jd_headings(self):
        self.assertEqual(official_detail(HAI), HAI)
        self.assertIsNone(official_detail('https://www.hairobotics.com/join-us/recruitment'))
        html = '<main><h1>Robotics Engineer</h1><h2>Job Description</h2><p>' + (
            'Maintain the software platform, review test evidence and follow up on deployed robotics systems. ' * 3
        ) + '</p><h2>Job Requirement</h2><p>Practical software experience.</p></main>'
        with patch('public_recruiting.read_public', return_value=(html, 200)):
            job = load_career_job(None, HAI)
        self.assertEqual(job.title, 'Robotics Engineer')
        self.assertEqual(analyze_job(job, [])['source_grade'], 'A')

    def test_both_authorized_feishu_portals_share_visible_document_reader(self):
        for url in FEISHU:
            with self.subTest(url=url), patch('public_recruiting.read_public', return_value=('<main></main>', 200)):
                with patch('public_recruiting.read_rendered_posting', return_value=('软件实习', BODY, '')) as render:
                    job = load_career_job(None, url)
                render.assert_called_once_with(url)
                card = analyze_job(job, [])
                self.assertEqual((card['verification'], card['source_grade'], card['url']), ('verified', 'B', url))
        self.assertFalse(is_dynamic_posting('https://other.jobs.feishu.cn/campus/position/7699030218883172651/detail'))
        self.assertIsNone(public_link(FEISHU[0] + '?_signature=example'))

    def test_explicit_access_restriction_stops_browser_and_fetch_fallback(self):
        source = Mock()
        notices = []
        with patch('public_recruiting.read_public', return_value=('', 403)), patch(
            'public_recruiting.read_rendered_posting'
        ) as browser:
            with self.assertRaisesRegex(ValueError, 'HTTP 403'):
                load_career_job(source, FEISHU[0])
            pending = Job('软件开发实习', '', FEISHU[0], 'official-search')
            self.assertEqual(verify_job(pending, source, read_official=True, on_read_failure=notices.append), pending)
            browser.assert_not_called()
        source.post.assert_not_called()
        self.assertEqual(len(notices), 1)
        self.assertIn('HTTP 403', notices[0])

    def test_search_keeps_a_known_detail_without_a_jd_only_as_pending(self):
        job = Job('软件开发实习', '', FEISHU[0], 'official-search')
        output = recommend_from_profile([], preferences=CareerPreferences(directions=['software']),
                                        discover=lambda *_: ([job], []))
        self.assertEqual(output['results'], [])
        pending, = output['pending']
        self.assertEqual(pending['url'], FEISHU[0])
        self.assertIn('无法自动读取', pending['verification_note'])

    def test_failure_response_keeps_the_original_link_and_reason_in_both_web_flows(self):
        with TemporaryDirectory() as folder:
            client = create_app({
                'MASTER_RESUME_DB': Path(folder) / 'career.sqlite3',
                'CAREER_SOURCE_FACTORY': lambda: None,
            }).test_client()
            with patch('public_recruiting.read_public', return_value=('<main></main>', 200)), patch(
                'public_recruiting.read_rendered_posting', return_value=('', '', '浏览器加载超时。')
            ), patch('web_app.read_api_key', return_value=None):
                result = client.post('/api/career/opportunities/analyze', headers={'X-Profile-Request': '1'},
                                     json={'url': FEISHU[1]}).get_json()
                legacy = client.post('/api/job', json={'url': FEISHU[1]})
            self.assertEqual(result['results'], [])
            pending, = result['pending']
            self.assertEqual((pending['url'], pending['verification_note']), (FEISHU[1], '浏览器加载超时。'))
            self.assertEqual(legacy.status_code, 400)
            self.assertEqual(legacy.get_json(), {'url': FEISHU[1], 'error': '浏览器加载超时。'})

    def test_browser_allows_public_document_and_read_only_site_assets(self):
        target = urlsplit(FEISHU[0])

        def allowed(url, method='GET', navigation=False, kind='xhr'):
            return _allow_request(Mock(url=url, method=method, resource_type=kind,
                                       is_navigation_request=lambda: navigation), target)

        self.assertTrue(allowed(FEISHU[0], navigation=True))
        self.assertTrue(allowed('https://lf-package-cn.feishucdn.com/script.js', kind='script'))
        self.assertFalse(allowed('https://' + target.netloc + '/login', navigation=True))
        self.assertFalse(allowed('https://127.0.0.1/private'))
        self.assertFalse(allowed(FEISHU[0], method='POST'))
