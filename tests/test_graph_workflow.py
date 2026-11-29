import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from agent import demo_analysis_json, jd_text, main, my_resume
from app.agent.graph import open_workflow
from app.agent.state import JobGapInput
from jd_sources import DeepSeekJobSource, Job
from report_features import CandidateProfile
from web_app import create_app


class GraphWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.url = 'https://jobs.bytedance.com/campus/position/7644766035905136901/detail'
        self.job = Job('Agent 实习', jd_text, self.url)
        self.jobs_file = self.root / 'jobs.json'
        self.jobs_file.write_text(json.dumps([
            {'title': self.job.title, 'text': self.job.text, 'url': self.url},
        ]), encoding='utf-8')
        self.inputs = JobGapInput('target', my_resume, 'AI Agent 应用开发实习',
                                  self.root / 'reports', self.root / 'history.sqlite3')
        self.source = Mock(spec=DeepSeekJobSource)
        self.source.search.return_value = [self.job], ['搜索测试提示']
        self.source.fetch_job.return_value = self.job
        self.model = Mock(return_value=demo_analysis_json())

    def run_flow(self, inputs=None, provider=None):
        with open_workflow() as workflow:
            return workflow.run(inputs or self.inputs, self.source, provider or self.model, thread_id='test')

    def test_target_uses_original_search_and_validates_once(self):
        snapshots = Mock()
        with open_workflow() as workflow:
            result = workflow.run(self.inputs, self.source, self.model, thread_id='target', on_jobs=snapshots)
        self.source.search.assert_called_once_with(self.inputs.target, 10)
        self.source.fetch_job.assert_not_called()
        self.model.assert_called_once()
        snapshots.assert_called_once_with([self.job])
        self.assertEqual((result['task_status'], result['model_call_count'], result['retry_count']), ('completed', 1, 0))
        self.assertEqual(result['validation_errors'], [])
        self.assertEqual(result['report']['match_percentage'], 33.3)
        self.assertEqual(result['report']['notices'], ['搜索测试提示'])
        self.assertEqual(result['job_urls'], [self.url])

    def test_job_url_fetches_one_and_skips_discovery(self):
        result = self.run_flow(replace(self.inputs, mode='job-url', job_url=self.url))
        self.source.search.assert_not_called()
        self.source.fetch_job.assert_called_once_with(self.url)
        self.assertEqual(result['report']['jd_count'], 1)
        self.assertIn('job_check', result['report'])
        self.assertEqual(result['report']['target'], self.job.title)

    def test_jobs_file_loads_locally_without_search_or_fetch(self):
        result = self.run_flow(replace(self.inputs, mode='jobs-file', jobs_file=self.jobs_file))
        self.assertEqual(self.source.mock_calls, [])
        self.model.assert_called_once()
        self.assertEqual(result['report']['mode'], '导入 JD 文本')
        self.assertEqual(result['report']['notices'], ['期望 10 条，实际纳入 1 条。'])

    def test_fixes_invalid_json_on_the_conditional_edge(self):
        payloads = []

        def respond(messages):
            payloads.append(list(messages))
            return '乱码' if len(payloads) == 1 else demo_analysis_json()

        result = self.run_flow(provider=respond)
        self.assertEqual(result['task_status'], 'completed')
        self.assertEqual((result['model_call_count'], result['retry_count']), (2, 1))
        self.assertIn('Invalid JSON', payloads[1][-1]['content'])
        self.assertEqual(result['report']['model_attempts'], 2)

    def test_fixes_business_evidence_failure(self):
        bad = json.loads(demo_analysis_json())
        bad['skills'][0].update(resume_evidence=None, resume_evidence_id=999)
        provider = Mock(side_effect=[json.dumps(bad), demo_analysis_json()])
        result = self.run_flow(provider=provider)
        self.assertEqual(result['task_status'], 'completed')
        self.assertIn('resume_evidence_id', result['validation_errors'][0])
        self.assertEqual(provider.call_count, 2)

    def test_consecutive_failures_stop_at_three_and_return_no_report(self):
        provider = Mock(return_value='无效')
        result = self.run_flow(provider=provider)
        self.assertEqual(provider.call_count, 3)
        self.assertEqual((result['task_status'], result['retry_count'], result['model_call_count']), ('failed', 2, 3))
        self.assertEqual(len(result['validation_errors']), 3)
        self.assertIn('3 次', result['error_message'])
        self.assertNotIn('report', result)

    def test_authentication_and_network_errors_do_not_trigger_correction(self):
        for error in (RuntimeError('DeepSeek 模型请求失败：AuthenticationError 401。'),
                      OSError('连接超时')):
            with self.subTest(error=str(error)):
                provider = Mock(side_effect=error)
                result = self.run_flow(provider=provider)
                provider.assert_called_once()
                self.assertEqual(result['task_status'], 'failed')
                self.assertIn(str(error), result['error_message'])
                self.assertEqual(result['validation_errors'], [])

    def test_bad_file_stops_before_model(self):
        self.jobs_file.write_text('{}', encoding='utf-8')
        result = self.run_flow(replace(self.inputs, mode='jobs-file', jobs_file=self.jobs_file))
        self.assertEqual(result['task_status'], 'failed')
        self.assertIn('JSON 数组', result['error_message'])
        self.model.assert_not_called()
        self.assertEqual(self.source.mock_calls, [])

    def test_candidate_profile_stays_out_of_model_prompt(self):
        profile = CandidateProfile(graduation_year=2088)
        self.run_flow(replace(self.inputs, candidate_profile=profile))
        self.assertNotIn('2088', self.model.call_args.args[0][1]['content'])

    def test_compare_resumes_uses_the_same_rubric_within_shared_budget(self):
        revised = '熟练 Python。'
        comparison = json.dumps({'assessments': [
            {'skill_id': 1, 'status': 'matched', 'resume_evidence': '熟练 Python'},
            {'skill_id': 2, 'status': 'missing'}, {'skill_id': 3, 'status': 'missing'},
        ]})
        provider = Mock(side_effect=[demo_analysis_json(), '乱码', comparison])
        result = self.run_flow(replace(self.inputs, revised_resume=revised), provider)
        self.assertEqual((result['task_status'], result['model_call_count'], result['retry_count']), ('completed', 3, 1))
        self.assertEqual(result['report']['model_attempts'], 1)
        self.assertEqual(result['report']['comparison']['model_attempts'], 2)
        self.assertEqual(result['report']['comparison']['rubric_count'], 3)
        self.assertIn('rubric', json.loads(provider.call_args.args[0][1]['content']))

    def test_exhausted_budget_does_not_start_a_fourth_call_for_comparison(self):
        provider = Mock(side_effect=['bad', 'bad again', demo_analysis_json()])
        result = self.run_flow(replace(self.inputs, revised_resume='熟练 Python。'), provider)
        self.assertEqual(provider.call_count, 3)
        self.assertEqual(result['task_status'], 'failed')
        self.assertIn('总预算', result['error_message'])
        self.assertNotIn('report', result)

    def test_legacy_offline_cli_and_web_do_not_depend_on_the_graph(self):
        args = ['agent.py', '--offline', '--out-dir', str(self.inputs.output_path)]
        with patch.object(sys, 'argv', args), patch(
            'app.agent.graph.open_workflow', side_effect=AssertionError('legacy entry should not call graph'),
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(main(), 0)
            result = create_app().test_client().get('/api/demo')
        self.assertEqual(result.status_code, 200)
        self.assertIn('job_check', result.get_json()['report'])

    def test_cli_failure_has_no_business_record_or_report(self):
        args = ['agent.py', '--jobs-file', str(self.jobs_file), '--out-dir', str(self.inputs.output_path)]
        provider = Mock(return_value='无效')
        errors = io.StringIO()
        with (
            patch.object(sys, 'argv', args), patch('agent.read_api_key', return_value='mock'),
            patch('agent.model_request', return_value=provider), redirect_stderr(errors),
        ):
            self.assertEqual(main(), 1)
        self.assertEqual(provider.call_count, 3)
        self.assertIn('3 次输出都未通过校验', errors.getvalue())
        self.assertFalse((self.inputs.output_path / 'career_analysis.sqlite3').exists())
        self.assertFalse((self.inputs.output_path / 'report.json').exists())
