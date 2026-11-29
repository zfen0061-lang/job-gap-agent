import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from pypdf import PdfReader

from app.resume_intelligence.fidelity import find_office
from app.resume_profile.extractor import parse_resume
from app.resume_profile.models import FactUpdate
from app.resume_profile.repository import ProfileRepository
from tests.test_de_generation import AGENT_JOB, DATA_JOB
from web_app import create_app


HEADERS = {'X-Profile-Request': '1'}
RESUMES = '/api/career/resumes'
GROWTH = '/api/career/growth'
TEXT = (
    '林晓\n教育经历\n示例大学 本科 2022–2026\n专业技能\n熟悉 LangGraph、Python、SQL。\n'
    '项目经历\n工作流演示 | 个人项目\n使用 LangGraph 构建 Agent 工作流。\n'
    '漏斗复盘 | 个人项目\n使用 SQL 查询转化漏斗并用 Pandas 分析结果。\n'
    '使用 Power BI 制作分析看板。\n参与秘密演示。\n'
)


class ResumeGrowthAPITests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.archive = ProfileRepository(Path(root.name) / 'profile.sqlite3')
        self.archive.import_resume(parse_resume('样本.txt', TEXT.encode()))
        for fact in self.archive.snapshot()['facts']:
            if '秘密' not in fact['text']:
                self.archive.update_fact(fact['fact_id'], FactUpdate(revision=fact['revision']))
        config = {'TESTING': True, 'MASTER_RESUME_DB': self.archive.database, 'CAREER_SOURCE_FACTORY': lambda: None}
        self.client = create_app(config).test_client()

    def get(self, path, params=None):
        return self.client.get(path, headers=HEADERS, query_string=params)

    def post(self, path, payload, params=None):
        return self.client.post(path, headers=HEADERS, json=payload, query_string=params)

    def job(self, data=AGENT_JOB):
        res = self.post('/api/career/opportunities/analyze', {'jd': data['jd'], 'title': data['title']})
        self.assertEqual(res.status_code, 200, res.get_json())
        card, = res.get_json()['results']
        return {key: card[key] for key in ('job_id', 'jd_version_id')}

    def create(self, job):
        result = self.post(RESUMES, job)
        self.assertEqual(result.status_code, 201, result.get_json())
        return result.get_json()['version']

    @staticmethod
    def rows(version):
        return [row for group in version['data']['draft']['sections'] for row in group['items']]

    def review(self, version, decisions=None):
        payload = decisions or [{'id': row['id'], 'decision': 'accepted'} for row in self.rows(version)]
        return self.post(f"{RESUMES}/{version['id']}/review", {'decisions': payload})

    def test_same_archive_yields_distinct_role_resumes_and_tracks_provenance(self):
        first = self.create(self.job())
        second = self.create(self.job(DATA_JOB))
        self.assertNotEqual(first['series_id'], second['series_id'])
        a, b = (v['data']['draft']['suggested_text'] for v in (first, second))
        self.assertNotEqual(a, b)
        self.assertIn('工作流演示', a)
        self.assertIn('漏斗复盘', b)
        self.assertNotIn('秘密演示', a + b)
        for row in self.rows(first):
            self.assertEqual(set(row['fact_ids']), {entry['fact_id'] for entry in row['evidence']})
            self.assertTrue(all(ref['source_quote'] and ref['source_filename'] for ref in row['evidence']))
        self.assertEqual(self.client.get(RESUMES).status_code, 403)

    def test_review_export_compare_restore_and_archive_is_unchanged(self):
        before = self.archive.snapshot()
        target = self.job()
        draft = self.create(target)
        original = f"{RESUMES}/{draft['id']}"
        self.assertEqual(self.post(original + '/export', {}, {'mode': 'standard'}).status_code, 400)
        bad = {'id': self.rows(draft)[0]['id'], 'decision': 'edited', 'text': '主导真实生产项目，增长 999%。'}
        self.assertEqual(self.review(draft, [bad]).status_code, 400)
        self.assertEqual(len(self.get(RESUMES, target).get_json()['versions']), 1)
        reviewed = self.review(draft)
        self.assertEqual(reviewed.status_code, 201, reviewed.get_json())
        version = reviewed.get_json()['version']
        self.assertEqual(self.review(draft).status_code, 409)
        diff = self.get(RESUMES + '/compare', {'left': draft['id'], 'right': version['id']}).get_json()
        self.assertTrue(diff['diff'])
        for output_format in ('docx', 'pdf'):
            export = self.post(f"{RESUMES}/{version['id']}/export", {}, {'format': output_format, 'mode': 'standard'})
            self.assertEqual(export.status_code, 200, export.get_json())
            self.assertIn(output_format, export.headers['Content-Disposition'])
            if output_format == 'pdf':
                self.assertIn('LangGraph', PdfReader(io.BytesIO(export.data)).pages[0].extract_text())
            else:
                with ZipFile(io.BytesIO(export.data)) as file:
                    self.assertIn('LangGraph', file.read('word/document.xml').decode())
        restore_path = f"{RESUMES}/series/{draft['series_id']}/restore"
        restore = self.post(restore_path, {'current_id': version['id'], 'version_id': draft['id']})
        self.assertEqual(restore.status_code, 201, restore.get_json())
        self.assertEqual(restore.get_json()['version']['restored_from'], draft['id'])
        self.assertEqual(self.archive.snapshot(), before)
        self.assertEqual(len(self.get(RESUMES, target).get_json()['versions']), 3)

    def test_removed_source_blocks_export_of_older_reviewed_resume(self):
        draft = self.create(self.job())
        review = self.review(draft).get_json()['version']['id']
        source = self.archive.snapshot()['sources'][0]['source_id']
        self.archive.delete_source(source)
        self.assertTrue(self.get(f'{RESUMES}/{review}').get_json()['outdated_facts'])
        self.assertEqual(self.post(f'{RESUMES}/{review}/export', {}, {'mode': 'standard'}).status_code, 409)

    @unittest.skipUnless(find_office() and shutil.which('pdftoppm'), 'LibreOffice and Poppler required')
    def test_reviewed_version_preserves_real_docx_template_and_blocks_pdf_roundtrip(self):
        self.archive.clear()
        self.archive.import_resume(parse_resume('booking.txt', b'Projects\nBuilt booking API\n'))
        fact, = self.archive.snapshot()['facts']
        self.archive.update_fact(fact['fact_id'], FactUpdate(revision=fact['revision']))
        draft = self.create(self.job({'title': 'API Developer', 'jd': 'Responsibilities: Design and build a booking API.'}))
        reviewed = self.review(draft, [
            {'id': row['id'], 'decision': 'rejected' if row['id'] == 'summary' else 'accepted'}
            for row in self.rows(draft)
        ])
        self.assertEqual(reviewed.status_code, 201, reviewed.get_json())
        ident = reviewed.get_json()['version']['id']
        path = f'{RESUMES}/{ident}/export'
        fixtures = Path(__file__).parent / 'fixtures' / 'de_fidelity'
        word = (fixtures / 'formatted-resume.docx').read_bytes()
        success = self.client.post(path, headers=HEADERS, query_string={'format': 'pdf', 'mode': 'preserve'},
                                   data={'template': (io.BytesIO(word), 'fixture.docx')})
        self.assertEqual(success.status_code, 200, success.get_json())
        self.assertTrue(json.loads(success.headers['X-Resume-Quality'])['passed'])
        complex_pdf = (fixtures / 'photo-columns-table.pdf').read_bytes()
        blocked = self.client.post(path, headers=HEADERS, query_string={'format': 'pdf', 'mode': 'preserve'},
                                   data={'template': (io.BytesIO(complex_pdf), 'fixture.pdf')})
        self.assertEqual(blocked.status_code, 422, blocked.get_json())
        self.assertIn('Word', blocked.get_json()['error'])
        self.assertNotIn('Content-Disposition', blocked.headers)

    def test_growth_progress_and_completed_project_returns_to_draft_only(self):
        target = self.job()
        report = self.get(GROWTH, target)
        self.assertEqual(report.status_code, 200, report.get_json())
        plan = report.get_json()
        rag = next(skill for skill in plan['skills'] if skill['name'] == 'RAG')
        self.assertNotEqual(rag['status'], 'confirmed_gap')
        update = self.post(GROWTH + '/progress', {**target, 'kind': 'gap', 'item_id': rag['key'], 'state': 'confirmed_gap'})
        self.assertEqual(update.status_code, 200, update.get_json())
        self.assertEqual(next(skill for skill in update.get_json()['skills'] if skill['key'] == rag['key'])['status'],
                         'confirmed_gap')
        project = update.get_json()['projects'][0]
        submission = {**target, 'project_id': project['id'], 'actually_completed': True,
                      'evidence': '我使用 Python 开发资料查找工具，完成接口测试。'}
        self.assertEqual(self.post(GROWTH + '/completion', submission).status_code, 400)
        archived = self.archive.snapshot()
        step = self.post(GROWTH + '/progress', {**target, 'kind': 'project', 'item_id': project['id'] + '/step/0', 'state': 'done'})
        self.assertEqual(step.get_json()['projects'][0]['progress']['completed_steps'], [0])
        progress = self.post(GROWTH + '/progress', {**target, 'kind': 'project', 'item_id': project['id'], 'state': 'done'})
        self.assertEqual(progress.status_code, 200, progress.get_json())
        response = self.post(GROWTH + '/completion', submission)
        self.assertEqual(response.status_code, 201, response.get_json())
        self.assertEqual(self.archive.snapshot(), archived)
        draft = self.archive.draft(response.get_json()['draft_id'])
        self.assertTrue(draft['sources'][0]['facts'])
