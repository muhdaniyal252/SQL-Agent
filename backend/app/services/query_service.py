"""Query orchestration service.

Ties together the session, few-shot examples, schema grounding, LLM generation,
SELECT-only validation, the SQL cache, execution (with one self-correction
retry), audit logging, and conversation memory.

Caching policy: we cache the **generated SQL** (the NL->SQL result) keyed by the
connection + question + conversation context. We never cache result *data* —
every execution runs live against the database, so results are always fresh even
if the underlying data changed. A repeated question therefore skips the LLM but
still re-queries the database.

Flow:
  resolve session -> few-shot lookup -> schema context ->
  (SQL cache hit? reuse SQL : LLM generate + validate + cache SQL) ->
  validate -> (approval gate) -> execute live (self-correct once) ->
  audit -> record conversation turn.
"""
from __future__ import annotations

import hashlib
import json
import logging

from app.core.config import settings
from app.core.session import Session, session_store
from app.db.db_manager import db_manager
from app.llm import prompts, provider
from app.rag import example_store, schema_indexer
from app.services.conversation import conversation_store
from app.sql.safety import UnsafeQueryError, validate_select_only
from app.store import metadata_db

logger = logging.getLogger(__name__)


class QueryError(Exception):
    """User-facing query error."""


def _normalize(text: str) -> str:
    return " ".join((text or "").lower().split())


def _history_fingerprint(history: list[dict]) -> str:
    """Stable fingerprint of prior turns so a cached SQL is only reused when the
    conversation context that produced it is identical (correct for follow-ups)."""
    items = [(t.get("question", ""), t.get("sql", "")) for t in history]
    return hashlib.sha256(json.dumps(items, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _sql_cache_key(conn_hash: str, question: str, history: list[dict]) -> str:
    raw = f"{conn_hash}::{_normalize(question)}::{_history_fingerprint(history)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _summarize(result: dict) -> str:
    return f"{result['row_count']} rows, columns: {', '.join(result['columns'][:6])}"


def _execute(connection_string: str, sql: str) -> dict:
    """Run a (validated) SQL query live. Results are never cached."""
    result = db_manager.run_query(connection_string, sql)
    return {
        "columns": result["columns"],
        "rows": result["rows"],
        "row_count": result["row_count"],
        "cached": False,  # results are always fresh
    }


def generate_and_run(
    *,
    session_id: str,
    question: str,
    conversation_id: str | None = None,
    provider_override: str | None = None,
    model_override: str | None = None,
) -> dict:
    session = session_store.get(session_id)
    if session is None:
        raise QueryError("Unknown or expired session. Please reconnect.")
    connection_string = session_store.resolve_connection(session_id)

    prov = provider_override or session.provider
    model = model_override or session.model

    # 1. Schema grounding (full vs RAG).
    schema = db_manager.introspect(connection_string)
    schema_text, mode = schema_indexer.build_schema_context(
        session.conn_hash, schema, question
    )

    # 2. Few-shot examples + conversation history.
    examples = example_store.query_examples(session.conn_hash, question)
    history = conversation_store.history(conversation_id)

    # 3. Obtain SQL: reuse cached SQL for this question/context, else generate.
    sql, explanation, chart, sql_cached = _get_or_generate_sql(
        session=session, session_id=session_id, question=question,
        schema=schema, schema_text=schema_text, examples=examples,
        history=history, prov=prov, model=model,
    )

    response = {
        "sql": sql,
        "explanation": explanation,
        "chart": chart,
        "schema_mode": mode,
        "provider": prov,
        "model": model,
        "examples_used": len(examples),
        "sql_cached": sql_cached,
    }

    # 4. Approval gate: stop here for review (no execution yet).
    if session.approval_gate:
        response.update({"pending_approval": True, "data": None})
        metadata_db.write_audit(
            session_id=session_id, conn_hash=session.conn_hash, question=question,
            sql=sql, status="awaiting_approval", provider=prov, model=model,
        )
        return response

    # 5. Auto-run: always execute live, with one self-correction retry.
    data, final_sql = _run_with_self_correction(
        connection_string=connection_string, sql=sql, question=question,
        dialect=schema.dialect, schema_text=schema_text, examples=examples,
        history=history, prov=prov, model=model,
    )

    # If self-correction changed the SQL, refresh the cached query for next time.
    if settings.cache_enabled and final_sql != sql:
        _cache_sql(session.conn_hash, question, history, final_sql, explanation, chart)

    response["sql"] = final_sql
    response.update({"pending_approval": False, "data": data})

    conversation_store.add_turn(conversation_id, question, final_sql, _summarize(data))
    metadata_db.write_audit(
        session_id=session_id, conn_hash=session.conn_hash, question=question,
        sql=final_sql, status="ok", row_count=data["row_count"], provider=prov, model=model,
    )
    return response


def _cache_sql(conn_hash, question, history, sql, explanation, chart) -> None:
    key = _sql_cache_key(conn_hash, question, history)
    metadata_db.cache_put(
        key, conn_hash, sql, {"sql": sql, "explanation": explanation, "chart": chart}
    )


def _get_or_generate_sql(
    *, session, session_id, question, schema, schema_text, examples, history, prov, model,
) -> tuple[str, str, dict | None, bool]:
    """Return (sql, explanation, chart, sql_cached)."""
    key = _sql_cache_key(session.conn_hash, question, history)

    # Try the SQL cache first (saves an LLM call). Re-validate before trusting it
    # in case the schema changed since it was cached.
    if settings.cache_enabled:
        cached = metadata_db.cache_get(key)
        if cached and cached.get("sql"):
            try:
                sql = validate_select_only(cached["sql"], schema.dialect)
                return sql, cached.get("explanation", ""), cached.get("chart"), True
            except UnsafeQueryError:
                logger.info("Cached SQL failed re-validation; regenerating.")

    # Generate fresh via the LLM.
    messages = prompts.build_messages(
        question=question, dialect=schema.dialect, schema_text=schema_text,
        examples=examples, history=history,
    )
    try:
        llm_out = provider.generate(prov, model, messages)
    except Exception as exc:  # noqa: BLE001
        metadata_db.write_audit(
            session_id=session_id, conn_hash=session.conn_hash, question=question,
            sql=None, status="llm_error", error=str(exc), provider=prov, model=model,
        )
        raise QueryError(f"LLM generation failed: {exc}") from exc

    try:
        sql = validate_select_only(llm_out["sql"], schema.dialect)
    except UnsafeQueryError as exc:
        metadata_db.write_audit(
            session_id=session_id, conn_hash=session.conn_hash, question=question,
            sql=llm_out.get("sql"), status="rejected", error=str(exc), provider=prov, model=model,
        )
        raise QueryError(f"Generated query was rejected: {exc}") from exc

    explanation = llm_out["explanation"]
    chart = llm_out["chart"]
    if settings.cache_enabled:
        _cache_sql(session.conn_hash, question, history, sql, explanation, chart)
    return sql, explanation, chart, False


def _run_with_self_correction(
    *, connection_string, sql, question, dialect, schema_text,
    examples, history, prov, model,
) -> tuple[dict, str]:
    """Execute sql live; on a DB error, ask the LLM for one corrected query."""
    try:
        return _execute(connection_string, sql), sql
    except Exception as first_error:  # noqa: BLE001
        logger.info("Query failed, attempting one self-correction: %s", first_error)
        retry_messages = prompts.build_messages(
            question=question, dialect=dialect, schema_text=schema_text,
            examples=examples, history=history,
            correction_error=str(first_error), previous_sql=sql,
        )
        try:
            corrected = provider.generate(prov, model, retry_messages)
            corrected_sql = validate_select_only(corrected["sql"], dialect)
            return _execute(connection_string, corrected_sql), corrected_sql
        except Exception as second_error:  # noqa: BLE001
            raise QueryError(
                f"Query failed. Original error: {first_error}. "
                f"Self-correction also failed: {second_error}"
            ) from second_error


def execute_sql(
    *,
    session_id: str,
    sql: str,
    question: str | None = None,
    conversation_id: str | None = None,
) -> dict:
    """Run a user-supplied / approved SQL string live after safety validation."""
    session = session_store.get(session_id)
    if session is None:
        raise QueryError("Unknown or expired session. Please reconnect.")
    connection_string = session_store.resolve_connection(session_id)

    try:
        safe_sql = validate_select_only(sql, session.dialect)
    except UnsafeQueryError as exc:
        metadata_db.write_audit(
            session_id=session_id, conn_hash=session.conn_hash, question=question,
            sql=sql, status="rejected", error=str(exc),
        )
        raise QueryError(f"Query rejected: {exc}") from exc

    try:
        data = _execute(connection_string, safe_sql)
    except Exception as exc:  # noqa: BLE001
        metadata_db.write_audit(
            session_id=session_id, conn_hash=session.conn_hash, question=question,
            sql=safe_sql, status="error", error=str(exc),
        )
        raise QueryError(f"Execution failed: {exc}") from exc

    if question:
        conversation_store.add_turn(conversation_id, question, safe_sql, _summarize(data))
    metadata_db.write_audit(
        session_id=session_id, conn_hash=session.conn_hash, question=question,
        sql=safe_sql, status="ok", row_count=data["row_count"],
    )
    return {"sql": safe_sql, "data": data}
