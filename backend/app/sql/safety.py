"""AST-based SQL safety validation using SQLGlot.

Enforces SELECT-only access regardless of dialect:
  * Exactly one statement (no stacked queries).
  * The statement must be a SELECT (a leading WITH/CTE that resolves to a
    SELECT is allowed).
  * No DML/DDL/DCL constructs anywhere in the tree.
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp

# Expression types that imply a write / side effect anywhere in the tree.
# Resolved defensively by name so that class renames across sqlglot versions
# (e.g. Truncate vs TruncateTable) can never break import — the keyword check
# below is the robust primary guard regardless.
_FORBIDDEN_EXPRESSION_NAMES = [
    "Insert", "Update", "Delete", "Drop", "Create", "Alter",
    "TruncateTable", "Truncate", "Merge", "Grant",
]
_FORBIDDEN_EXPRESSIONS = tuple(
    getattr(exp, name) for name in _FORBIDDEN_EXPRESSION_NAMES if hasattr(exp, name)
)

# Dangerous statement keywords sqlglot may parse as Command / anonymous.
_FORBIDDEN_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "DROP", "CREATE", "ALTER", "TRUNCATE",
    "MERGE", "GRANT", "REVOKE", "CALL", "EXEC", "EXECUTE", "REPLACE",
    "ATTACH", "DETACH", "PRAGMA", "VACUUM", "COPY", "SET", "USE", "COMMIT",
    "ROLLBACK", "BEGIN", "LOCK",
}


class UnsafeQueryError(ValueError):
    """Raised when a query is not a safe, read-only SELECT."""


def _to_sqlglot_dialect(dialect: str | None) -> str | None:
    if not dialect:
        return None
    mapping = {
        "postgresql": "postgres",
        "mssql": "tsql",
        "oracle": "oracle",
        "mysql": "mysql",
        "sqlite": "sqlite",
    }
    return mapping.get(dialect.lower(), dialect.lower())


def validate_select_only(sql: str, dialect: str | None = None) -> str:
    """Validate and return the trimmed SQL, or raise UnsafeQueryError."""
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise UnsafeQueryError("Empty query.")

    sg_dialect = _to_sqlglot_dialect(dialect)

    try:
        statements = sqlglot.parse(cleaned, read=sg_dialect)
    except Exception as exc:  # noqa: BLE001
        raise UnsafeQueryError(f"Could not parse SQL: {exc}") from exc

    statements = [s for s in statements if s is not None]
    if len(statements) == 0:
        raise UnsafeQueryError("No statement found.")
    if len(statements) > 1:
        raise UnsafeQueryError("Multiple statements are not allowed; submit a single SELECT.")

    stmt = statements[0]

    # Keyword-level check for anything sqlglot represents as a raw command.
    head = cleaned.lstrip().split(None, 1)[0].upper()
    if head in _FORBIDDEN_KEYWORDS:
        raise UnsafeQueryError(f"Only SELECT queries are allowed (got '{head}').")

    # The top-level statement must be a SELECT (or a CTE wrapping a SELECT).
    if not isinstance(stmt, (exp.Select, exp.Subquery, exp.Union)):
        # `WITH ... SELECT` parses to a Select with a `with` arg, so the above
        # generally covers CTEs. Anything else is rejected.
        raise UnsafeQueryError("Only SELECT queries are allowed.")

    # Deep scan for any forbidden write expression.
    for node in stmt.walk():
        expr = node[0] if isinstance(node, tuple) else node
        if isinstance(expr, _FORBIDDEN_EXPRESSIONS):
            raise UnsafeQueryError(
                f"Disallowed operation detected: {type(expr).__name__}."
            )
        if isinstance(expr, exp.Command):
            raise UnsafeQueryError(
                f"Disallowed command detected: {str(expr)[:40]}."
            )

    return cleaned
