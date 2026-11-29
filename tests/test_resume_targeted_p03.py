import io
import json
import unittest
from unittest.mock import Mock, patch

from pypdf import PdfReader

from agent import demo_analysis_json, jd_text
from resume_diff import check_manual_edit, review_targeted, sentence_spans, structured_diff
from resume_review import preserves_facts
from web_app import create_app


RESUME = ('合成候选人\n项目经历\n1. 使用 Python 开发日志工具并验证 12 条记录。'
          '使用 Python 编写配置工具并验证 8 条记录。\n承担会议记录与沟通协调。')
EVIDENCE = [
    {'skill': 'Python', 'quote': '使用 Python 开发岗位工具。'},
    {'skill': 'SQL', 'quote': '熟练使用 SQL。'},
]


class TargetedReviewTests(unittest.TestCase):
    def test_same_line_sentences_and_duplicate_text_have_distinct_ranges(self):
        first = '使用 Python 开发日志工具。'
        resume = f'项目经历\n1. {first}{first}\n😀 {first}'
        spans = sentence_spans(resume)
        self.assertEqual(len(spans), 3)
        self.assertEqual([resume[start:end] for start, end in spans[:2]], [first, first])
        self.assertEqual(len(set(spans)), 3)
        self.assertTrue(resume[spans[2][0]:spans[2][1]].startswith('😀'))

    def test_resume_header_and_education_are_preserved_without_suggestions(self):
        resume = '模拟候选人\nexample@example.org\n教育经历\n示例大学本科。\n项目经历\n使用 Python 开发工具。'
        result = review_targeted(resume, '岗位', EVIDENCE)
        self.assertEqual([row['original_text'] for row in result['items']], ['使用 Python 开发工具。'])

    def test_structured_diff_reconstructs_both_sides(self):
        a, b = '使用 Python 开发工具。', '借助 Python 开发工具。'
        parts = structured_diff(a, b)
        self.assertEqual(''.join(item['text'] for item in parts if item['op'] != 'insert'), a)
        self.assertEqual(''.join(item['text'] for item in parts if item['op'] != 'delete'), b)
        self.assertEqual({part['op'] for part in parts}, {'equal', 'insert', 'delete'})

    def test_only_grounded_suggestions_can_be_applied(self):
        def provider(messages):
            data = json.loads(messages[1]['content'])
            self.assertEqual(list(data['allowed_evidence'].values()), [[1], [1]])
            self.assertEqual(data['jd_fragments']['1']['quote'], EVIDENCE[0]['quote'])
            choices = list(data['blocks'])
            return json.dumps({'edits': [
                {'block_id': int(choices[0]), 'jd_evidence_id': 1,
                 'revision': '借助 Python 开发日志工具，验证 12 条记录。'},
                {'block_id': int(choices[1]), 'jd_evidence_id': 2,
                 'revision': '借助 Python 编写配置工具，验证 8 条记录。'},
            ]})

        result = review_targeted(RESUME, '岗位', EVIDENCE, provider)
        ready = [item for item in result['items'] if item['status'] == 'ready']
        self.assertEqual(len(ready), 1)
        self.assertEqual(ready[0]['jd_evidence']['quote'], EVIDENCE[0]['quote'])
        unsupported = [item for item in result['items'] if item['status'] == 'unsupported']
        self.assertTrue(any('无关' in item['reason'] for item in unsupported))
        self.assertTrue(all(item['suggested_text'] is None for item in unsupported))

    def test_no_jd_evidence_has_an_explicit_status_and_no_model_call(self):
        provider = Mock()
        result = review_targeted(RESUME, '岗位', [], provider)
        provider.assert_not_called()
        self.assertTrue(result['items'])
        self.assertEqual({item['status'] for item in result['items']}, {'unsupported'})

    def test_fact_protection_rejects_negation_metric_ownership_skill_and_new_project(self):
        pairs = (
            ('使用 Python 开发日志工具，未负责数据清洗。', '借助 Python 开发日志工具，负责数据清洗。'),
            ('使用 Python 验证 -12.5% 的偏差。', '借助 Python 验证 12.5% 的偏差。'),
            ('使用 Python 验证 12 个项目和 8 条记录。', '借助 Python 验证 8 个项目和 12 条记录。'),
            ('了解 Python，协助开发日志工具。', '熟练 Python，独立开发日志工具。'),
            ('使用 Python 开发日志工具。', '借助 Python 开发支付系统。'),
            ('使用 Python 开发日志工具。', '借助 Python 和 Rust 开发日志工具。'),
        )
        for before, after in pairs:
            with self.subTest(after=after):
                self.assertFalse(preserves_facts(before, after))

    def test_manual_edit_uses_the_same_protection(self):
        items = review_targeted(RESUME, '岗位', EVIDENCE)['items']
        row = next(item for item in items if '验证 12' in item['original_text'])
        legal = check_manual_edit(RESUME, EVIDENCE, row['id'], '借助 Python 开发日志工具，验证 12 条记录。')
        unsafe = check_manual_edit(RESUME, EVIDENCE, row['id'], '借助 Python 开发日志工具，验证 99 条记录。')
        self.assertEqual((legal['status'], unsafe['status']), ('ready', 'blocked'))
        self.assertIsNone(unsafe['suggested_text'])

    def test_targeted_reports_bind_evidence_to_the_original_resume(self):
        resume = '熟练 Python。\n使用 Python 开发日志工具并验证 12 条记录。'
        client = create_app().test_client()
        with patch('web_app.read_api_key', return_value='fixture'), patch(
            'web_app.model_request', return_value=lambda _: demo_analysis_json(),
        ):
            report = client.post('/api/check', json={'resume': resume, 'jd': jd_text}).get_json()['report']
        original = {'resume': resume, 'context': report['review_context'],
                    'edit': {'sentence_id': '2', 'text': '借助 Python 开发日志工具，验证 12 条记录。'}}
        bound = client.post('/api/review/targeted', json=original)
        self.assertEqual(bound.status_code, 200)
        self.assertEqual(bound.get_json()['item']['status'], 'ready')
        for changed in ({'resume': resume.replace('12', '99')}, {'context': report['review_context'] + 'x'}):
            response = client.post('/api/review/targeted', json={**original, **changed})
            self.assertEqual(response.status_code, 400)

    def test_offline_demo_returns_a_reviewable_diff_and_selectable_pdf_without_key(self):
        client = create_app().test_client()
        with patch('web_app.read_api_key', side_effect=AssertionError('offline')):
            demo = client.get('/api/demo').get_json()
            resume, context = demo['resume'], demo['report']['review_context']
            reviewed = client.post('/api/review/targeted', json={'resume': resume, 'context': context})
        self.assertEqual(reviewed.status_code, 200)
        item = next(item for item in reviewed.get_json()['items'] if item['status'] == 'ready')
        self.assertEqual(item['jd_evidence']['skill'], 'Python')
        final = resume[:item['start']] + item['suggested_text'] + resume[item['end']:]
        pdf = client.post('/api/export', json={'resume': final})
        self.assertEqual(pdf.status_code, 200)
        text = ''.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(pdf.data)).pages)
        self.assertIn(item['suggested_text'], text)
