"""Local verification history persisted in SQLite.

Every verification attempt (including timeouts and cancellations) is appended
to a single SQLite database so past results survive server restarts. Records
store the full request payload and the full response JSON so exports and
re-opening remain faithful to what the engine actually produced.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    sample_id   TEXT NOT NULL,
    backend     TEXT NOT NULL,
    mode        TEXT NOT NULL,
    status      TEXT NOT NULL,
    verdict     TEXT NOT NULL DEFAULT '',
    payload     TEXT NOT NULL,
    response    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_created ON history (created_at);
"""


class HistoryStore:
    """Thread-safe SQLite-backed verification history."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def save(self, request_id, sample_id, backend, mode, status, verdict,
             payload: dict, response: dict) -> int:
        created = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO history "
                "(request_id, created_at, sample_id, backend, mode, status, "
                " verdict, payload, response) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (request_id, created, sample_id, backend, mode, status, verdict,
                 json.dumps(payload, ensure_ascii=False),
                 json.dumps(response, ensure_ascii=False)),
            )
            return int(cur.lastrowid)

    def list(self, limit: int = 200) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, request_id, created_at, sample_id, backend, mode, "
                "       status, verdict "
                "FROM history ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, record_id: int) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, request_id, created_at, sample_id, backend, mode, "
                "       status, verdict, payload, response "
                "FROM history WHERE id = ?",
                (record_id,),
            ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["payload"] = json.loads(record["payload"])
        record["response"] = json.loads(record["response"])
        return record

    def delete(self, record_id: int) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM history WHERE id = ?",
                               (record_id,))
            return cur.rowcount > 0