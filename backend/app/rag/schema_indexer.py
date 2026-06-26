"""Schema indexing and retrieval (Schema RAG).

For small databases (<= SCHEMA_RAG_THRESHOLD tables) the full schema DDL is
injected into the prompt. For large databases each table is embedded as a
document, and only the tables most relevant to the question are retrieved.

A per-connection timestamp tracks staleness so the scheduler can refresh
indexes older than SCHEMA_SYNC_DAYS.
"""
from __future__ import annotations

import logging
import threading
import time

from app.core.config import settings
from app.db.db_manager import SchemaInfo, db_manager
from app.rag.vector_client import schema_collection

logger = logging.getLogger(__name__)

# conn_hash -> last successful index time (epoch seconds)
_INDEXED_AT: dict[str, float] = {}
_LOCK = threading.RLock()


def index_schema(conn_hash: str, schema: SchemaInfo) -> None:
    """(Re)build the per-table vector index for a connection."""
    col = schema_collection(conn_hash)
    # Wipe and rebuild to stay consistent with the live schema.
    try:
        existing = col.get().get("ids", [])
        if existing:
            col.delete(ids=existing)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not clear schema index: %s", exc)

    ids, docs, metas = [], [], []
    for t in schema.tables:
        col_names = ", ".join(c.name for c in t.columns)
        ids.append(t.name)
        docs.append(f"Table {t.name} with columns: {col_names}")
        metas.append({"table": t.name, "ddl": t.to_ddl()})
    if ids:
        col.upsert(ids=ids, documents=docs, metadatas=metas)

    with _LOCK:
        _INDEXED_AT[conn_hash] = time.time()
    logger.info("Indexed %d tables for conn %s", len(ids), conn_hash[:8])


def is_stale(conn_hash: str) -> bool:
    with _LOCK:
        last = _INDEXED_AT.get(conn_hash)
    if last is None:
        return True
    age_days = (time.time() - last) / 86400.0
    return age_days >= settings.schema_sync_days


def mark_indexed(conn_hash: str) -> None:
    with _LOCK:
        _INDEXED_AT[conn_hash] = time.time()


def build_schema_context(
    conn_hash: str, schema: SchemaInfo, question: str
) -> tuple[str, str]:
    """Return (schema_text, mode) for prompting.

    mode is "full" for small schemas or "rag" when only relevant tables are
    selected via semantic retrieval.
    """
    if schema.table_count <= settings.schema_rag_threshold:
        return schema.full_ddl(), "full"

    # RAG mode: ensure the index exists, then retrieve the most relevant tables.
    if is_stale(conn_hash):
        index_schema(conn_hash, schema)

    col = schema_collection(conn_hash)
    try:
        count = col.count()
    except Exception:  # noqa: BLE001
        count = 0
    if count == 0:
        index_schema(conn_hash, schema)
        count = col.count()

    top_k = min(settings.schema_rag_top_k, count)
    res = col.query(query_texts=[question], n_results=top_k)
    metadatas = (res.get("metadatas") or [[]])[0]
    ddls = [m.get("ddl", "") for m in metadatas if m.get("ddl")]
    return "\n\n".join(ddls), "rag"
