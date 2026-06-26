"""SQLite metadata database holding the audit log and the query result cache.

Uses the stdlib sqlite3 module (no extra dependency). Access is serialized with
a lock since SQLite connections are not safe to share across threads otherwise.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

from app.core.config import settings

_LOCK = threading.RLock()
_CONN: sqlite3.Connection | None = None


def _db_path() -> str:
    os.makedirs(settings.data_dir, exist_ok=True)
    return os.path.join(settings.data_dir, "metadata.db")


def init_db() -> None:
    global _CONN
    with _LOCK:
        _CONN = sqlite3.connect(_db_path(), check_same_thread=False)
        _CONN.row_factory = sqlite3.Row
        _CONN.executescript(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                session_id TEXT,
                conn_hash TEXT,
                question TEXT,
                sql TEXT,
                status TEXT,
                row_count INTEGER,
                error TEXT,
                provider TEXT,
                model TEXT
            );

            CREATE TABLE IF NOT EXISTS query_cache (
                cache_key TEXT PRIMARY KEY,
                conn_hash TEXT NOT NULL,
                sql TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_cache_conn ON query_cache(conn_hash);
            CREATE INDEX IF NOT EXISTS idx_audit_conn ON audit_log(conn_hash);
            """
        )
        _CONN.commit()


def _conn() -> sqlite3.Connection:
    if _CONN is None:
        init_db()
    assert _CONN is not None
    return _CONN


# --------------------------------------------------------------------------- #
# Audit log
# --------------------------------------------------------------------------- #
def write_audit(
    *,
    session_id: str | None,
    conn_hash: str | None,
    question: str | None,
    sql: str | None,
    status: str,
    row_count: int | None = None,
    error: str | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> None:
    with _LOCK:
        _conn().execute(
            """INSERT INTO audit_log
               (ts, session_id, conn_hash, question, sql, status, row_count, error, provider, model)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                time.time(),
                session_id,
                conn_hash,
                question,
                sql,
                status,
                row_count,
                error,
                provider,
                model,
            ),
        )
        _conn().commit()


def recent_audit(conn_hash: str | None = None, limit: int = 100) -> list[dict]:
    with _LOCK:
        if conn_hash:
            cur = _conn().execute(
                "SELECT * FROM audit_log WHERE conn_hash=? ORDER BY id DESC LIMIT ?",
                (conn_hash, limit),
            )
        else:
            cur = _conn().execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            )
        return [dict(r) for r in cur.fetchall()]


# --------------------------------------------------------------------------- #
# Query cache (keyed by connection + normalized SQL)
# --------------------------------------------------------------------------- #
def cache_get(cache_key: str) -> dict | None:
    if not settings.cache_enabled:
        return None
    with _LOCK:
        cur = _conn().execute(
            "SELECT payload FROM query_cache WHERE cache_key=?", (cache_key,)
        )
        row = cur.fetchone()
        if row is None:
            return None
        return json.loads(row["payload"])


def cache_put(cache_key: str, conn_hash: str, sql: str, payload: dict) -> None:
    if not settings.cache_enabled:
        return
    with _LOCK:
        _conn().execute(
            """INSERT OR REPLACE INTO query_cache (cache_key, conn_hash, sql, payload, created_at)
               VALUES (?,?,?,?,?)""",
            (cache_key, conn_hash, sql, json.dumps(payload), time.time()),
        )
        _conn().commit()


def cache_invalidate(conn_hash: str) -> None:
    with _LOCK:
        _conn().execute("DELETE FROM query_cache WHERE conn_hash=?", (conn_hash,))
        _conn().commit()
