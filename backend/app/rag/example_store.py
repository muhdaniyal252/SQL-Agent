"""Few-shot example store ("Teach the Agent").

Stores verified (question, SQL) pairs per connection hash and retrieves the
semantically closest examples for a new question.
"""
from __future__ import annotations

import hashlib
import logging

from app.core.config import settings
from app.rag.vector_client import examples_collection

logger = logging.getLogger(__name__)


def _example_id(question: str, sql: str) -> str:
    return hashlib.sha256(f"{question}||{sql}".encode("utf-8")).hexdigest()[:32]


def add_example(conn_hash: str, question: str, sql: str) -> str:
    """Save a verified question/SQL pair. Returns the example id."""
    col = examples_collection(conn_hash)
    ex_id = _example_id(question, sql)
    col.upsert(
        ids=[ex_id],
        documents=[question],
        metadatas=[{"question": question, "sql": sql}],
    )
    logger.info("Stored verified example %s for conn %s", ex_id, conn_hash[:8])
    return ex_id


def query_examples(conn_hash: str, question: str, top_k: int | None = None) -> list[dict]:
    """Return up to top_k closest (question, sql) examples for the question."""
    top_k = top_k or settings.example_top_k
    col = examples_collection(conn_hash)
    try:
        count = col.count()
    except Exception:  # noqa: BLE001
        count = 0
    if count == 0:
        return []
    res = col.query(query_texts=[question], n_results=min(top_k, count))
    metadatas = (res.get("metadatas") or [[]])[0]
    return [{"question": m.get("question", ""), "sql": m.get("sql", "")} for m in metadatas]


def list_examples(conn_hash: str) -> list[dict]:
    col = examples_collection(conn_hash)
    res = col.get()
    return [
        {"question": m.get("question", ""), "sql": m.get("sql", "")}
        for m in (res.get("metadatas") or [])
    ]
