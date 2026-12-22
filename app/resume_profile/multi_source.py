import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from unicodedata import normalize

from .models import FactUpdate, reject_secret
from .workspace import COMPLETENESS_PATTERNS, detects_detail


BC_SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS profile_source_details (
        source_id INTEGER PRIMARY KEY REFERENCES profile_sources(id) ON DELETE CASCADE,
        format TEXT NOT NULL CHECK (format IN ('pdf','txt','docx','md','note','github')),
        metadata TEXT NOT NULL DEFAULT '{}'
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_evidence (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fact_id INTEGER NOT NULL REFERENCES profile_facts(id) ON DELETE CASCADE,
        source_id INTEGER NOT NULL REFERENCES profile_sources(id) ON DELETE CASCADE,
        source_line INTEGER NOT NULL CHECK (source_line >= 1),
        source_quote TEXT NOT NULL,
        locator TEXT NOT NULL DEFAULT '',
        supported_text TEXT NOT NULL,
        UNIQUE (fact_id, source_id, source_line, source_quote, locator)
    )''',
    'CREATE INDEX IF NOT EXISTS profile_evidence_source ON profile_evidence(source_id, fact_id)',
    '''CREATE TABLE IF NOT EXISTS profile_projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_project_facts (
        fact_id INTEGER PRIMARY KEY REFERENCES profile_facts(id) ON DELETE CASCADE,
        project_id INTEGER NOT NULL REFERENCES profile_projects(id) ON DELETE CASCADE
    )''',
    'CREATE INDEX IF NOT EXISTS profile_project_members ON profile_project_facts(project_id, fact_id)',
    '''CREATE TABLE IF NOT EXISTS profile_project_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        operation TEXT NOT NULL,
        before_data TEXT NOT NULL,
        after_data TEXT NOT NULL,
        created_at TEXT NOT NULL,
        undone_at TEXT
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_project_questions (
        project_id INTEGER NOT NULL REFERENCES profile_projects(id) ON DELETE CASCADE,
        question TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('skipped','answered')),
        PRIMARY KEY (project_id, question)
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_import_drafts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        project_id INTEGER REFERENCES profile_projects(id) ON DELETE SET NULL,
        question TEXT,
        result TEXT,
        approval_key TEXT
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_draft_sources (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        draft_id INTEGER NOT NULL REFERENCES profile_import_drafts(id) ON DELETE CASCADE,
        filename TEXT NOT NULL,
        format TEXT NOT NULL,
        digest TEXT NOT NULL,
        metadata TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        UNIQUE(draft_id, digest)
    )''',
    '''CREATE TABLE IF NOT EXISTS profile_draft_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        draft_source_id INTEGER NOT NULL REFERENCES profile_draft_sources(id) ON DELETE CASCADE,
        payload TEXT NOT NULL
    )''',
)
BC_TABLES = {statement.split()[5] for statement in BC_SCHEMA if statement.startswith('CREATE TABLE')}
SCHEMA_VERSION = 1
MAX_BULK_FILES = 8
MAX_TOTAL_BYTES = 30 * 1024 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
SOURCE_KINDS = frozenset({'pdf', 'txt', 'docx', 'md', 'note', 'github'})
QUESTIONS = {
    'contribution': '这个项目中，你本人负责哪些模块或决策？',
    'challenge': '项目里最重要的工程难点是什么，你是怎么处理的？',
    'outcome': '项目最后有哪些可验证的成果或交付物？',
}


class ProfileNotFound(Exception):
    pass


class ProfileConflict(Exception):
    pass


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def table_exists(connection, name):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def normalized_title(title: str) -> str:
    return ' '.join(normalize('NFKC', title).casefold().split())


def migrate_sources(connection):
    version = connection.execute('PRAGMA user_version').fetchone()[0]
    if version > SCHEMA_VERSION:
        raise RuntimeError('个人档案由更新的版本创建，请使用相应版本。')
    if version == SCHEMA_VERSION:
        return
    for statement in BC_SCHEMA:
        connection.execute(statement)
    connection.execute(
        '''INSERT INTO profile_evidence (fact_id, source_id, source_line, source_quote, locator, supported_text)
           SELECT id, source_id, source_line, source_quote, '提取行 ' || source_line, text FROM profile_facts'''
    )
    connection.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')


def add_evidence(connection, fact_id, source_id, candidate):
    return connection.execute(
        '''INSERT OR IGNORE INTO profile_evidence (fact_id, source_id, source_line, source_quote, locator, supported_text)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (fact_id, source_id, candidate['source_line'], candidate['source_quote'], candidate.get('locator', ''),
         candidate['text']),
    ).rowcount


def guard_confirmation(current):
    if current['status'] in {'repository_backed', 'inferred', 'unknown'}:
        raise ValueError('此条是仓库、推断或待核实资料，请使用本人经历补充个人贡献。')


def get_project(connection, project_id, revision=None):
    row = connection.execute(
        'SELECT id, title, revision FROM profile_projects WHERE id=? AND active=1', (project_id,)
    ).fetchone()
    if row is None:
        raise ProfileNotFound('项目不存在，请刷新档案。')
    if revision is not None and row['revision'] != revision:
        raise ProfileConflict('项目已更新，请刷新档案。')
    return row


def require_title(title):
    if not isinstance(title, str) or not title.strip() or len(title) > 160:
        raise ValueError('项目名称需为 1 到 160 个字符。')
    return reject_secret(title.strip())


class MultiSourceProfile:
    def create_draft(self, project_id=None, question=None):
        with self.connect(write=True) as connection:
            if project_id is not None:
                get_project(connection, project_id)
            if question is not None and (project_id is None or question not in QUESTIONS):
                raise ValueError('追问不存在。')
            cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec='microseconds')
            connection.execute('DELETE FROM profile_import_drafts WHERE created_at < ?', (cutoff,))
            count = connection.execute('SELECT COUNT(*) FROM profile_import_drafts WHERE result IS NULL').fetchone()[0]
            if count >= 20:
                raise ValueError('待审核批次已满，请先处理已有草稿。')
            draft_id = connection.execute(
                'INSERT INTO profile_import_drafts (created_at, project_id, question) VALUES (?, ?, ?)',
                (timestamp(), project_id, question),
            ).lastrowid
            return self._draft_snapshot(connection, draft_id)

    def pending_imports(self):
        """Count unfinished imports without loading source documents into the dashboard."""
        if not self.database.exists():
            return 0
        with self.connect() as connection:
            if not table_exists(connection, 'profile_import_drafts'):
                return 0
            return connection.execute(
                'SELECT count(*) FROM profile_import_drafts d WHERE result IS NULL AND EXISTS '
                '(SELECT 1 FROM profile_draft_sources s WHERE s.draft_id=d.id)'
            ).fetchone()[0]

    def list_drafts(self):
        if not self.database.exists():
            return []
        with self.connect() as connection:
            if not table_exists(connection, 'profile_import_drafts'):
                return []
            return [
                self._draft_snapshot(connection, row[0])
                for row in connection.execute('SELECT id FROM profile_import_drafts WHERE result IS NULL ORDER BY id DESC')
            ]

    def draft(self, draft_id):
        if not self.database.exists():
            raise ProfileNotFound('导入草稿不存在。')
        with self.connect() as connection:
            if not table_exists(connection, 'profile_import_drafts'):
                raise ProfileNotFound('导入草稿不存在。')
            return self._draft_snapshot(connection, draft_id)

    @staticmethod
    def _draft_row(connection, draft_id):
        row = connection.execute('SELECT * FROM profile_import_drafts WHERE id = ?', (draft_id,)).fetchone()
        if row is None:
            raise ProfileNotFound('导入草稿不存在。')
        return row

    def _draft_snapshot(self, connection, draft_id):
        row = self._draft_row(connection, draft_id)
        projects = connection.execute(
            '''SELECT p.id, p.title AS name FROM profile_projects p WHERE p.active=1
               UNION SELECT p.id, f.experience AS name FROM profile_projects p
               JOIN profile_project_facts m ON m.project_id=p.id
               JOIN profile_facts f ON f.id=m.fact_id WHERE p.active=1 AND f.experience<>'' ORDER BY id'''
        ).fetchall()
        projects_by_name = {}
        for project in projects:
            key = normalized_title(project['name'])
            projects_by_name.setdefault(key, set()).add(project['id'])
        sources = []
        for source in connection.execute(
            'SELECT * FROM profile_draft_sources WHERE draft_id = ? ORDER BY id', (draft_id,)
        ):
            facts = []
            for fact in connection.execute(
                'SELECT id, payload FROM profile_draft_facts WHERE draft_source_id = ? ORDER BY id', (source['id'],)
            ):
                payload = json.loads(fact['payload'])
                facts.append({
                    **payload,
                    'candidate_id': fact['id'],
                    'suggested_project_ids': sorted(projects_by_name.get(normalized_title(payload['experience']), ())),
                })
            sources.append({
                'draft_source_id': source['id'], 'filename': source['filename'], 'format': source['format'],
                'metadata': json.loads(source['metadata']), 'facts': facts,
            })
        return {
            'draft_id': draft_id, 'project_id': row['project_id'], 'question': row['question'],
            'created_at': row['created_at'], 'sources': sources,
            'result': json.loads(row['result']) if row['result'] else None,
        }

    def add_draft_source(self, draft_id, bundle, size=0):
        facts = bundle['facts']
        filename, source_format, digest = bundle['filename'], bundle['format'], bundle['digest']
        if source_format not in SOURCE_KINDS or not 1 <= len(facts) <= 300 or not 0 <= size <= MAX_FILE_BYTES:
            raise ValueError('导入资料类型或大小不符合限制。')
        if not 1 <= len(filename) <= 180 or not 1 <= len(digest) <= 128:
            raise ValueError('导入资料名称或摘要不符合限制。')
        metadata = bundle.get('metadata') or {}
        serialized_facts = [json.dumps(fact, ensure_ascii=False) for fact in facts]
        reject_secret(filename)
        reject_secret(json.dumps(metadata, ensure_ascii=False))
        for serialized in serialized_facts:
            reject_secret(serialized)
        with self.connect(write=True) as connection:
            if self._draft_row(connection, draft_id)['result']:
                raise ProfileConflict('这个草稿已经完成审核。')
            if connection.execute('SELECT 1 FROM profile_draft_sources WHERE draft_id=? AND digest=?',
                                  (draft_id, digest)).fetchone():
                return self._draft_snapshot(connection, draft_id)
            count, total = connection.execute(
                'SELECT COUNT(*), COALESCE(SUM(size_bytes), 0) FROM profile_draft_sources WHERE draft_id=?',
                (draft_id,),
            ).fetchone()
            if count >= MAX_BULK_FILES or total + size > MAX_TOTAL_BYTES:
                raise ValueError('每批最多 8 份资料，合计不能超过 30 MB。')
            source_id = connection.execute(
                '''INSERT INTO profile_draft_sources (draft_id, filename, format, digest, metadata, size_bytes)
                   VALUES (?, ?, ?, ?, ?, ?)''',
                (draft_id, filename, source_format, digest, json.dumps(metadata, ensure_ascii=False), size),
            ).lastrowid
            connection.executemany(
                'INSERT INTO profile_draft_facts (draft_source_id, payload) VALUES (?, ?)',
                [(source_id, serialized) for serialized in serialized_facts],
            )
            return self._draft_snapshot(connection, draft_id)

    def delete_draft(self, draft_id):
        with self.connect(write=True) as connection:
            if not connection.execute('DELETE FROM profile_import_drafts WHERE id=?', (draft_id,)).rowcount:
                raise ProfileNotFound('导入草稿不存在。')

    def apply_draft(self, draft_id, selections):
        if not selections or len({item['candidate_id'] for item in selections}) != len(selections):
            raise ValueError('请选择要保留的条目，每条只选择一次。')
        approval_key = sha256(json.dumps(selections, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        now = timestamp()
        with self.connect(write=True) as connection:
            draft = self._draft_row(connection, draft_id)
            if draft['result']:
                if draft['approval_key'] != approval_key:
                    raise ProfileConflict('这个草稿已经完成审核。')
                return json.loads(draft['result'])
            result = {'facts_added': 0, 'evidence_added': 0, 'fact_ids': [], 'source_ids': []}
            new_projects = {}
            touched = set()
            answered = False
            for selection in selections:
                row = connection.execute(
                    '''SELECT s.*, f.payload FROM profile_draft_facts f
                       JOIN profile_draft_sources s ON f.draft_source_id = s.id
                       WHERE f.id = ? AND s.draft_id = ?''', (selection['candidate_id'], draft_id),
                ).fetchone()
                if row is None:
                    raise ProfileNotFound('候选事实不属于此导入草稿。')
                candidate = json.loads(row['payload'])
                if candidate.get('status') in {'inferred', 'unknown'}:
                    raise ValueError('请先补充原始依据，推断资料不能写入正式事实。')
                fact_patch = FactUpdate.model_validate({'revision': 1, 'text': selection.get('text')})
                text = fact_patch.text if fact_patch.text is not None else candidate['text']
                repository_backed = row['format'] == 'github' or candidate.get('status') == 'repository_backed'
                if repository_backed and text != candidate['text']:
                    raise ValueError('仓库证据只能保留原文，请另行补充本人陈述。')
                status = 'repository_backed' if repository_backed else (
                    'user_confirmed' if selection.get('confirm', True) else 'source_backed'
                )
                source_id = self._persist_source(connection, row, now)
                project_id = self._selected_project(connection, selection, draft, source_id, new_projects)
                fact_id, created = self._persist_fact(connection, selection, candidate, source_id, text, status, now)
                result['facts_added'] += created
                result['evidence_added'] += add_evidence(connection, fact_id, source_id, candidate)
                if project_id is not None and self._assign_existing_fact(connection, fact_id, project_id):
                    touched.add(project_id)
                if (
                    draft['question'] and draft['project_id'] is not None and draft['project_id'] == project_id
                    and status == 'user_confirmed' and row['format'] == 'note'
                ):
                    answered = True
                result['fact_ids'].append(fact_id)
                result['source_ids'].append(source_id)
            connection.executemany(
                'UPDATE profile_projects SET revision=revision+1 WHERE id=?', [(pid,) for pid in touched]
            )
            if answered:
                self._store_question(connection, draft['project_id'], draft['question'], 'answered')
            result['fact_ids'] = list(dict.fromkeys(result['fact_ids']))
            result['source_ids'] = list(dict.fromkeys(result['source_ids']))
            connection.execute('DELETE FROM profile_draft_sources WHERE draft_id=?', (draft_id,))
            connection.execute(
                'UPDATE profile_import_drafts SET result=?, approval_key=? WHERE id=?',
                (json.dumps(result), approval_key, draft_id),
            )
        return result

    @staticmethod
    def _selected_project(connection, selection, draft, source_id, new_projects):
        project_id, title = selection.get('project_id'), selection.get('project_name')
        if project_id is not None:
            if title:
                raise ValueError('请选择已有项目或输入一个新项目名称。')
            return get_project(connection, project_id)['id']
        if title:
            title = require_title(title)
            key = (source_id, normalized_title(title))
            if key not in new_projects:
                existing = {
                    row['id'] for row in connection.execute(
                        '''SELECT DISTINCT p.id, p.title, f.experience FROM profile_projects p
                           JOIN profile_project_facts m ON m.project_id=p.id
                           JOIN profile_facts f ON f.id=m.fact_id
                           JOIN profile_evidence e ON e.fact_id=m.fact_id
                           WHERE p.active=1 AND e.source_id=?''', (source_id,),
                    )
                    if key[1] in (normalized_title(row['title']), normalized_title(row['experience']))
                }
                if len(existing) > 1:
                    raise ProfileConflict('此来源已关联多个同名项目，请指定已有项目。')
                new_projects[key] = next(iter(existing)) if existing else connection.execute(
                    'INSERT INTO profile_projects(title) VALUES (?)', (title,),
                ).lastrowid
            return new_projects[key]
        if draft['project_id'] is not None:
            return get_project(connection, draft['project_id'])['id']
        return None

    @staticmethod
    def _persist_source(connection, source, now):
        existing = connection.execute(
            'SELECT id FROM profile_sources WHERE digest=?', (source['digest'],)
        ).fetchone()
        if existing:
            return existing['id']
        basic_format = 'pdf' if source['format'] == 'pdf' else 'txt'
        source_id = connection.execute(
            'INSERT INTO profile_sources(filename, format, digest, created_at) VALUES (?, ?, ?, ?)',
            (source['filename'], basic_format, source['digest'], now),
        ).lastrowid
        connection.execute(
            'INSERT INTO profile_source_details (source_id, format, metadata) VALUES (?, ?, ?)',
            (source_id, source['format'], source['metadata']),
        )
        return source_id

    def _persist_fact(self, connection, selection, candidate, source_id, text, status, now):
        target_id = selection.get('attach_fact_id')
        if target_id is not None:
            row = connection.execute('SELECT id, text FROM profile_facts WHERE id=?', (target_id,)).fetchone()
            if row is None:
                raise ProfileNotFound('要关联的事实不存在。')
            if normalized_title(row['text']) != normalized_title(text):
                raise ValueError('补充证据只能关联同一事实。请保留为独立条目，或在核对原文后编辑描述。')
            return row['id'], 0
        row = connection.execute(
            '''SELECT id, status, text, category, experience FROM profile_facts WHERE source_id=? AND source_line=?
               AND source_quote=? AND text=? AND category=? ORDER BY id LIMIT 1''',
            (source_id, candidate['source_line'], candidate['source_quote'], text, candidate['category']),
        ).fetchone()
        if row:
            if status == 'user_confirmed' and row['status'] != status:
                guard_confirmation(row)
                self.confirm_fact(connection, row['id'], row['text'], row['category'], row['experience'])
            return row['id'], 0
        return connection.execute(
            '''INSERT INTO profile_facts (source_id, category, experience, text, status, source_line, source_quote,
               created_at, updated_at, revision) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)''',
            (source_id, candidate['category'], candidate['experience'], text, status, candidate['source_line'],
             candidate['source_quote'], now, now),
        ).lastrowid, 1

    @staticmethod
    def _assign_existing_fact(connection, fact_id, project_id):
        existing = connection.execute(
            'SELECT project_id FROM profile_project_facts WHERE fact_id=?', (fact_id,)
        ).fetchone()
        if existing:
            if existing['project_id'] != project_id:
                raise ProfileConflict('所选事实已属于另一项目，请先确认项目归属。')
            return False
        connection.execute('INSERT INTO profile_project_facts(fact_id, project_id) VALUES (?, ?)', (fact_id, project_id))
        return True

    def fact_evidence(self, fact_id):
        if not self.database.exists():
            raise ProfileNotFound('这条事实不存在。')
        with self.connect() as connection:
            fact = connection.execute(
                '''SELECT f.source_id, f.source_line, f.source_quote, s.filename AS source_filename, s.format
                   FROM profile_facts f JOIN profile_sources s ON s.id = f.source_id WHERE f.id=?''', (fact_id,),
            ).fetchone()
            if fact is None:
                raise ProfileNotFound('这条事实不存在。')
            if not table_exists(connection, 'profile_evidence'):
                return [{'evidence_id': None, 'locator': f"提取行 {fact['source_line']}", 'metadata': {}, **dict(fact)}]
            return self._evidence_rows(connection, fact_id)

    @staticmethod
    def _evidence_rows(connection, fact_id):
        rows = connection.execute(
            '''SELECT e.id AS evidence_id, e.source_id, e.source_line, e.source_quote, e.locator,
                      s.filename AS source_filename, COALESCE(d.format,s.format) AS format, d.metadata
               FROM profile_evidence e JOIN profile_sources s ON e.source_id=s.id
               LEFT JOIN profile_source_details d ON d.source_id=s.id
               WHERE e.fact_id=? ORDER BY e.id''', (fact_id,),
        )
        return [{**dict(row), 'metadata': json.loads(row['metadata'] or '{}')} for row in rows]

    def confirmed_facts(self):
        if not self.database.exists():
            return []
        with self.connect() as connection:
            return self._confirmed_rows(connection)

    @staticmethod
    def _confirmed_rows(connection):
        ready = table_exists(connection, 'profile_projects')
        association = (
            '''p.id AS project_id, p.title AS project_name
               FROM profile_facts f JOIN profile_sources s ON s.id=f.source_id
               LEFT JOIN profile_project_facts m ON m.fact_id=f.id
               LEFT JOIN profile_projects p ON p.id=m.project_id AND p.active=1'''
            if ready else
            '''NULL AS project_id, NULL AS project_name
               FROM profile_facts f JOIN profile_sources s ON s.id=f.source_id'''
        )
        rows = connection.execute(
            '''SELECT f.id AS fact_id, f.category, f.experience, f.text, f.status, f.source_id,
                      f.source_line, f.source_quote, f.revision, s.filename AS source_filename, '''
            + association + " WHERE f.status='user_confirmed' ORDER BY f.id"
        )
        return [dict(row) for row in rows]

    def project_workspace(self):
        if not self.database.exists():
            return {'projects': [], 'histories': []}
        with self.connect() as connection:
            if not table_exists(connection, 'profile_projects'):
                return {'projects': [], 'histories': []}
            return self._workspace_rows(connection)

    @staticmethod
    def _workspace_rows(connection):
        projects = {
            row['project_id']: {**dict(row), 'fact_ids': [], 'source_ids': []}
            for row in connection.execute('SELECT id AS project_id, title, revision FROM profile_projects WHERE active=1 ORDER BY id')
        }
        for row in connection.execute(
            '''SELECT m.project_id, m.fact_id, e.source_id
               FROM profile_project_facts m LEFT JOIN profile_evidence e ON e.fact_id=m.fact_id
               ORDER BY m.fact_id, e.source_id'''
        ):
            project = projects.get(row['project_id'])
            if project is None:
                continue
            if row['fact_id'] not in project['fact_ids']:
                project['fact_ids'].append(row['fact_id'])
            if row['source_id'] is not None and row['source_id'] not in project['source_ids']:
                project['source_ids'].append(row['source_id'])
        histories = []
        for row in connection.execute(
            '''SELECT id AS event_id, operation, created_at, undone_at, before_data, after_data
               FROM profile_project_events ORDER BY id DESC LIMIT 50'''
        ):
            event = {key: row[key] for key in ('event_id', 'operation', 'created_at', 'undone_at')}
            before, after = json.loads(row['before_data']), json.loads(row['after_data'])
            event['projects'] = [
                {'project_id': int(key), 'before_title': before[key]['title'], 'after_title': state['title'],
                 'before_count': len(before[key]['fact_ids']), 'after_count': len(state['fact_ids'])}
                for key, state in after.items()
            ]
            histories.append(event)
        return {'projects': list(projects.values()), 'histories': histories}

    def project_change(self, operation, *, project_id=None, target_project_id=None, title=None,
                       revision=None, fact_ids=None, event_id=None):
        if operation not in {'create', 'rename', 'merge', 'split', 'move', 'undo'}:
            raise ValueError('不支持此项目操作。')
        with self.connect(write=True) as connection:
            if operation == 'undo':
                self._undo(connection, event_id)
                return self._workspace_rows(connection)
            if operation == 'create':
                if not fact_ids:
                    raise ValueError('创建项目时请选择至少一条档案事实。')
                self._validate_members(connection, fact_ids, None)
                changed = {self._new_project(connection, title)}
                before = self._project_states(connection, changed)
                new_id = next(iter(changed))
                before[str(new_id)]['active'] = 0
                self._replace_members(connection, new_id, fact_ids)
            else:
                if revision is None:
                    raise ValueError('请提供项目的当前修订号。')
                get_project(connection, project_id, revision)
                changed = {project_id}
                if operation in {'merge', 'move'}:
                    get_project(connection, target_project_id)
                    if target_project_id == project_id:
                        raise ValueError('请选择不同的目标项目。')
                    changed.add(target_project_id)
                if operation == 'split':
                    changed.add(self._new_project(connection, title))
                before = self._project_states(connection, changed)
                if operation == 'rename':
                    connection.execute('UPDATE profile_projects SET title=? WHERE id=?', (require_title(title), project_id))
                elif operation == 'merge':
                    connection.execute('UPDATE profile_project_facts SET project_id=? WHERE project_id=?',
                                       (target_project_id, project_id))
                    connection.execute('UPDATE profile_projects SET active=0 WHERE id=?', (project_id,))
                else:
                    if not fact_ids:
                        raise ValueError('请至少选择一条项目事实。')
                    self._validate_members(connection, fact_ids, project_id)
                    destination = target_project_id
                    if operation == 'split':
                        destination = next(iter(changed - {project_id}))
                        before[str(destination)]['active'] = 0
                    self._replace_members(connection, destination, fact_ids)
            connection.executemany('UPDATE profile_projects SET revision=revision+1 WHERE id=?', [(pid,) for pid in changed])
            after = self._project_states(connection, changed)
            connection.execute(
                'INSERT INTO profile_project_events (operation,before_data,after_data,created_at) VALUES (?,?,?,?)',
                (operation, json.dumps(before, ensure_ascii=False), json.dumps(after, ensure_ascii=False), timestamp()),
            )
            return self._workspace_rows(connection)

    @staticmethod
    def _new_project(connection, title):
        return connection.execute(
            'INSERT INTO profile_projects(title) VALUES (?)', (require_title(title),)
        ).lastrowid

    @staticmethod
    def _validate_members(connection, fact_ids, project_id):
        if len(fact_ids) != len(set(fact_ids)) or len(fact_ids) > 300:
            raise ValueError('请选择不重复的项目事实，每次最多 300 条。')
        for fact_id in fact_ids:
            row = connection.execute(
                '''SELECT m.project_id FROM profile_facts f LEFT JOIN profile_project_facts m
                   ON f.id=m.fact_id WHERE f.id=?''', (fact_id,),
            ).fetchone()
            if row is None or row['project_id'] != project_id:
                raise ProfileConflict('选中的事实已被移动或删除，请刷新档案。')

    @staticmethod
    def _replace_members(connection, project_id, fact_ids):
        connection.executemany(
            '''INSERT INTO profile_project_facts (fact_id, project_id) VALUES (?, ?)
               ON CONFLICT(fact_id) DO UPDATE SET project_id=excluded.project_id''',
            [(fact_id, project_id) for fact_id in fact_ids],
        )

    @staticmethod
    def _project_states(connection, project_ids):
        result = {}
        for pid in project_ids:
            row = connection.execute('SELECT title, active FROM profile_projects WHERE id=?', (pid,)).fetchone()
            if row:
                fact_ids = [entry[0] for entry in connection.execute(
                    'SELECT fact_id FROM profile_project_facts WHERE project_id=? ORDER BY fact_id', (pid,)
                )]
                result[str(pid)] = {'title': row['title'], 'active': row['active'], 'fact_ids': fact_ids}
        return result

    def _undo(self, connection, event_id):
        event = connection.execute('SELECT * FROM profile_project_events WHERE id=?', (event_id,)).fetchone()
        if event is None:
            raise ProfileNotFound('项目历史不存在。')
        if event['undone_at']:
            raise ProfileConflict('这次改动已经恢复。')
        after = json.loads(event['after_data'])
        project_ids = [int(key) for key in after]
        if self._project_states(connection, project_ids) != after:
            raise ProfileConflict('项目已发生后续变化，请先恢复近期修改。')
        before = json.loads(event['before_data'])
        connection.executemany('DELETE FROM profile_project_facts WHERE project_id=?', [(pid,) for pid in project_ids])
        for key, row in before.items():
            pid = int(key)
            connection.execute(
                'UPDATE profile_projects SET title=?, active=?, revision=revision+1 WHERE id=?',
                (row['title'], row['active'], pid),
            )
            self._replace_members(connection, pid, row['fact_ids'])
        connection.execute('UPDATE profile_project_events SET undone_at=? WHERE id=?', (timestamp(), event_id))

    def next_question(self, project_id):
        if not self.database.exists():
            raise ProfileNotFound('项目不存在。')
        with self.connect() as connection:
            if not table_exists(connection, 'profile_projects'):
                raise ProfileNotFound('项目不存在。')
            get_project(connection, project_id)
            outcomes = {
                row[0] for row in connection.execute(
                    'SELECT question FROM profile_project_questions WHERE project_id=?', (project_id,)
                )
            }
            facts = [row[0] for row in connection.execute(
                '''SELECT f.text FROM profile_facts f JOIN profile_project_facts m ON f.id=m.fact_id
                   WHERE m.project_id=? AND f.status='user_confirmed' ''', (project_id,)
            )]
            for key, prompt in QUESTIONS.items():
                if key not in outcomes and not any(detects_detail(text, COMPLETENESS_PATTERNS[key]) for text in facts):
                    return {'key': key, 'prompt': prompt}
        return None

    def set_question(self, project_id, key, action):
        if key not in QUESTIONS or action not in {'skip', 'answered'}:
            raise ValueError('追问或动作无效。')
        with self.connect(write=True) as connection:
            get_project(connection, project_id)
            self._store_question(connection, project_id, key, 'skipped' if action == 'skip' else 'answered')

    @staticmethod
    def _store_question(connection, project_id, key, state):
        connection.execute(
            '''INSERT INTO profile_project_questions(project_id, question, status) VALUES (?,?,?)
               ON CONFLICT(project_id, question) DO UPDATE SET status=excluded.status''',
            (project_id, key, state),
        )
