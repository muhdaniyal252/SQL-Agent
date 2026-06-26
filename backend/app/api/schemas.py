"""Pydantic request/response models for the API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ConnectRequest(BaseModel):
    connection_string: str = Field(..., description="SQLAlchemy connection URL")
    provider: str | None = Field(None, description="gemini | openai | anthropic")
    model: str | None = None
    approval_gate: bool = False


class TableSchema(BaseModel):
    name: str
    columns: list[dict]
    foreign_keys: list[dict] = []


class ConnectResponse(BaseModel):
    session_id: str
    dialect: str
    table_count: int
    schema_mode: str  # "full" or "rag"
    tables: list[TableSchema]


class QueryRequest(BaseModel):
    session_id: str
    question: str
    conversation_id: str | None = None
    provider: str | None = None
    model: str | None = None


class ResultData(BaseModel):
    columns: list[str]
    rows: list[list]
    row_count: int
    cached: bool = False


class QueryResponse(BaseModel):
    sql: str
    explanation: str = ""
    # Plotly figure spec ({traces, layout}) with data fields referencing result
    # column names, or null when no chart is appropriate.
    chart: dict | None = None
    schema_mode: str | None = None
    provider: str | None = None
    model: str | None = None
    examples_used: int = 0
    sql_cached: bool = False  # the generated SQL was reused; data is still live
    pending_approval: bool = False
    data: ResultData | None = None


class ExecuteRequest(BaseModel):
    session_id: str
    sql: str
    question: str | None = None
    conversation_id: str | None = None


class ExecuteResponse(BaseModel):
    sql: str
    data: ResultData


class TeachRequest(BaseModel):
    session_id: str
    question: str
    sql: str


class SyncRequest(BaseModel):
    session_id: str


class SettingsRequest(BaseModel):
    session_id: str
    provider: str | None = None
    model: str | None = None
    approval_gate: bool | None = None
