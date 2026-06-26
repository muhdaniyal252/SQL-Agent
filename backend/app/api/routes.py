"""API routes for the SQL Agent."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api import schemas
from app.core.session import session_store
from app.db.db_manager import db_manager
from app.rag import example_store, schema_indexer
from app.services import query_service
from app.store import metadata_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


def _serialize_tables(schema) -> list[schemas.TableSchema]:
    return [
        schemas.TableSchema(
            name=t.name,
            columns=[
                {
                    "name": c.name,
                    "type": c.type,
                    "nullable": c.nullable,
                    "primary_key": c.primary_key,
                }
                for c in t.columns
            ],
            foreign_keys=t.foreign_keys,
        )
        for t in schema.tables
    ]


@router.post("/connect", response_model=schemas.ConnectResponse)
def connect(req: schemas.ConnectRequest):
    # 1. Validate connectivity.
    ok, message = db_manager.test_connection(req.connection_string)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Connection failed: {message}")

    # 2. Inspect dialect + schema.
    try:
        dialect = db_manager.dialect_of(req.connection_string)
        schema = db_manager.introspect(req.connection_string)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Schema inspection failed: {exc}")

    # 3. Create server-side session (credentials encrypted, never returned).
    session = session_store.create(
        connection_string=req.connection_string,
        dialect=dialect,
        provider=req.provider,
        model=req.model,
        approval_gate=req.approval_gate,
    )

    # 4. Pre-index schema for RAG when large.
    from app.core.config import settings

    mode = "full"
    if schema.table_count > settings.schema_rag_threshold:
        schema_indexer.index_schema(session.conn_hash, schema)
        mode = "rag"

    return schemas.ConnectResponse(
        session_id=session.session_id,
        dialect=dialect,
        table_count=schema.table_count,
        schema_mode=mode,
        tables=_serialize_tables(schema),
    )


@router.post("/query", response_model=schemas.QueryResponse)
def query(req: schemas.QueryRequest):
    try:
        result = query_service.generate_and_run(
            session_id=req.session_id,
            question=req.question,
            conversation_id=req.conversation_id,
            provider_override=req.provider,
            model_override=req.model,
        )
    except query_service.QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@router.post("/execute", response_model=schemas.ExecuteResponse)
def execute(req: schemas.ExecuteRequest):
    try:
        result = query_service.execute_sql(
            session_id=req.session_id,
            sql=req.sql,
            question=req.question,
            conversation_id=req.conversation_id,
        )
    except query_service.QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return result


@router.post("/examples")
def teach(req: schemas.TeachRequest):
    session = session_store.get(req.session_id)
    if session is None:
        raise HTTPException(status_code=400, detail="Unknown or expired session.")
    # Validate the SQL before saving it as a verified example.
    try:
        from app.sql.safety import validate_select_only

        safe_sql = validate_select_only(req.sql, session.dialect)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"Cannot save unsafe SQL: {exc}")
    ex_id = example_store.add_example(session.conn_hash, req.question, safe_sql)
    return {"status": "saved", "example_id": ex_id}


@router.get("/examples")
def list_examples(session_id: str):
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=400, detail="Unknown or expired session.")
    return {"examples": example_store.list_examples(session.conn_hash)}


@router.post("/sync")
def sync_schema(req: schemas.SyncRequest):
    session = session_store.get(req.session_id)
    if session is None:
        raise HTTPException(status_code=400, detail="Unknown or expired session.")
    connection_string = session_store.resolve_connection(req.session_id)
    schema = db_manager.introspect(connection_string)
    schema_indexer.index_schema(session.conn_hash, schema)
    # Invalidate cached results since the schema changed.
    metadata_db.cache_invalidate(session.conn_hash)
    return {
        "status": "synced",
        "table_count": schema.table_count,
        "tables": _serialize_tables(schema),
    }


@router.post("/settings")
def update_settings(req: schemas.SettingsRequest):
    try:
        session = session_store.update_settings(
            req.session_id,
            provider=req.provider,
            model=req.model,
            approval_gate=req.approval_gate,
        )
    except KeyError:
        raise HTTPException(status_code=400, detail="Unknown or expired session.")
    return {
        "status": "updated",
        "provider": session.provider,
        "model": session.model,
        "approval_gate": session.approval_gate,
    }


@router.get("/audit")
def audit(session_id: str, limit: int = 100):
    session = session_store.get(session_id)
    conn_hash = session.conn_hash if session else None
    return {"entries": metadata_db.recent_audit(conn_hash, limit)}


@router.delete("/session/{session_id}")
def disconnect(session_id: str):
    session_store.delete(session_id)
    return {"status": "disconnected"}
