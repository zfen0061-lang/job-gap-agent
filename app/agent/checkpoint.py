import json
import os
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any


@contextmanager
def exclusive_thread(database: Path | None, thread_id: str):
    if database is None:
        yield
        return
    name = sha256(thread_id.encode()).hexdigest()
    lock_path = database.with_name(f'{database.name}.{name}.lock')
    with lock_path.open('ab') as stream:
        try:
            if os.name == 'nt':
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError('该 thread_id 已被另一个运行中的工作流占用。') from error
        yield


class RunJournal:
    """Remember paid requests and publication separately from LangGraph scheduling."""

    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection
        with connection:
            connection.execute('''CREATE TABLE IF NOT EXISTS workflow_operations (
                thread_id TEXT NOT NULL,
                operation TEXT NOT NULL,
                result TEXT,
                PRIMARY KEY (thread_id, operation)
            )''')

    def get(self, thread_id: str, operation: str) -> Any:
        row = self.connection.execute(
            'SELECT result FROM workflow_operations WHERE thread_id = ? AND operation = ?',
            (thread_id, operation),
        ).fetchone()
        if row is None:
            raise RuntimeError(f'没有可恢复的操作记录：{operation}。')
        if row[0] is None:
            raise RuntimeError(f'操作 {operation} 的结果未知，已停止以避免重复执行。')
        return json.loads(row[0])

    def once(self, thread_id: str, operation: str, action: Callable, *, replay_only: bool = False) -> Any:
        if replay_only:
            return self.get(thread_id, operation)
        with self.connection:
            claim = self.connection.execute(
                'INSERT OR IGNORE INTO workflow_operations (thread_id, operation) VALUES (?, ?)',
                (thread_id, operation),
            ).rowcount
        if not claim:
            return self.get(thread_id, operation)
        result = action()
        with self.connection:
            self.connection.execute(
                'UPDATE workflow_operations SET result = ? WHERE thread_id = ? AND operation = ?',
                (json.dumps(result, ensure_ascii=False), thread_id, operation),
            )
        return result


class PrivateEvidence:
    """Store verified input excerpts as ranges where possible, without copying the inputs."""

    def __init__(self, resume: str, revised: str | None, secrets: tuple[str, ...]):
        self.documents = (resume, revised or '')
        self.secrets = tuple(secret for secret in secrets if secret)

    def error(self, text: str) -> str:
        for value in (*self.secrets, *self.documents):
            if value:
                text = text.replace(value, '[本地内容已隐藏]')
        return text

    def pack(self, value: Any, *, quote: bool = False) -> Any:
        if isinstance(value, str):
            if any(secret in value for secret in self.secrets):
                raise ValueError('模型输出包含本地凭据，已拒绝保存。')
            for index, document in enumerate(self.documents):
                if not document:
                    continue
                if quote and value and (start := document.find(value)) >= 0:
                    return {'$input': [index, start, start + len(value)]}
                if document in value:
                    return {'$input_split': [index, value.split(document)]}
        if isinstance(value, list):
            return [self.pack(item) for item in value]
        if isinstance(value, dict):
            return {key: self.pack(item, quote=key == 'resume_evidence') for key, item in value.items()}
        return value

    def unpack(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self.unpack(item) for item in value]
        if isinstance(value, dict):
            if '$input' in value:
                document, start, end = value['$input']
                return self.documents[document][start:end]
            if '$input_split' in value:
                document, parts = value['$input_split']
                return self.documents[document].join(parts)
            return {key: self.unpack(item) for key, item in value.items()}
        return value
