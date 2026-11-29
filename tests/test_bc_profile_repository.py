import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.resume_profile.models import BulkFacts, FactUpdate
from app.resume_profile.repository import ProfileConflict, ProfileNotFound, ProfileRepository, REVISION_SCHEMA, SCHEMA


def bundle(name, *items, source_format='md'):
    return {
        'filename': name, 'format': source_format, 'digest': name,
        'metadata': {'commit_sha': 'a' * 40} if source_format == 'github' else {},
        'facts': [
            {'category': 'project', 'experience': '告警工具', 'text': item,
             'source_quote': item, 'source_line': index, 'locator': f'原文 {index}',
             'status': 'repository_backed' if source_format == 'github' else 'source_backed'}
            for index, item in enumerate(items, 1)
        ],
    }


class MultiSourceRepositoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / 'archive.sqlite3'
        self.repo = ProfileRepository(self.db)

    def stage(self, filename, *items, source_format='md', draft=None, size=0):
        if draft is None:
            draft = self.repo.create_draft()['draft_id']
        result = self.repo.add_draft_source(draft, bundle(filename, *items, source_format=source_format), size)
        candidates = result['sources'][-1]['facts']
        return draft, [fact['candidate_id'] for fact in candidates]

    def approve(self, filename, *items, **selection):
        draft, candidates = self.stage(filename, *items)
        return self.repo.apply_draft(draft, [{'candidate_id': cid, **selection} for cid in candidates])

    def test_migrate_a_plus_preserves_fact_source_and_historical_ids(self):
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.executescript(SCHEMA + REVISION_SCHEMA)
            connection.execute("INSERT INTO profile_sources VALUES (11, '旧版.pdf', 'pdf', 'legacy', 'old')")
            connection.execute(
                """INSERT INTO profile_facts VALUES (42, 11, 'skill', '', '已核对的技能', 'user_confirmed',
                   3, '原来写法', 'old', 'new', 2)"""
            )
            connection.execute(
                """INSERT INTO profile_fact_revisions VALUES (42, 1, 'skill', '', '原来写法', 'source_backed', 'old')"""
            )
        before = self.repo.snapshot(with_history=True)
        self.assertEqual(self.repo.fact_evidence(42)[0]['source_quote'], '原来写法')
        self.repo.create_draft()
        self.assertEqual(self.repo.snapshot(with_history=True), before)
        self.assertEqual(self.repo.fact_evidence(42)[0]['source_id'], 11)
        self.assertEqual(self.repo.confirmed_facts()[0]['fact_id'], 42)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 1)

    def test_draft_only_persists_selected_material_idempotently_and_accepts_same_project_per_source(self):
        draft, first = self.stage('一份.md', '负责告警归并。', '验证了错误恢复。', '用户不需要保存。')
        _, second = self.stage('另一份.docx', '本人维护计数器。', source_format='docx', draft=draft)
        self.assertEqual(self.repo.list_drafts()[0]['draft_id'], draft)
        self.assertEqual(self.repo.snapshot()['facts'], [])
        selections = [
            {'candidate_id': first[0], 'project_name': '告警工具'},
            {'candidate_id': first[1], 'project_name': '告警工具', 'text': '验证错误恢复流程。'},
            {'candidate_id': second[0], 'project_name': '告警工具', 'confirm': False},
        ]
        applied = self.repo.apply_draft(draft, selections)
        self.assertEqual(self.repo.apply_draft(draft, selections), applied)
        self.assertEqual(self.repo.list_drafts(), [])
        projects = self.repo.project_workspace()['projects']
        self.assertEqual([len(project['fact_ids']) for project in projects], [2, 1])
        facts = self.repo.snapshot()['facts']
        self.assertEqual([row['text'] for row in facts], ['负责告警归并。', '验证错误恢复流程。', '本人维护计数器。'])
        self.assertEqual([row['text'] for row in self.repo.confirmed_facts()], ['负责告警归并。', '验证错误恢复流程。'])
        self.assertEqual(self.repo.fact_evidence(facts[1]['fact_id'])[0]['source_quote'], '验证了错误恢复。')
        self.assertEqual({row['format'] for row in self.repo.snapshot()['sources']}, {'md', 'docx'})

    def test_cross_document_project_and_evidence_survive_primary_source_removal(self):
        first = self.approve('项目原文.md', '负责部署流程。', project_name='部署服务')
        fact_id, = first['fact_ids']
        project, = self.repo.project_workspace()['projects']
        second = self.approve(
            '实习总结.md', '负责部署流程。', project_id=project['project_id'], attach_fact_id=fact_id,
        )
        self.assertEqual(second['facts_added'], 0)
        self.assertEqual(len(self.repo.fact_evidence(fact_id)), 2)
        self.assertEqual(len(self.repo.project_workspace()['projects'][0]['source_ids']), 2)
        self.repo.delete_source(first['source_ids'][0])
        restored, = self.repo.confirmed_facts()
        self.assertEqual((restored['fact_id'], restored['source_id']), (fact_id, second['source_ids'][0]))
        remaining, = self.repo.fact_evidence(fact_id)
        self.assertEqual(remaining['source_filename'], '实习总结.md')

    def test_reviewing_same_source_again_preserves_existing_project_and_fact_ids(self):
        first = self.approve('项目.md', '负责告警归并。', project_name='告警工具')
        second = self.approve('项目.md', '负责告警归并。', project_name='告警工具')
        self.assertEqual(second['fact_ids'], first['fact_ids'])
        self.assertEqual(second['source_ids'], first['source_ids'])
        self.assertEqual((second['facts_added'], second['evidence_added']), (0, 0))
        self.assertEqual(len(self.repo.project_workspace()['projects']), 1)

    def test_review_suggests_renamed_project_from_confirmed_source_title(self):
        self.approve('项目.md', '负责告警归并。', project_name='告警工具')
        project, = self.repo.project_workspace()['projects']
        self.repo.project_change('rename', project_id=project['project_id'], title='告警与监控',
                                 revision=project['revision'])
        draft, candidates = self.stage('补充.md', '构建告警归并模块。')
        candidate = self.repo.draft(draft)['sources'][0]['facts'][0]
        self.assertEqual(candidate['suggested_project_ids'], [project['project_id']])
        self.assertEqual(candidate['candidate_id'], candidates[0])

    def test_repository_evidence_cannot_enter_personal_matching_or_be_legacy_confirmed(self):
        draft, candidates = self.stage('github-repo', '仓库提供 Python API。', source_format='github')
        row = {'candidate_id': candidates[0]}
        with self.assertRaises(ValueError):
            self.repo.apply_draft(draft, [{**row, 'text': '我负责 Python API。'}])
        result = self.repo.apply_draft(draft, [row])
        fid, = result['fact_ids']
        self.assertEqual(self.repo.snapshot()['facts'][0]['status'], 'repository_backed')
        self.assertEqual(self.repo.confirmed_facts(), [])
        self.assertEqual(self.repo.fact_evidence(fid)[0]['metadata']['commit_sha'], 'a' * 40)
        with self.assertRaises(ValueError):
            self.repo.update_fact(fid, FactUpdate(revision=1))
        with self.assertRaises(ValueError):
            self.repo.bulk_facts(BulkFacts(action='confirm', facts=[{'fact_id': fid, 'revision': 1}]))

    def test_source_replacement_downgrades_when_only_repository_evidence_remains(self):
        first = self.approve('项目原文.md', '仓库提供 Python API。')
        fid = first['fact_ids'][0]
        draft, selected = self.stage('github-repo', '仓库提供 Python API。', source_format='github')
        self.repo.apply_draft(draft, [{'candidate_id': selected[0], 'attach_fact_id': fid}])
        self.assertEqual(len(self.repo.confirmed_facts()), 1)
        self.repo.delete_source(first['source_ids'][0])
        self.assertEqual(self.repo.confirmed_facts(), [])
        self.assertEqual(self.repo.snapshot()['facts'][0]['status'], 'repository_backed')

    def test_project_split_move_merge_undo_preserves_fact_ids_and_source(self):
        result = self.approve('项目.md', '负责部署。', '负责监控。', project_name='服务')
        original = self.repo.project_workspace()['projects'][0]
        before = self.repo.snapshot()
        workspace = self.repo.project_change('split', project_id=original['project_id'], title='监控',
                                             revision=original['revision'], fact_ids=[result['fact_ids'][1]])
        split_event = workspace['histories'][0]['event_id']
        remaining, new = workspace['projects']
        with self.assertRaises(ProfileConflict):
            self.repo.project_change('rename', project_id=original['project_id'], title='冲突', revision=original['revision'])
        moved = self.repo.project_change('move', project_id=remaining['project_id'], target_project_id=new['project_id'],
                                         revision=remaining['revision'], fact_ids=[result['fact_ids'][0]])
        with self.assertRaises(ProfileConflict):
            self.repo.project_change('undo', event_id=split_event)
        workspace = self.repo.project_change('undo', event_id=moved['histories'][0]['event_id'])
        remaining, new = workspace['projects']
        merged = self.repo.project_change('merge', project_id=new['project_id'], target_project_id=remaining['project_id'],
                                          revision=new['revision'])
        self.assertEqual(len(merged['projects']), 1)
        self.repo.project_change('undo', event_id=merged['histories'][0]['event_id'])
        restored = self.repo.project_change('undo', event_id=split_event)
        self.assertEqual(restored['projects'][0]['fact_ids'], result['fact_ids'])
        self.assertEqual(self.repo.snapshot(), before)

    def test_only_one_follow_up_and_skip_then_confirmed_answer_advances(self):
        self.approve('项目.md', '使用 Python。', project_name='服务')
        pid = self.repo.project_workspace()['projects'][0]['project_id']
        self.assertEqual(self.repo.next_question(pid)['key'], 'contribution')
        self.repo.set_question(pid, 'contribution', 'skip')
        self.assertEqual(self.repo.next_question(pid)['key'], 'challenge')
        draft = self.repo.create_draft(pid, 'challenge')['draft_id']
        _, selected = self.stage('本人补充', '遇到重复事件。', source_format='note', draft=draft)
        self.repo.apply_draft(draft, [{'candidate_id': selected[0]}])
        self.assertEqual(self.repo.next_question(pid)['key'], 'outcome')
        self.repo.set_question(pid, 'outcome', 'skip')
        self.assertIsNone(self.repo.next_question(pid))

    def test_bulk_limits_and_bad_selection_are_atomic(self):
        draft, candidates = self.stage('早期文档.md', '负责第一部分。', size=10 * 1024 * 1024)
        self.stage('第二份.md', '负责第二部分。', draft=draft, size=10 * 1024 * 1024)
        self.stage('第三份.md', '负责第三部分。', draft=draft, size=10 * 1024 * 1024)
        with self.assertRaisesRegex(ValueError, '30 MB'):
            self.stage('第四份.md', '负责第四部分。', draft=draft, size=1)
        with self.assertRaises(ProfileNotFound):
            self.repo.apply_draft(draft, [
                {'candidate_id': candidates[0], 'project_name': '不会提交'},
                {'candidate_id': 99999},
            ])
        self.assertEqual(self.repo.snapshot()['sources'], [])
        self.assertEqual(len(self.repo.draft(draft)['sources']), 3)
        self.assertEqual(self.repo.project_workspace()['projects'], [])
        self.repo.clear()
        self.assertEqual(self.repo.list_drafts(), [])
