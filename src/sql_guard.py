"""Read-only SQL guardrail blocking DML/DDL/multi-statement injection and enforcing LIMIT."""

from __future__ import annotations

import re

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|ATTACH|DETACH|COPY|PRAGMA|EXEC|CALL)\b",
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

    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise UnsafeSQLError("Only read-only SELECT or WITH queries are allowed.")

    if FORBIDDEN_KEYWORDS.search(cleaned):
        raise UnsafeSQLError("Query contains forbidden write/DDL/system keyword.")

    if not re.search(r"\bLIMIT\s+\d+\b", cleaned, flags=re.IGNORECASE):
        cleaned = f"{cleaned} LIMIT {max_limit}"

    return cleaned
