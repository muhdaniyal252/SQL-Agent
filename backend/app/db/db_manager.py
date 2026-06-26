"""Dynamic database engine management, schema introspection, and execution.

Supports any SQLAlchemy-compatible RDBMS (SQLite, PostgreSQL, MySQL, Oracle,
MSSQL, ...). Engines are cached per connection string so repeated queries reuse
pooled connections.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


@dataclass
class ColumnInfo:
    name: str
    type: str
    nullable: bool = True
    primary_key: bool = False


@dataclass
class TableInfo:
    name: str
    columns: list[ColumnInfo] = field(default_factory=list)
    foreign_keys: list[dict] = field(default_factory=list)

    def to_ddl(self) -> str:
        """Render a compact CREATE-TABLE-like description for LLM prompting."""
        col_lines = []
        for c in self.columns:
            flags = []
            if c.primary_key:
                flags.append("PK")
            if not c.nullable:
                flags.append("NOT NULL")
            suffix = f" [{', '.join(flags)}]" if flags else ""
            col_lines.append(f"  {c.name} {c.type}{suffix}")
        fk_lines = []
        for fk in self.foreign_keys:
            cols = ", ".join(fk.get("constrained_columns", []))
            ref_t = fk.get("referred_table")
            ref_c = ", ".join(fk.get("referred_columns", []))
            fk_lines.append(f"  FK ({cols}) -> {ref_t}({ref_c})")
        body = "\n".join(col_lines + fk_lines)
        return f"TABLE {self.name} (\n{body}\n)"


@dataclass
class SchemaInfo:
    dialect: str
    tables: list[TableInfo] = field(default_factory=list)

    @property
    def table_count(self) -> int:
        return len(self.tables)

    def full_ddl(self) -> str:
        return "\n\n".join(t.to_ddl() for t in self.tables)


class DBManager:
    def __init__(self) -> None:
        self._engines: dict[str, Engine] = {}
        self._lock = threading.RLock()

    def get_engine(self, connection_string: str) -> Engine:
        with self._lock:
            eng = self._engines.get(connection_string)
            if eng is None:
                eng = create_engine(
                    connection_string,
                    pool_pre_ping=True,
                    pool_recycle=1800,
                )
                self._engines[connection_string] = eng
            return eng

    def dialect_of(self, connection_string: str) -> str:
        return self.get_engine(connection_string).dialect.name

    def test_connection(self, connection_string: str) -> tuple[bool, str]:
        """Return (ok, message). Runs a trivial query to validate access."""
        try:
            engine = self.get_engine(connection_string)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True, "Connection successful"
        except Exception as exc:  # noqa: BLE001
            return False, str(exc)

    def introspect(self, connection_string: str) -> SchemaInfo:
        engine = self.get_engine(connection_string)
        inspector = inspect(engine)
        tables: list[TableInfo] = []
        for table_name in inspector.get_table_names():
            try:
                pk_cols = set(
                    inspector.get_pk_constraint(table_name).get("constrained_columns", [])
                )
                columns = [
                    ColumnInfo(
                        name=col["name"],
                        type=str(col["type"]),
                        nullable=col.get("nullable", True),
                        primary_key=col["name"] in pk_cols,
                    )
                    for col in inspector.get_columns(table_name)
                ]
                fks = inspector.get_foreign_keys(table_name)
                tables.append(TableInfo(name=table_name, columns=columns, foreign_keys=fks))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to introspect table %s: %s", table_name, exc)
        return SchemaInfo(dialect=engine.dialect.name, tables=tables)

    def run_query(self, connection_string: str, sql: str) -> dict:
        """Execute a (read-only) SQL query and return columns + rows.

        No row cap is applied — full result sets are returned by design.
        """
        engine = self.get_engine(connection_string)
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            columns = list(result.keys())
            rows = [list(row) for row in result.fetchall()]
        return {
            "columns": columns,
            "rows": _json_safe_rows(rows),
            "row_count": len(rows),
        }

    def dispose(self, connection_string: str) -> None:
        with self._lock:
            eng = self._engines.pop(connection_string, None)
            if eng is not None:
                eng.dispose()


def _json_safe_rows(rows: list[list]) -> list[list]:
    """Coerce non-JSON-serializable values (datetime, Decimal, bytes) to str."""
    import datetime
    import decimal

    def conv(v):
        if v is None or isinstance(v, (str, int, float, bool)):
            return v
        if isinstance(v, decimal.Decimal):
            return float(v)
        if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
            return v.isoformat()
        if isinstance(v, bytes):
            try:
                return v.decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                return str(v)
        return str(v)

    return [[conv(v) for v in row] for row in rows]


# module-level singleton
db_manager = DBManager()
