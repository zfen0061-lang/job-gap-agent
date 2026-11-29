import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .extractor import ParsedResume
from .models import BulkFacts, FactUpdate
from .multi_source import (
    BC_TABLES, SCHEMA_VERSION, MultiSourceProfile, ProfileConflict as ProfileConflict,
    ProfileNotFound as ProfileNotFound, add_evidence, guard_confirmation, migrate_sources,
    normalized_title, table_exists, timestamp,
)


SCHEMA = '''
CREATE TABLE IF NOT EXISTS profile_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    format TEXT NOT NULL CHECK (format IN ('pdf', 'txt')),
    digest TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES profile_sources(id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('basic','education','work','internship','project','skill','other')),
    experience TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('source_backed','repository_backed','user_confirmed','inferred','unknown')),
    source_line INTEGER NOT NULL CHECK (source_line >= 1),
    source_quote TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1)
);
CREATE INDEX IF NOT EXISTS profile_facts_source ON profile_facts(source_id);
'''
REVISION_SCHEMA = '''
CREATE TABLE IF NOT EXISTS profile_fact_revisions (
    fact_id INTEGER NOT NULL REFERENCES profile_facts(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    category TEXT NOT NULL,
    experience TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (fact_id, revision)
);
'''
PROFILE_TABLES = {'profile_sources', 'profile_facts'}
REVISION_TABLE = 'profile_fact_revisions'
FACT_QUERY = '''
SELECT f.id AS fact_id, f.category, f.experience, f.text, f.status, f.source_id, f.source_line,
       f.source_quote, f.created_at, f.updated_at, f.revision, s.filename AS source_filename
FROM profile_facts f JOIN profile_sources s ON s.id = f.source_id
'''


class ProfileRepository(MultiSourceProfile):
    def __init__(self, database: Path):
        self.database = database.resolve()

    @contextmanager
    def connect(self, *, write: bool = False):
        if write and not self.database.exists():
            self.database.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                descriptor = os.open(self.database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(descriptor)
        try:
            with closing(sqlite3.connect(self.database, timeout=10)) as connection, connection:
                connection.row_factory = sqlite3.Row
                tables = {row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND substr(name,1,7) != 'sqlite_'"
                )}
                if not tables <= PROFILE_TABLES | {REVISION_TABLE} | BC_TABLES:
                    raise RuntimeError('个人档案必须使用独立的 SQLite 数据库。')
                if connection.execute('PRAGMA user_version').fetchone()[0] > SCHEMA_VERSION:
                    raise RuntimeError('个人档案由更新的版本创建，请使用相应版本。')
                connection.execute('PRAGMA foreign_keys = ON')
                connection.execute('PRAGMA secure_delete = ON')
                if not PROFILE_TABLES <= tables:
                    connection.executescript(SCHEMA)
                connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                if write and REVISION_TABLE not in tables:
                    connection.execute(REVISION_SCHEMA)
                if write:
                    migrate_sources(connection)
                yield connection
        except sqlite3.Error:
            raise RuntimeError('暂时无法读取或保存本机职业档案。') from None

    def snapshot(self, *, with_history: bool = False) -> dict:
        sources, facts, revisions = [], [], []
        if self.database.exists():
            with self.connect() as connection:
                if table_exists(connection, 'profile_source_details'):
                    source_sql = '''
                        SELECT s.id AS source_id, s.filename, COALESCE(d.format,s.format) AS format, s.created_at
                        FROM profile_sources s LEFT JOIN profile_source_details d ON d.source_id=s.id ORDER BY s.id DESC
                    '''
                else:
                    source_sql = 'SELECT id AS source_id, filename, format, created_at FROM profile_sources ORDER BY id DESC'
                sources = [dict(row) for row in connection.execute(source_sql)]
                facts = [dict(row) for row in connection.execute(FACT_QUERY + ' ORDER BY f.id')]
                if with_history and table_exists(connection, REVISION_TABLE):
                    revisions = [dict(row) for row in connection.execute(
                        'SELECT * FROM profile_fact_revisions ORDER BY fact_id, revision'
                    )]
        snapshot = {'sources': sources, 'facts': facts, 'stats': {
            'sources': len(sources), 'facts': len(facts),
            'confirmed': sum(fact['status'] == 'user_confirmed' for fact in facts),
        }}
        if with_history:
            snapshot['revisions'] = revisions
        return snapshot

    def import_resume(self, parsed: ParsedResume) -> dict:
        now = timestamp()
        with self.connect(write=True) as connection:
            row = connection.execute('SELECT id FROM profile_sources WHERE digest = ?', (parsed.digest,)).fetchone()
            if row:
                return {'source_id': row['id'], 'facts_added': 0, 'duplicate': True}
            source_id = connection.execute(
                'INSERT INTO profile_sources(filename, format, digest, created_at) VALUES (?, ?, ?, ?)',
                (parsed.filename, parsed.format, parsed.digest, now),
            ).lastrowid
            for fact in parsed.facts:
                fact_id = connection.execute(
                    """INSERT INTO profile_facts (
                        source_id, category, experience, text, status, source_line, source_quote,
                        created_at, updated_at, revision
                    ) VALUES (?, ?, ?, ?, 'source_backed', ?, ?, ?, ?, 1)""",
                    (source_id, fact.category, fact.experience, fact.text, fact.source_line, fact.source_quote, now, now),
                ).lastrowid
                add_evidence(connection, fact_id, source_id, {
                    **fact.model_dump(), 'locator': f'提取行 {fact.source_line}',
                })
            return {'source_id': source_id, 'facts_added': len(parsed.facts), 'duplicate': False}

    def update_fact(self, fact_id: int, patch: FactUpdate) -> dict:
        if not self.database.exists():
            raise ProfileNotFound('这条事实不存在。')
        with self.connect(write=True) as connection:
            current = self.current_fact(connection, fact_id, patch.revision)
            guard_confirmation(current)
            text = patch.text if patch.text is not None else current['text']
            category = patch.category if patch.category is not None else current['category']
            experience = patch.experience if patch.experience is not None else current['experience']
            self.confirm_fact(connection, fact_id, text, category, experience)
            return dict(connection.execute(FACT_QUERY + ' WHERE f.id = ?', (fact_id,)).fetchone())

    @staticmethod
    def current_fact(connection, fact_id, revision):
        current = connection.execute('SELECT * FROM profile_facts WHERE id = ?', (fact_id,)).fetchone()
        if current is None:
            raise ProfileNotFound('这条事实不存在，请刷新档案。')
        if revision != current['revision']:
            raise ProfileConflict('这条事实已在其他窗口更新，请重新加载后再修改。')
        return current

    @staticmethod
    def confirm_fact(connection, fact_id, text, category, experience):
        connection.execute(
            """INSERT INTO profile_fact_revisions (fact_id, revision, category, experience, text, status, updated_at)
               SELECT id, revision, category, experience, text, status, updated_at FROM profile_facts WHERE id = ?""",
            (fact_id,),
        )
        connection.execute(
            """UPDATE profile_facts SET text = ?, category = ?, experience = ?,
               status = 'user_confirmed', updated_at = ?, revision = revision + 1 WHERE id = ?""",
            (text, category, experience, timestamp(), fact_id),
        )

    def fact_history(self, fact_id: int) -> list[dict]:
        if not self.database.exists():
            raise ProfileNotFound('这条事实不存在。')
        with self.connect() as connection:
            if not connection.execute('SELECT 1 FROM profile_facts WHERE id = ?', (fact_id,)).fetchone():
                raise ProfileNotFound('这条事实不存在。')
            if not table_exists(connection, REVISION_TABLE):
                return []
            return [dict(row) for row in connection.execute(
                'SELECT * FROM profile_fact_revisions WHERE fact_id = ? ORDER BY revision DESC', (fact_id,)
            )]

    def bulk_facts(self, payload: BulkFacts) -> int:
        if not self.database.exists():
            raise ProfileNotFound('所选事实不存在，请刷新档案。')
        with self.connect(write=True) as connection:
            facts = [self.current_fact(connection, entry.fact_id, entry.revision) for entry in payload.facts]
            if payload.action == 'delete':
                connection.executemany('DELETE FROM profile_facts WHERE id = ?', [(fact['id'],) for fact in facts])
                return len(facts)
            pending = [fact for fact in facts if fact['status'] != 'user_confirmed']
            for fact in pending:
                guard_confirmation(fact)
            for fact in pending:
                self.confirm_fact(connection, fact['id'], fact['text'], fact['category'], fact['experience'])
            return len(pending)

    def delete_fact(self, fact_id: int) -> None:
        if not self.database.exists():
            raise ProfileNotFound('这条事实不存在。')
        with self.connect(write=True) as connection:
            row = connection.execute('DELETE FROM profile_facts WHERE id = ?', (fact_id,))
            if not row.rowcount:
                raise ProfileNotFound('这条事实不存在。')

    def delete_source(self, source_id: int) -> None:
        if not self.database.exists():
            raise ProfileNotFound('这份来源不存在。')
        with self.connect(write=True) as connection:
            self._replace_deleted_source(connection, source_id)
            row = connection.execute('DELETE FROM profile_sources WHERE id = ?', (source_id,))
            if not row.rowcount:
                raise ProfileNotFound('这份来源不存在。')

    @staticmethod
    def _replace_deleted_source(connection, source_id):
        for fact in connection.execute('SELECT * FROM profile_facts WHERE source_id=? ORDER BY id', (source_id,)).fetchall():
            replacement = connection.execute(
                '''SELECT e.source_id, e.source_line, e.source_quote, e.supported_text,
                          COALESCE(d.format,s.format) AS source_kind
                   FROM profile_evidence e JOIN profile_sources s ON s.id=e.source_id
                   LEFT JOIN profile_source_details d ON d.source_id=s.id
                   WHERE e.fact_id=? AND e.source_id<>?
                   ORDER BY COALESCE(d.format,s.format)='github', e.id LIMIT 1''',
                (fact['id'], source_id),
            ).fetchone()
            if replacement is None:
                continue
            if replacement['source_kind'] == 'github':
                status = 'repository_backed'
            elif (fact['status'] == 'user_confirmed'
                  and normalized_title(fact['text']) == normalized_title(replacement['supported_text'])):
                status = 'user_confirmed'
            else:
                status = 'source_backed'
            connection.execute('DELETE FROM profile_fact_revisions WHERE fact_id=?', (fact['id'],))
            connection.execute(
                '''UPDATE profile_facts SET source_id=?, source_line=?, source_quote=?, text=?, status=?,
                   updated_at=?, revision=revision+1 WHERE id=?''',
                (replacement['source_id'], replacement['source_line'], replacement['source_quote'],
                 replacement['supported_text'], status, timestamp(), fact['id']),
            )

    def clear(self) -> None:
        if self.database.exists():
            with self.connect(write=True) as connection:
                connection.execute('DELETE FROM profile_sources')
                connection.execute('DELETE FROM profile_import_drafts')
                connection.execute('DELETE FROM profile_project_events')
                connection.execute('DELETE FROM profile_projects')
