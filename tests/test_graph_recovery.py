import io
import json
import sqlite3
import sys
import unittest
from contextlib import closing, redirect_stdout
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from agent import demo_analysis_json, jd_text, main, my_resume, write_report_files
from app.agent.checkpoint import exclusive_thread
from app.agent.graph import open_workflow
from app.agent.state import JobGapInput
from jd_sources import Job
from storage import save_analysis


class GraphRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.checkpoint = self.root / 'workflow.sqlite3'
        self.inputs = JobGapInput('target', my_resume + '\nPRIVATE-RESUME-MARKER', 'AI Agent',
                                  self.root / 'reports', self.root / 'history.sqlite3')
        self.job = Job('测试岗位', jd_text, 'https://example.com/jobs/1234')
        self.source = Mock()
        self.source.search.return_value = [self.job], []
        self.provider = Mock(return_value=demo_analysis_json())
        self.secret = 'MOCK-PRIVATE-API-KEY'

    def run_workflow(self, **kwargs):
        thread = kwargs.pop('thread_id', 'recovery')
        inputs = kwargs.pop('inputs', self.inputs)
        with open_workflow(self.checkpoint, business_db=inputs.business_db) as workflow:
            return workflow.run(inputs, self.source, self.provider, thread_id=thread,
                                secrets=(self.secret,), **kwargs)

    def test_checkpoint_resumes_after_model_without_reexecuting_nodes(self):
        write_snapshot = Mock()
        paused = self.run_workflow(interrupt_after=['jd_analysis'], on_jobs=write_snapshot)
        self.assertEqual((paused['task_status'], paused['model_call_count']), ('paused', 1))
        self.assertTrue(self.checkpoint.is_file())
        self.assertNotIn(b'PRIVATE-RESUME-MARKER', self.checkpoint.read_bytes())
        self.assertNotIn(self.secret.encode(), self.checkpoint.read_bytes())
        resumed = self.run_workflow(resume=True, on_jobs=write_snapshot)
        self.assertEqual((resumed['task_status'], resumed['model_call_count']), ('completed', 1))
        self.provider.assert_called_once()
        self.source.search.assert_called_once()
        write_snapshot.assert_called_once()
        self.assertEqual(self.run_workflow(resume=True)['report'], resumed['report'])
        self.provider.assert_called_once()

    def test_checkpoint_retains_failed_validation_and_continues_correction(self):
        self.provider.side_effect = ['乱码', demo_analysis_json()]
        paused = self.run_workflow(interrupt_after=['evidence_validation'])
        self.assertEqual(paused['task_status'], 'paused')
        self.assertEqual(len(paused['validation_errors']), 1)
        result = self.run_workflow(resume=True)
        self.assertEqual((result['task_status'], result['retry_count'], self.provider.call_count), ('completed', 1, 2))
        self.assertIn('Invalid JSON', self.provider.call_args.args[0][-1]['content'])

    def test_reflected_credential_is_rejected_and_never_saved(self):
        draft = json.loads(demo_analysis_json())
        draft['gap_analysis'][0]['deliverable'] = self.secret
        self.provider.side_effect = [json.dumps(draft), demo_analysis_json()]
        result = self.run_workflow()
        self.assertEqual((result['task_status'], result['model_call_count']), ('completed', 2))
        self.assertIn('凭据', result['validation_errors'][0])
        self.assertNotIn(self.secret.encode(), self.checkpoint.read_bytes())

    def test_threads_are_isolated_and_have_their_own_call_budgets(self):
        self.run_workflow(thread_id='alpha', interrupt_after=['jd_analysis'])
        other = self.run_workflow(thread_id='beta', inputs=replace(self.inputs, target='测试开发'))
        self.assertEqual(other['report']['target'], '测试开发')
        resumed = self.run_workflow(thread_id='alpha', resume=True)
        self.assertEqual(resumed['report']['target'], 'AI Agent')
        self.assertEqual(self.provider.call_count, 2)
        self.assertEqual(self.source.search.call_count, 2)

    def test_resume_rejects_changed_input_and_unknown_thread(self):
        self.run_workflow(interrupt_after=['jd_analysis'])
        with self.assertRaisesRegex(ValueError, '输入内容与原任务不一致'):
            self.run_workflow(resume=True, inputs=replace(self.inputs, resume_text='另一个用户的简历'))
        with self.assertRaisesRegex(ValueError, '没有可恢复'):
            self.run_workflow(resume=True, thread_id='unknown')
        with self.assertRaisesRegex(ValueError, '已存在'):
            self.run_workflow()
        self.provider.assert_called_once()

    def test_uncertain_operation_is_not_replayed(self):
        action = Mock(side_effect=KeyboardInterrupt())
        with open_workflow(self.checkpoint) as workflow, self.assertRaises(KeyboardInterrupt):
            workflow.journal.once('thread', 'model-1', action)
        with open_workflow(self.checkpoint) as workflow, self.assertRaisesRegex(RuntimeError, '结果未知'):
            workflow.journal.once('thread', 'model-1', action)
        action.assert_called_once()

    def test_thread_lock_rejects_concurrent_run_without_blocking_other_threads(self):
        with exclusive_thread(self.checkpoint, 'locked'):
            with self.assertRaisesRegex(RuntimeError, 'thread_id 已被'):
                self.run_workflow(thread_id='locked')
            other = self.run_workflow(thread_id='independent')
        self.assertEqual(other['task_status'], 'completed')
        self.provider.assert_called_once()

    def test_completed_cli_resume_reads_the_same_report_and_never_republishes(self):
        jobs_file = self.root / 'jobs.json'
        jobs_file.write_text(json.dumps([{'title': self.job.title, 'text': jd_text, 'url': self.job.url}]), encoding='utf-8')
        resume = self.root / 'resume.txt'
        resume.write_text(my_resume, encoding='utf-8')
        revised = self.root / 'revised.txt'
        revised.write_text('熟练 Python。', encoding='utf-8')
        self.provider.side_effect = [demo_analysis_json(), json.dumps({'assessments': [
            {'skill_id': 1, 'status': 'matched', 'resume_evidence': '熟练 Python'},
            {'skill_id': 2, 'status': 'missing'}, {'skill_id': 3, 'status': 'missing'},
        ]})]
        args = ['agent.py', '--jobs-file', str(jobs_file), '--resume', str(resume),
                '--compare-resume', str(revised), '--thread-id', 'cli-thread',
                '--checkpoint-db', str(self.checkpoint), '--out-dir', str(self.inputs.output_path),
                '--db', str(self.inputs.business_db)]
        with patch('agent.read_api_key', return_value=self.secret), patch(
            'agent.model_request', return_value=self.provider,
        ), patch('agent.save_analysis', wraps=save_analysis) as save, patch(
            'agent.write_report_files', wraps=write_report_files,
        ) as export, redirect_stdout(io.StringIO()):
            with patch.object(sys, 'argv', args):
                self.assertEqual(main(), 0)
            with patch.object(sys, 'argv', [*args, '--resume-workflow']):
                self.assertEqual(main(), 0)
        with closing(sqlite3.connect(self.inputs.business_db)) as connection:
            self.assertEqual(connection.execute('SELECT count(*) FROM career_analysis').fetchone()[0], 1)
        self.assertEqual(self.provider.call_count, 2)
        save.assert_called_once()
        export.assert_called_once()

    def test_checkpoint_cannot_be_the_business_database(self):
        with self.assertRaisesRegex(ValueError, '必须独立'):
            with open_workflow(self.inputs.business_db, business_db=self.inputs.business_db):
                self.fail('must reject before opening the business database')
        self.assertFalse(self.inputs.business_db.exists())
