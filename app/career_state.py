"""Local job snapshots, explicit preferences and saved jobs."""

import json
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS career_job_versions (
    job_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    jd TEXT NOT NULL,
    metadata TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (job_id, version_id)
);
CREATE TABLE IF NOT EXISTS career_saved_jobs (
    job_id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL,
    FOREIGN KEY (job_id, version_id) REFERENCES career_job_versions (job_id, version_id)
);
CREATE TABLE IF NOT EXISTS career_preferences (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS career_applications (
    id INTEGER PRIMARY KEY,
    job_id TEXT UNIQUE,
    version_id TEXT,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT,
    stage TEXT NOT NULL,
    applied_on TEXT,
    interview_at TEXT,
    notes TEXT NOT NULL,
    history TEXT NOT NULL,
    revision INTEGER NOT NULL,
    FOREIGN KEY (job_id, version_id) REFERENCES career_job_versions (job_id, version_id)
);
CREATE TABLE IF NOT EXISTS career_feedback (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    diagnostic TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
LEGACY_TABLES = {'career_job_versions', 'career_saved_jobs', 'career_preferences'}
TABLES = LEGACY_TABLES | {'career_applications', 'career_feedback'}
PUBLIC_FIELDS = ('company', 'location', 'employment_type', 'source_type', 'verification', 'verification_note', 'retrieval')


class CareerState:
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
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not tables <= TABLES:
                    raise RuntimeError('岗位收藏必须使用独立数据库。')
                db.execute('PRAGMA foreign_keys = ON')
                db.execute('PRAGMA secure_delete = ON')
                if write and tables != TABLES:
                    db.executescript(SCHEMA)
                if write:
                    db.execute('BEGIN IMMEDIATE')
                yield db if write or LEGACY_TABLES <= tables else None
        except sqlite3.Error:
            raise RuntimeError('暂时无法读取或保存本机岗位数据。') from None

    def save_cards(self, cards: list[dict]) -> list[dict]:
        if not cards:
            return []
        output = []
        with self.connect(write=True) as db:
            for card in cards:
                title, url, jd = card['title'], card.get('url'), card['jd']
                checked_at = card['checked_at']
                digest = sha256(json.dumps([title, url, jd], ensure_ascii=False).encode()).hexdigest()
                identity = sha256(url.encode()).hexdigest() if url else digest
                metadata = {key: card[key] for key in PUBLIC_FIELDS if key in card}
                db.execute(
                    """INSERT INTO career_job_versions VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id, version_id) DO UPDATE SET
                      metadata=excluded.metadata, checked_at=excluded.checked_at""",
                    (identity, digest, title, url, jd, json.dumps(metadata, ensure_ascii=False), checked_at),
                )
                selected = db.execute('SELECT 1 FROM career_saved_jobs WHERE job_id = ?', (identity,)).fetchone()
                output.append({**card, 'job_id': identity, 'jd_version_id': digest, 'favorite': selected is not None})
        return output

    def favor(self, job_id: str, version_id: str, saved: bool) -> bool:
        with self.connect(write=True) as db:
            if not db.execute(
                'SELECT 1 FROM career_job_versions WHERE job_id = ? AND version_id = ?', (job_id, version_id)
            ).fetchone():
                return False
            if saved:
                db.execute(
                    """INSERT INTO career_saved_jobs VALUES (?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET version_id=excluded.version_id""", (job_id, version_id),
                )
            else:
                db.execute('DELETE FROM career_saved_jobs WHERE job_id = ?', (job_id,))
            return True

    def saved_jobs(self) -> list[dict]:
        with self.connect() as db:
            if db is None:
                return []
            return [self.public_card(row) for row in db.execute(
                """SELECT v.* FROM career_saved_jobs f JOIN career_job_versions v
                ON v.job_id = f.job_id AND v.version_id = f.version_id ORDER BY v.checked_at DESC""",
            )]

    def job_version(self, job_id: str, version_id: str) -> dict | None:
        with self.connect() as db:
            if db is None:
                return None
            row = db.execute(
                'SELECT * FROM career_job_versions WHERE job_id=? AND version_id=?', (job_id, version_id)
            ).fetchone()
            if row is None:
                return None
            payload = self.public_card(row)
            payload.pop('favorite')
            return payload

    @staticmethod
    def public_card(row):
        payload = dict(row)
        payload.update(json.loads(payload.pop('metadata')))
        payload['jd_version_id'] = payload.pop('version_id')
        payload.update(favorite=True, cached=True)
        return payload

    def preferences(self, value=None):
        with self.connect(write=value is not None) as db:
            if db is None:
                return {}
            if value is not None:
                db.execute('INSERT OR REPLACE INTO career_preferences VALUES (1, ?)',
                           (json.dumps(value, ensure_ascii=False),))
                return value
            row = db.execute('SELECT body FROM career_preferences WHERE id = 1').fetchone()
            return json.loads(row[0]) if row else {}
