"""Local summaries only. Full personal sources remain in the existing archive."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


class DiagnosisHistory:
    def __init__(self, path):
        self.path = path

    def _connect(self):
        if self.path.is_symlink() or (self.path.exists() and self.path.stat().st_nlink != 1):
            raise RuntimeError('诊断记录必须使用独立本地文件。')
        return sqlite3.connect(self.path, timeout=5)

    def recent(self):
        if not self.path.exists():
            return []
        with closing(self._connect()) as db:
            rows = db.execute('SELECT id, created_at, summary FROM diagnoses ORDER BY id DESC LIMIT 30')
            return [{'id': identifier, 'created_at': created, **json.loads(data)} for identifier, created, data in rows]

    def save(self, diagnosis):
        summary = {key: diagnosis[key] for key in ('version', 'target', 'score', 'evaluable_dimensions', 'days')}
        summary['directions'] = [row['id'] for row in diagnosis['directions']]
        summary['dimensions'] = [{key: row[key] for key in ('key', 'label', 'coverage')} for row in diagnosis['dimensions']]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS diagnoses (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, summary TEXT NOT NULL)')
            db.execute('INSERT INTO diagnoses(created_at, summary) VALUES (?, ?)',
                       (datetime.now(timezone.utc).isoformat(), json.dumps(summary, ensure_ascii=False)))
