"""Read-only SQL guardrail blocking DML/DDL/file-access/comment injection and clamping LIMIT."""

from __future__ import annotations

import re

FORBIDDEN_KEYWORDS = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|ATTACH|DETACH|COPY|PRAGMA|EXEC|CALL|"
    r"VACUUM|ANALYZE|EXPLAIN|SET|EXPORT|IMPORT|INSTALL|LOAD|"
    r"READ_TEXT|READ_BLOB|READ_CSV|READ_CSV_AUTO|READ_PARQUET|READ_JSON|READ_JSON_AUTO|"
    r"GLOB|GETENV|CURRENT_SETTING|INFORMATION_SCHEMA|PG_CATALOG|"
    r"SQLITE_MASTER|SQLITE_SCHEMA|SQLITE_TEMP_MASTER|SQLITE_SCAN|POSTGRES_SCAN|MYSQL_SCAN|"
    r"DUCKDB_\w+|PRAGMA_\w+"
    r")\b",
    re.IGNORECASE,
)


class UnsafeSQLError(ValueError):
    """Raised when a SQL query violates read-only governance rules."""


def validate_and_enforce_limit(sql: str, max_limit: int = 100) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise UnsafeSQLError("SQL query cannot be empty.")

    if ";" in cleaned:
        raise UnsafeSQLError("Multi-statement SQL is blocked.")

    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise UnsafeSQLError("SQL comments are blocked.")

    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise UnsafeSQLError("Only read-only SELECT or WITH queries are allowed.")

    if FORBIDDEN_KEYWORDS.search(cleaned):
        raise UnsafeSQLError("Query contains forbidden write/DDL/system/file-access keyword.")

    return f"SELECT * FROM ({cleaned}) AS _guarded_subquery LIMIT {max_limit}"
