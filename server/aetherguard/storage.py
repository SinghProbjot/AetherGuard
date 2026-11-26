"""Persistenza SQLite: eventi, log inserimenti, sottoscrizioni push, stato chiave-valore."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at REAL NOT NULL,
    detected_at REAL NOT NULL,
    ended_at REAL,
    status TEXT NOT NULL DEFAULT 'open',
    outcome TEXT,
    kind TEXT,
    zones TEXT,
    max_persons INTEGER DEFAULT 0,
    max_motion REAL DEFAULT 0,
    confidence REAL DEFAULT 0,
    decision TEXT,
    recording_path TEXT,
    recording_bytes INTEGER DEFAULT 0,
    frames INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_events_started ON events(started_at);
CREATE TABLE IF NOT EXISTS arm_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS push_subs (
    endpoint TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

EVENT_JSON = ("zones", "decision")


class Storage:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args).fetchall()]

    # ---- kv ------------------------------------------------------------
    def kv_get(self, key: str, default=None):
        rows = self._all("SELECT value FROM kv WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def kv_set(self, key: str, value) -> None:
        self._exec("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, json.dumps(value)))

    # ---- log -----------------------------------------------------------
    def log(self, action: str, detail: str = "", ts: float | None = None) -> None:
        self._exec("INSERT INTO arm_log(ts,action,detail) VALUES(?,?,?)", (ts or time.time(), action, detail))

    def list_log(self, limit: int = 100) -> list[dict]:
        return self._all("SELECT * FROM arm_log ORDER BY id DESC LIMIT ?", (limit,))

    # ---- eventi --------------------------------------------------------
    def create_event(self, started_at: float, detected_at: float, kind: str, zones: list[str],
                     persons: int, motion: float, confidence: float) -> int:
        cur = self._exec(
            "INSERT INTO events(started_at,detected_at,kind,zones,max_persons,max_motion,confidence) "
            "VALUES(?,?,?,?,?,?,?)",
            (started_at, detected_at, kind, json.dumps(zones), persons, motion, confidence),
        )
        return int(cur.lastrowid)

    def update_event(self, event_id: int, **fields) -> None:
        if not fields:
            return
        for k in EVENT_JSON:
            if k in fields and not isinstance(fields[k], str | None):
                fields[k] = json.dumps(fields[k])
        cols = ",".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE events SET {cols} WHERE id=?", (*fields.values(), event_id))

    @staticmethod
    def _decode(row: dict) -> dict:
        for k in EVENT_JSON:
            if row.get(k):
                row[k] = json.loads(row[k])
        return row

    def get_event(self, event_id: int) -> dict | None:
        rows = self._all("SELECT * FROM events WHERE id=?", (event_id,))
        return self._decode(rows[0]) if rows else None

    def list_events(self, limit: int = 50, offset: int = 0) -> list[dict]:
        rows = self._all("SELECT * FROM events ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))
        return [self._decode(r) for r in rows]

    def events_with_recordings(self) -> list[dict]:
        """Dal più vecchio al più nuovo, solo quelli con file."""
        return self._all("SELECT id, started_at, recording_path, recording_bytes FROM events "
                         "WHERE recording_path IS NOT NULL AND status='closed' ORDER BY started_at ASC")

    def delete_event(self, event_id: int) -> None:
        self._exec("DELETE FROM events WHERE id=?", (event_id,))

    def close_open_events(self, ts: float, outcome: str) -> None:
        self._exec("UPDATE events SET status='closed', ended_at=?, outcome=COALESCE(outcome,?) "
                   "WHERE status='open'", (ts, outcome))

    # ---- push ----------------------------------------------------------
    def add_push_sub(self, sub: dict) -> None:
        self._exec("INSERT INTO push_subs(endpoint,data,created_at) VALUES(?,?,?) "
                   "ON CONFLICT(endpoint) DO UPDATE SET data=excluded.data",
                   (sub["endpoint"], json.dumps(sub), time.time()))

    def remove_push_sub(self, endpoint: str) -> None:
        self._exec("DELETE FROM push_subs WHERE endpoint=?", (endpoint,))

    def list_push_subs(self) -> list[dict]:
        return [json.loads(r["data"]) for r in self._all("SELECT data FROM push_subs")]
