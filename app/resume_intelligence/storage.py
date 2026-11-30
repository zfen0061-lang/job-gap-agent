import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path


SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS de_resume_series (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id TEXT NOT NULL,
        jd_version_id TEXT NOT NULL,
        title TEXT NOT NULL,
        UNIQUE(job_id, jd_version_id)
    )''',
    '''CREATE TABLE IF NOT EXISTS de_resume_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        series_id INTEGER NOT NULL REFERENCES de_resume_series(id) ON DELETE CASCADE,
        parent_id INTEGER,
        restored_from INTEGER,
        kind TEXT NOT NULL CHECK (kind IN ('generated', 'reviewed', 'restored')),
        created_at TEXT NOT NULL,
        data TEXT NOT NULL
    )''',
    'CREATE INDEX IF NOT EXISTS de_versions_series ON de_resume_versions(series_id, id)',
    '''CREATE TABLE IF NOT EXISTS de_growth_progress (
        job_id TEXT NOT NULL,
        jd_version_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('project','learning','gap')),
        item_id TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('todo','doing','done','confirmed_gap')),
        updated_at TEXT NOT NULL,
        PRIMARY KEY(job_id, jd_version_id, kind, item_id)
    )''',
    '''CREATE TABLE IF NOT EXISTS de_resume_originals (
        digest TEXT PRIMARY KEY, filename TEXT NOT NULL, created_at TEXT NOT NULL, content BLOB NOT NULL
    )''',
)
LEGACY_TABLES = {'de_resume_series', 'de_resume_versions', 'de_growth_progress'}
TABLES = LEGACY_TABLES | {'de_resume_originals'}


class VersionNotFound(Exception):
    pass


class VersionConflict(Exception):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ResumeStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self, write=False):
        if not self.path.exists() and not write:
            yield None
            return
        if write:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('PRAGMA secure_delete=ON')
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                tables = {row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )}
                if not tables <= TABLES:
                    raise RuntimeError('简历版本必须使用独立的本机数据库。')
                if write:
                    for statement in SCHEMA:
                        db.execute(statement)
                yield db if write or LEGACY_TABLES <= tables else None
        except sqlite3.Error:
            raise RuntimeError('暂时无法读取或保存本机简历版本。') from None

    @staticmethod
    def _row(db, version_id):
        row = db.execute('SELECT * FROM de_resume_versions WHERE id=?', (version_id,)).fetchone() if db else None
        if row is None:
            raise VersionNotFound('此简历版本不存在。')
        return row

    def originals(self):
        with self.connect() as db:
            if not db or not db.execute("SELECT 1 FROM sqlite_master WHERE name='de_resume_originals'").fetchone():
                return []
            return [dict(row) for row in db.execute(
                'SELECT digest,filename,created_at FROM de_resume_originals ORDER BY created_at DESC')]

    def save_original(self, filename, content):
        digest = sha256(content).hexdigest()
        with self.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM de_resume_originals WHERE digest=?', (digest,)).fetchone():
                if db.execute('SELECT COUNT(*) FROM de_resume_originals').fetchone()[0] >= 8:
                    raise ValueError('最多保存 8 份原始简历副本，请先移除不再需要的副本。')
                db.execute('INSERT INTO de_resume_originals VALUES (?,?,?,?)', (digest, filename, now(), content))
        return digest

    def original(self, digest):
        with self.connect() as db:
            if db and db.execute("SELECT 1 FROM sqlite_master WHERE name='de_resume_originals'").fetchone():
                row = db.execute('SELECT filename,content FROM de_resume_originals WHERE digest=?', (digest,)).fetchone()
                if row:
                    return row['filename'], row['content']
        raise VersionNotFound('没有找到这份原始简历副本。')

    def delete_original(self, digest):
        with self.connect(write=True) as db:
            if not db.execute('DELETE FROM de_resume_originals WHERE digest=?', (digest,)).rowcount:
                raise VersionNotFound('没有找到这份原始简历副本。')

    @staticmethod
    def _current(db, series_id):
        return db.execute('SELECT MAX(id) FROM de_resume_versions WHERE series_id=?', (series_id,)).fetchone()[0]

    @staticmethod
    def _insert(db, series_id, data, kind, parent, restored_from=None):
        encoded = json.dumps(data, ensure_ascii=False, allow_nan=False)
        cursor = db.execute(
            '''INSERT INTO de_resume_versions(series_id,parent_id,restored_from,kind,created_at,data)
            VALUES (?,?,?,?,?,?)''', (series_id, parent, restored_from, kind, now(), encoded)
        )
        return dict(ResumeStore._row(db, cursor.lastrowid))

    @staticmethod
    def _unpack(row):
        result = dict(row)
        result['data'] = json.loads(result['data'])
        return result

    def generate(self, job, data):
        with self.connect(write=True) as db:
            key = (job['job_id'], job['jd_version_id'])
            db.execute('INSERT OR IGNORE INTO de_resume_series(job_id,jd_version_id,title) VALUES (?,?,?)',
                       (*key, job['title']))
            series = db.execute('SELECT id FROM de_resume_series WHERE job_id=? AND jd_version_id=?', key).fetchone()[0]
            return self._unpack(self._insert(db, series, data, 'generated', self._current(db, series)))

    def version(self, version_id):
        with self.connect() as db:
            row = self._row(db, version_id)
            return {**self._unpack(row), 'is_current': self._current(db, row['series_id']) == row['id']}

    def review(self, version_id, transform):
        with self.connect(write=True) as db:
            current = self._row(db, version_id)
            series = current['series_id']
            if self._current(db, series) != version_id:
                raise VersionConflict('已有较新的简历版本，请刷新后继续审核。')
            updated = transform(json.loads(current['data']))
            return self._unpack(self._insert(db, series, updated, 'reviewed', version_id))

    def restore(self, series_id, version_id, current_id):
        with self.connect(write=True) as db:
            source = self._row(db, version_id)
            if source['series_id'] != series_id:
                raise VersionNotFound('此版本不属于当前岗位简历。')
            if self._current(db, series_id) != current_id:
                raise VersionConflict('简历版本已更新，请刷新后再恢复。')
            return self._unpack(self._insert(db, series_id, json.loads(source['data']), 'restored',
                                             current_id, restored_from=version_id))

    def list(self, job_id=None, jd_version_id=None, confirmed=None):
        with self.connect() as db:
            if db is None:
                return []
            args = (job_id, jd_version_id) if job_id is not None else ()
            clause = 'WHERE s.job_id=? AND s.jd_version_id=?' if args else ''
            rows = db.execute(
                f'''SELECT s.id AS series_id, s.job_id,s.jd_version_id,s.title,v.id,v.kind,v.created_at,
                    v.parent_id,v.restored_from,v.data
                    FROM de_resume_series s JOIN de_resume_versions v ON v.series_id=s.id {clause}
                    ORDER BY v.id DESC''', args,
            )
            result = []
            for row in rows:
                item = dict(row)
                payload = item.pop('data')
                if confirmed is not None:
                    references = json.loads(payload)['facts']
                    item['outdated'] = any(
                        any(confirmed.get(fact_id, {}).get(key) != value for key, value in snapshot.items())
                        for fact_id, snapshot in references.items()
                    )
                result.append(item)
            return result

    def progress(self, job):
        with self.connect() as db:
            if db is None:
                return []
            return [dict(row) for row in db.execute(
                '''SELECT kind,item_id,state,updated_at FROM de_growth_progress
                WHERE job_id=? AND jd_version_id=? ORDER BY kind,item_id''', (job['job_id'], job['jd_version_id'])
            )]

    def record_progress(self, job, kind, item_id, state):
        with self.connect(write=True) as db:
            key = (job['job_id'], job['jd_version_id'], kind, item_id)
            if state == 'todo':
                db.execute(
                    'DELETE FROM de_growth_progress WHERE job_id=? AND jd_version_id=? AND kind=? AND item_id=?', key,
                )
            else:
                db.execute(
                    '''INSERT INTO de_growth_progress VALUES (?,?,?,?,?,?)
                    ON CONFLICT(job_id,jd_version_id,kind,item_id) DO UPDATE SET
                    state=excluded.state, updated_at=excluded.updated_at''', (*key, state, now())
                )
