"""Autonomous schema-sync scheduler.

Periodically re-indexes schemas for active sessions whose cached index has
aged past SCHEMA_SYNC_DAYS. Manual sync is also available via POST /api/sync.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import settings
from app.core.session import session_store
from app.db.db_manager import db_manager
from app.rag import schema_indexer

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def _sync_stale_schemas() -> None:
    seen: set[str] = set()
    # Iterate over a snapshot of active sessions.
    for session_id in list(session_store._sessions.keys()):  # noqa: SLF001
        session = session_store.get(session_id)
        if session is None or session.conn_hash in seen:
            continue
        seen.add(session.conn_hash)
        if not schema_indexer.is_stale(session.conn_hash):
            continue
        try:
            conn = session_store.resolve_connection(session_id)
            schema = db_manager.introspect(conn)
            if schema.table_count > settings.schema_rag_threshold:
                schema_indexer.index_schema(session.conn_hash, schema)
            else:
                schema_indexer.mark_indexed(session.conn_hash)
            logger.info("Auto-synced schema for conn %s", session.conn_hash[:8])
        except Exception as exc:  # noqa: BLE001
            logger.warning("Auto-sync failed for conn %s: %s", session.conn_hash[:8], exc)


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(daemon=True)
    _scheduler.add_job(
        _sync_stale_schemas,
        "interval",
        hours=settings.schema_sync_interval_hours,
        id="schema_sync",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info(
        "Schema-sync scheduler started (every %dh, staleness %dd)",
        settings.schema_sync_interval_hours,
        settings.schema_sync_days,
    )


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
