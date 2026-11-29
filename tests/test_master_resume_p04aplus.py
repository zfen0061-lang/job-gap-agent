import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.resume_profile.repository import SCHEMA
from web_app import create_app


HEADER = {'X-Profile-Request': '1'}
PROJECT = (
    '教育经历\n示例大学 本科\n项目经历\n告警工具 | 个人项目\n'
    '个人贡献：负责告警归并。\n工程难点：重复事件乱序。\n项目成果：待补充。\n'
    '第二个工具 | 个人项目\n使用 Python 处理日志。\n'
)


class MasterResumeWorkspaceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'profile.sqlite3'
        self.client = create_app({'MASTER_RESUME_DB': self.path, 'TESTING': True}).test_client()

    def upload(self, text=PROJECT, filename='sample.txt'):
        result = self.client.post('/api/profile/import', headers=HEADER,
                                  data={'resume': (io.BytesIO(text.encode()), filename)})
        self.assertEqual(result.status_code, 201)
        return result.get_json()['source_id']

    def snapshot(self, workspace=False):
        path = '/api/profile?view=workspace' if workspace else '/api/profile'
        return self.client.get(path, headers=HEADER).get_json()

    def batch(self, action, facts, **kwargs):
        return self.client.post('/api/profile/facts/batch', headers=HEADER, json={
            'action': action,
            'facts': [{field: fact[field] for field in ('fact_id', 'revision')} for fact in facts],
            **kwargs,
        })

    def history(self, fact_id):
        return self.client.get(f'/api/profile/facts/{fact_id}/history', headers=HEADER)

    def revise(self, fact, **kwargs):
        return self.client.patch(f'/api/profile/facts/{fact["fact_id"]}', headers=HEADER,
                                 json={'revision': fact['revision'], **kwargs})

    def test_named_projects_group_only_within_source_and_retain_every_fact(self):
        first = self.upload()
        second = self.upload('项目经历\n项目名称：告警工具\n上线后覆盖两种事件。', 'source-two.txt')
        plain = self.snapshot()
        view = self.snapshot(workspace=True)
        self.assertEqual(plain, {key: value for key, value in view.items() if key != 'projects'})
        self.assertEqual([(card['title'], card['source_id']) for card in view['projects']],
                         [('告警工具', first), ('第二个工具', first), ('告警工具', second)])
        grouped = [fact_id for card in view['projects'] for fact_id in card['fact_ids']]
        self.assertCountEqual(grouped, [fact['fact_id'] for fact in plain['facts'] if fact['category'] == 'project'])
        self.assertEqual(view['projects'][0]['missing_details'], ['outcome'])
        self.assertEqual(view['projects'][1]['missing_details'], ['contribution', 'challenge', 'outcome'])
        self.assertEqual(view['projects'][2]['missing_details'], ['contribution', 'challenge'])
        self.assertTrue(all(fact['status'] == 'source_backed' for fact in plain['facts']))

    def test_unnamed_fact_remains_visible_without_guessing_project(self):
        self.upload('项目经历\n使用 Python。\n项目名称：日志工具\n编写解析器。')
        view = self.snapshot(workspace=True)
        inferred = view['facts'][0]
        named, = view['projects']
        self.assertEqual(inferred['experience'], '')
        self.assertNotIn(inferred['fact_id'], named['fact_ids'])
        self.assertEqual(named['missing_details'], ['contribution', 'challenge', 'outcome'])

    def test_questions_and_placeholder_text_do_not_count_as_project_detail(self):
        self.upload('项目经历\n项目名称：示例工具\n个人职责：负责接口吗？\n工程难点：-\n项目成果：没有记录。')
        project, = self.snapshot(workspace=True)['projects']
        self.assertEqual(project['missing_details'], ['contribution', 'challenge', 'outcome'])

    def test_batch_confirmation_preserves_sources_and_skips_already_confirmed(self):
        self.upload()
        selected = self.snapshot()['facts'][:2]
        existing = self.revise(selected[1]).get_json()['fact']
        response = self.batch('confirm', [selected[0], existing])
        self.assertEqual(response.get_json(), {'changed': 1})
        current = self.snapshot()['facts'][:2]
        self.assertEqual([fact['revision'] for fact in current], [2, 2])
        self.assertEqual([fact['status'] for fact in current], ['user_confirmed'] * 2)
        self.assertEqual([fact['source_quote'] for fact in current], [fact['source_quote'] for fact in selected])

    def test_stale_or_duplicate_batch_leaves_entire_selection_unchanged(self):
        self.upload()
        first, second = self.snapshot()['facts'][:2]
        self.assertEqual(self.revise(second, text='同时编辑的事实').status_code, 200)
        before = self.snapshot()
        self.assertEqual(self.batch('confirm', [first, second]).status_code, 409)
        self.assertEqual(self.batch('delete', [first, second], confirm='delete-selected-facts').status_code, 409)
        self.assertEqual(self.batch('confirm', [first, first]).status_code, 400)
        self.assertEqual(self.batch('confirm', [first, {'fact_id': 10000, 'revision': 1}]).status_code, 404)
        self.assertEqual(self.snapshot(), before)

    def test_batch_delete_requires_explicit_confirmation_and_cascades_history(self):
        self.upload()
        first, second, keep = self.snapshot()['facts'][:3]
        edited = self.revise(first, text='需要删除的修改').get_json()['fact']
        self.assertEqual(self.batch('delete', [edited, second]).status_code, 400)
        result = self.batch('delete', [edited, second], confirm='delete-selected-facts')
        self.assertEqual(result.get_json(), {'changed': 2})
        remaining = self.snapshot()['facts']
        self.assertIn(keep, remaining)
        self.assertFalse({first['fact_id'], second['fact_id']} & {fact['fact_id'] for fact in remaining})
        self.assertEqual(self.history(first['fact_id']).status_code, 404)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute('SELECT COUNT(*) FROM profile_fact_revisions').fetchone()[0], 0)

    def test_source_and_archive_deletion_also_cascade_history(self):
        first = self.upload()
        second = self.upload('技能\n熟悉 Python。', 'other.txt')
        for source_id in (first, second):
            fact = next(item for item in self.snapshot()['facts'] if item['source_id'] == source_id)
            self.assertEqual(self.revise(fact).status_code, 200)
        self.assertEqual(self.client.delete(f'/api/profile/sources/{first}', headers=HEADER).status_code, 204)
        self.assertEqual(len(self.client.get('/api/profile/export', headers=HEADER).get_json()['revisions']), 1)
        self.assertEqual(self.client.delete('/api/profile', headers=HEADER, json={'confirm': 'delete-profile'}).status_code, 204)
        self.assertEqual(self.client.get('/api/profile/export', headers=HEADER).get_json()['revisions'], [])

    def test_legacy_db_lazily_starts_history_without_inventing_versions(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.executescript(SCHEMA)
            source = connection.execute(
                "INSERT INTO profile_sources(filename, format, digest, created_at) VALUES ('old.txt','txt','old','2026')"
            ).lastrowid
            fact_id = connection.execute(
                """INSERT INTO profile_facts(source_id, category, experience, text, status, source_line, source_quote,
                   created_at, updated_at, revision)
                   VALUES (?, 'skill', '', '旧档案当前内容', 'user_confirmed', 1, '原文', '2026', '2026', 3)""",
                (source,),
            ).lastrowid
        self.assertEqual(self.history(fact_id).get_json(), {'revisions': []})
        fact = self.snapshot()['facts'][0]
        self.assertEqual(self.revise(fact, text='新的确认版本').status_code, 200)
        history, = self.history(fact_id).get_json()['revisions']
        self.assertEqual((history['revision'], history['text']), (3, '旧档案当前内容'))
        self.assertEqual(self.snapshot()['facts'][0]['source_quote'], '原文')

    def test_export_includes_original_sources_statuses_and_revision_history_offline(self):
        self.upload()
        fact = self.snapshot()['facts'][0]
        updated = self.revise(fact, text='修订后学历内容').get_json()['fact']
        current = self.revise(updated, text='再次确认的学历').get_json()['fact']
        path = '/api/profile/export'
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.get(path + '?format=zip', headers=HEADER).status_code, 400)
        with patch('web_app.required_key', side_effect=AssertionError('Export must stay offline')):
            result = self.client.get(path + '?format=json', headers=HEADER)
            printable = self.client.get(path + '?format=txt', headers=HEADER)
        self.assertEqual(result.headers['Cache-Control'], 'no-store')
        self.assertIn('attachment; filename="career-profile.json"', result.headers['Content-Disposition'])
        payload = result.get_json()
        self.assertEqual(payload['format_version'], 1)
        self.assertIn(current, payload['facts'])
        self.assertEqual([row['revision'] for row in payload['revisions']], [1, 2])
        self.assertEqual(payload['sources'][0]['filename'], 'sample.txt')
        self.assertIn('再次确认的学历', printable.get_data(as_text=True))
        self.assertIn(fact['source_quote'], printable.get_data(as_text=True))
        self.assertIn('历史修订 2', printable.get_data(as_text=True))
