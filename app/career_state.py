"""Local job snapshots, explicit preferences and saved jobs."""

import json
import sqlite3
from datetime import datetime
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path

from .career.freshness import job_freshness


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
PUBLIC_FIELDS = ('company', 'location', 'employment_type', 'source_type', 'verification', 'verification_note', 'retrieval',
                 'source_grade', 'company_category', 'source_status', 'link_check')
JOB_FEEDBACK = {'interested', 'not_interested', 'not_aligned', 'education', 'location', 'direction', 'applied', 'reported_closed'}
HIDE_FEEDBACK = JOB_FEEDBACK - {'interested', 'applied', 'reported_closed'}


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
                content = json.dumps([title, url, jd], ensure_ascii=False)
                digest = sha256(content.encode()).hexdigest()
                identity = sha256(url.encode()).hexdigest() if url else digest
                verification = card.get('verification')
                if verification == 'expired' or (verification == 'pending' and card.get('source_type') == 'official'):
                    # Keep failed checks separate from the previously verified JD, even if they keep its text.
                    digest = sha256(f'{verification}\n{content}'.encode()).hexdigest()
                prior = db.execute(
                    'SELECT version_id, jd, checked_at, metadata FROM career_job_versions '
                    'WHERE job_id=? ORDER BY checked_at DESC LIMIT 1',
                    (identity,),
                ).fetchone()
                older = json.loads(prior['metadata']) if prior else {}
                metadata = {key: card[key] for key in PUBLIC_FIELDS if key in card}
                first_seen = older.get('first_seen_at')
                if first_seen is None:
                    first_seen = db.execute('SELECT MIN(checked_at) FROM career_job_versions WHERE job_id=?',
                                            (identity,)).fetchone()[0] or checked_at
                last_read = older.get('last_read_at')
                last_digest = older.get('last_verified_jd')
                last_version = older.get('last_verified_version')
                if prior and older.get('verification') == 'verified' and prior['jd']:
                    last_read = last_read or prior['checked_at']
                    last_digest = last_digest or sha256(prior['jd'].encode()).hexdigest()
                    last_version = last_version or prior['version_id']
                metadata.update(first_seen_at=first_seen, last_read_at=last_read,
                                last_verified_jd=last_digest, last_verified_version=last_version,
                                feedback=older.get('feedback'))
                if verification == 'verified' and jd:
                    fingerprint = sha256(jd.encode()).hexdigest()
                    metadata.update(last_read_at=checked_at, last_verified_jd=fingerprint,
                                    last_verified_version=digest,
                                    jd_changed=bool(last_digest and last_digest != fingerprint),
                                    link_check='readable')
                if strategy := card.get('application_strategy'):
                    metadata['dashboard_strategy'] = strategy['key']
                db.execute(
                    """INSERT INTO career_job_versions VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id, version_id) DO UPDATE SET
                      metadata=excluded.metadata, checked_at=excluded.checked_at
                    WHERE excluded.checked_at >= career_job_versions.checked_at""",
                    (identity, digest, title, url, jd, json.dumps(metadata, ensure_ascii=False), checked_at),
                )
                selected = db.execute('SELECT 1 FROM career_saved_jobs WHERE job_id = ?', (identity,)).fetchone()
                output.append({**card, 'job_id': identity, 'jd_version_id': digest, 'favorite': selected is not None,
                               'feedback': metadata['feedback'], 'freshness': job_freshness({**card, **metadata})})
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
            cards = [self.public_card(row) for row in db.execute(
                """SELECT v.* FROM career_saved_jobs f JOIN career_job_versions v
                ON v.job_id = f.job_id AND v.version_id = f.version_id ORDER BY v.checked_at DESC""",
            )]
            for card in cards:
                latest = db.execute('SELECT * FROM career_job_versions WHERE job_id=? ORDER BY checked_at DESC LIMIT 1',
                                    (card['job_id'],)).fetchone()
                if latest:
                    current = self.public_card(latest)
                    card['freshness'] = current['freshness']
                    last_verified = json.loads(latest['metadata']).get('last_verified_version')
                    card['latest_jd_version_id'] = last_verified or current['jd_version_id']
            return cards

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
        payload['freshness'] = job_freshness(payload)
        payload.pop('last_verified_jd', None)
        payload.pop('last_verified_version', None)
        payload.update(favorite=True, cached=True)
        return payload

    def job_feedback(self, job_id, reason):
        with self.connect(write=True) as db:
            rows = list(db.execute('SELECT version_id, metadata FROM career_job_versions WHERE job_id=?', (job_id,)))
            for row in rows:
                metadata = json.loads(row['metadata'])
                metadata['feedback'] = reason
                db.execute('UPDATE career_job_versions SET metadata=? WHERE job_id=? AND version_id=?',
                           (json.dumps(metadata, ensure_ascii=False), job_id, row['version_id']))
            return bool(rows)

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

    def dashboard(self):
        with self.connect() as db:
            if db is None:
                return {'recent': [], 'stages': {}, 'saved': 0, 'continue_jobs': [], 'interview': None}
            stages, interview = {}, None
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='career_applications'").fetchone():
                stages = {row['stage']: row['count'] for row in db.execute(
                    'SELECT stage, count(*) AS count FROM career_applications GROUP BY stage')}
                # datetime-local stores the workstation's wall time, without a UTC offset.
                upcoming = db.execute(
                    "SELECT title, interview_at FROM career_applications WHERE stage='interview' "
                    "AND interview_at >= ? ORDER BY interview_at, id LIMIT 1",
                    (datetime.now().isoformat(timespec='minutes'),)).fetchone()
                interview = dict(upcoming) if upcoming else None
            recent, targets, seen = [], [], set()
            for row in db.execute('''SELECT job_id, version_id, title, url, checked_at, metadata, length(jd) AS has_jd
                                     FROM career_job_versions ORDER BY checked_at DESC, rowid DESC LIMIT 40'''):
                if row['job_id'] in seen:
                    continue
                seen.add(row['job_id'])
                metadata = json.loads(row['metadata'])
                freshness = job_freshness({**dict(row), **metadata})
                if (row['has_jd'] and metadata.get('verification') != 'expired'
                        and metadata.get('feedback') not in HIDE_FEEDBACK | {'reported_closed'}
                        and (metadata.get('source_type') in ('demo', 'user_provided', 'user_edited')
                             or metadata.get('dashboard_strategy'))):
                    targets.append({'job_id': row['job_id'], 'jd_version_id': row['version_id'],
                                    'title': row['title'], 'company': metadata.get('company'),
                                    'checked_at': row['checked_at'], 'source_type': metadata.get('source_type'),
                                    'freshness': freshness['state']})
                if not row['url']:
                    continue
                if (freshness['state'] not in ('fresh', 'recheck', 'stale') or not metadata.get('dashboard_strategy')
                        or metadata.get('feedback') in HIDE_FEEDBACK):
                    continue
                recent.append({'title': row['title'], 'url': row['url'], 'checked_at': row['checked_at'],
                               'company': metadata.get('company'), 'strategy': metadata['dashboard_strategy'],
                               'freshness': freshness})
            recent.sort(key=lambda item: item['freshness']['state'] == 'stale')
            return {'recent': recent[:10], 'stages': stages, 'continue_jobs': targets[:3], 'interview': interview,
                    'saved': db.execute('SELECT count(*) FROM career_saved_jobs').fetchone()[0]}

    def verified_snapshots(self, limit=10):
        with self.connect() as db:
            if db is None:
                return []
            seen = {}
            for row in db.execute('SELECT * FROM career_job_versions ORDER BY checked_at DESC LIMIT 40'):
                card = self.public_card(row)
                if card['url']:
                    seen.setdefault(card['url'], card)
            return [card for card in seen.values() if card['freshness']['state'] in ('fresh', 'recheck', 'stale')][:limit]

    def resume_targets(self):
        with self.connect() as db:
            if not db:
                return []
            jobs = {}
            for row in db.execute('SELECT job_id,version_id,title,jd,metadata FROM career_job_versions '
                                  'ORDER BY checked_at DESC LIMIT 80'):
                if row['job_id'] not in jobs:
                    jobs[row['job_id']] = ({'job_id': row['job_id'], 'jd_version_id': row['version_id'], 'title': row['title']}
                                           if row['jd'] and json.loads(row['metadata']).get('verification') != 'expired' else None)
            return [job for job in jobs.values() if job][:40]
