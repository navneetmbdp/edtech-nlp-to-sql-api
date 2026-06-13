"""SQL validation and execution service."""

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import QueryLog

logger = logging.getLogger(__name__)

BLOCKED_SQL_WORDS = {
    "delete",
    "drop",
    "update",
    "insert",
    "alter",
    "truncate",
    "create",
    "replace",
}


@dataclass(frozen=True)
class SQLExecutionResult:
    """Structured result returned after a SQL query is executed."""

    rows: list[dict[str, Any]]
    formatted_result: Any
    execution_time_ms: float


def validate_select_sql(sql: str) -> None:
    """Reject SQL that is not a read-only SELECT statement."""

    compact_sql = sql.strip().lower()

    if not compact_sql.startswith("select"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only SELECT queries are allowed.",
        )

    if ";" in compact_sql.rstrip(";"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Multiple SQL statements are not allowed.",
        )

    tokens = set(re.findall(r"\b[a-z_]+\b", compact_sql))
    blocked_tokens = tokens.intersection(BLOCKED_SQL_WORDS)
    if blocked_tokens:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsafe SQL keyword detected: {sorted(blocked_tokens)[0]}",
        )


def format_query_result(rows: list[dict[str, Any]]) -> Any:
    """Return scalar, single-row, or multi-row results in a friendly shape."""

    if not rows:
        return []

    if len(rows) == 1:
        first_row = rows[0]
        if len(first_row) == 1:
            return next(iter(first_row.values()))
        return first_row

    return rows


def execute_select_query(
    db: Session,
    question: str,
    sql: str,
    params: dict[str, Any],
) -> SQLExecutionResult:
    """Validate, execute, time, and log a generated SELECT query."""

    validate_select_sql(sql)
    start_time = time.perf_counter()

    try:
        result = db.execute(text(sql), params)
        rows = [dict(row) for row in result.mappings().all()]
        execution_time_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # Store query history so the analytics endpoint can summarize usage.
        query_log = QueryLog(
            question=question,
            generated_sql=sql,
            execution_time_ms=execution_time_ms,
        )
        db.add(query_log)
        db.commit()

    except SQLAlchemyError as exc:
        logger.exception("Database query failed")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to execute generated SQL.",
        ) from exc

    logger.info("Executed natural-language query in %.2f ms", execution_time_ms)

    return SQLExecutionResult(
        rows=rows,
        formatted_result=format_query_result(rows),
        execution_time_ms=execution_time_ms,
    )
