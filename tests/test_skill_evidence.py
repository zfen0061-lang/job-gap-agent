import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from agent import Skill, analyze, demo_analysis_json, jd_text, main, my_resume, score_skills
from app.agent.graph import open_workflow
from app.agent.state import JobGapInput
from jd_sources import Job
from skill_evidence import assess_skill_evidence, validate_skill_claim
from web_app import create_app


class SkillEvidenceTests(unittest.TestCase):
    def test_skills_section_declaration_stays_distinct_from_project_practice(self):
        result = assess_skill_evidence('Python', '专业技能\nPython、SQL\n项目经历\n参与会议记录。')
        self.assertEqual(result.state, 'declared')
        self.assertTrue(result.report()['needs_confirmation'])
        self.assertNotEqual(result.state, 'demonstrated')

    def test_project_action_proves_python_sql_and_langgraph_practice(self):
        cases = (
            ('Python', '使用 Python 开发 Ocean Conquest 游戏。'),
            ('SQL', '使用 SQL 完成数据库查询与数据分析。'),
            ('LangGraph', '使用 LangGraph 构建 Agent 工作流。'),
            ('RAG', '实现过带引用的 RAG 问答。'),
        )
        for skill, quote in cases:
            with self.subTest(skill=skill):
                result = assess_skill_evidence(skill, f'项目经历\n{quote}')
                self.assertEqual(result.state, 'demonstrated')
                self.assertEqual(quote.rstrip('。'), result.quote)

    def test_meeting_notes_are_not_python_evidence(self):
        notes = '参与会议记录和普通文档整理。'
        self.assertEqual(assess_skill_evidence('Python', notes).state, 'absent')
        with self.assertRaisesRegex(ValueError, 'resume_evidence'):
            validate_skill_claim('Python', '要求熟练 Python', notes, notes, 'matched')

    def test_unrelated_occurrence_is_not_demonstrated_and_cannot_be_used_as_evidence(self):
        for quote in ('会议中提到 Python，使用 Java 开发游戏。',
                      '使用 Python 作为会议示例并开发 Java 游戏。',
                      '团队使用 Python 开发应用，我负责协调。'):
            with self.subTest(quote=quote):
                self.assertEqual(assess_skill_evidence('Python', quote).state, 'related')
                with self.assertRaisesRegex(ValueError, 'resume_evidence'):
                    validate_skill_claim('Python', 'Python', quote, quote, 'matched')

    def test_absent_uses_word_boundaries(self):
        for text in ('没有相关技能或经历。', '维护 Pythonic 命名规范。'):
            with self.subTest(text=text):
                self.assertEqual(assess_skill_evidence('Python', text).state, 'absent')

    def test_related_experience_maps_to_partial_without_proving_the_tool(self):
        quote = '使用 Java 编写自动化脚本。'
        evidence = assess_skill_evidence('Python', quote)
        self.assertEqual((evidence.state, evidence.reason), ('related', 'adjacent_practice'))
        validate_skill_claim('Python', '要求熟练 Python', quote, quote, 'partial')
        with self.assertRaisesRegex(ValueError, 'resume_evidence'):
            validate_skill_claim('Python', '要求熟练 Python', quote, quote, 'matched')

    def test_reviewing_a_technical_project_is_related_but_tutorial_reading_is_only_a_mention(self):
        quote = '参与 Python 项目服务的代码评审。'
        evidence = assess_skill_evidence('Python', quote)
        self.assertEqual(evidence.reason, 'technical_context')
        self.assertTrue(evidence.report()['needs_confirmation'])
        validate_skill_claim('Python', '熟悉 Python', quote, quote, 'partial')
        for tutorial in ('阅读 Python 开发游戏教程。', '- 阅读 Python 开发游戏教程。'):
            with self.subTest(tutorial=tutorial):
                self.assertEqual(assess_skill_evidence('Python', tutorial).reason, 'mention_only')
                with self.assertRaisesRegex(ValueError, 'resume_evidence'):
                    validate_skill_claim('Python', '熟悉 Python', tutorial, tutorial, 'matched')

    def test_four_states_have_explicit_legacy_mapping(self):
        cases = (
            ('技能：Python', 'declared', 'partial', True),
            ('用 Python 开发游戏。', 'demonstrated', 'matched', False),
            ('会议中提到 Python。', 'related', 'partial', True),
            ('参加沟通会议。', 'absent', 'missing', False),
        )
        for resume, state, legacy, pending in cases:
            with self.subTest(state=state):
                evidence = assess_skill_evidence('Python', resume).report()
                self.assertEqual((evidence['status'], evidence['suggested_status'], evidence['needs_confirmation']),
                                 (state, legacy, pending))

    def test_declared_is_not_promoted_for_explicit_practice_requirement(self):
        resume = '核心技能：熟悉 Python。'
        validate_skill_claim('Python', '要求熟悉 Python', resume, '熟悉 Python', 'matched')
        with self.assertRaisesRegex(ValueError, '仅有简历自述'):
            validate_skill_claim('Python', '具有 Python 开发经验', resume, '熟悉 Python', 'matched')
        validate_skill_claim('Python', '具有 Python 开发经验', resume, '熟悉 Python', 'partial')

    def test_unrelated_citation_is_not_rescued_by_a_different_project(self):
        resume = '会议记录写到 Python。\n使用 Python 开发游戏。'
        self.assertEqual(assess_skill_evidence('Python', resume).state, 'demonstrated')
        with self.assertRaisesRegex(ValueError, 'resume_evidence'):
            validate_skill_claim('Python', '熟悉 Python', resume, '会议记录写到 Python', 'matched')

    def test_citation_must_contain_key_skill_in_jd(self):
        with self.assertRaisesRegex(ValueError, 'JD 依据'):
            validate_skill_claim('Python', '岗位要求编写文档', '使用 Python 开发游戏', '使用 Python 开发游戏', 'matched')

    def test_analyze_corrects_an_unrelated_resume_quote(self):
        resume = '参与会议记录。'
        incorrect = json.loads(demo_analysis_json())
        incorrect['skills'][0]['resume_evidence'] = resume
        fixed = json.loads(demo_analysis_json())
        fixed['skills'][0].update(status='missing', resume_evidence=None)
        provider = Mock(side_effect=[json.dumps(incorrect), json.dumps(fixed)])
        draft, attempts = analyze([Job('模拟岗位', jd_text)], resume, provider)
        self.assertEqual((draft.skills[0].status, attempts), ('missing', 2))
        self.assertIn('resume_evidence', provider.call_args.args[0][-1]['content'])

    def test_score_skills_keeps_old_shape_and_weights(self):
        entries = [
            Skill(job_id=1, name='Python', priority='required', status='matched'),
            Skill(job_id=1, name='SQL', priority='preferred', status='partial'),
            Skill(job_id=2, name='RAG', priority='required', status='missing'),
        ]
        score, by_job = score_skills(entries)
        self.assertEqual(score, 41.7)
        self.assertAlmostEqual(by_job[1], 100 * 2.5 / 3)
        self.assertEqual(by_job[2], 0)

    def test_cli_web_and_graph_keep_old_status_and_add_evidence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(sys, 'argv', ['agent.py', '--offline', '--out-dir', str(root)]), redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            cli = json.loads((root / 'report.json').read_text(encoding='utf-8'))
            web = create_app().test_client().get('/api/demo').get_json()['report']
            inputs = JobGapInput('target', my_resume, 'AI Agent', root, root / 'history.sqlite3')
            source = Mock()
            source.search.return_value = [Job('测试岗位', jd_text)], []
            with open_workflow() as workflow:
                graph = workflow.run(inputs, source, Mock(return_value=demo_analysis_json()), thread_id='compat')['report']
        for report in (cli, web, graph):
            with self.subTest(mode=report['mode']):
                python = report['skills'][0]
                self.assertEqual(python['status'], 'matched')
                self.assertEqual(python['skill_evidence']['status'], 'declared')
                self.assertEqual(report['match_percentage'], 33.3)
