"""Pydantic schemas used by API requests and responses."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QueryRequest(BaseModel):
    """Request body for asking a natural-language database question."""

    question: str = Field(
        min_length=3,
        max_length=500,
        description="Natural-language question to convert into SQL.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "question": "How many students enrolled in Python courses in 2024?"
            }
        }
    )


class QueryResponse(BaseModel):
    """Response returned after SQL generation and execution."""

    question: str
    generated_sql: str
    result: Any
    execution_time_ms: float

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "question": "How many students enrolled in Python courses in 2024?",
                "generated_sql": "SELECT COUNT(DISTINCT students.id) ...",
                "result": 4,
                "execution_time_ms": 8.42,
            }
        }
    )


class SlowestQuery(BaseModel):
    """Details about the slowest query recorded by the API."""

    sql: str | None = None
    execution_time_ms: float | None = None


class StatsResponse(BaseModel):
    """Aggregated analytics for all natural-language queries."""

    total_queries: int
    common_keywords: list[str]
    slowest_query: SlowestQuery | None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_queries": 100,
                "common_keywords": ["python", "students", "courses"],
                "slowest_query": {
                    "sql": "SELECT COUNT(*) FROM students",
                    "execution_time_ms": 1200.0,
                },
            }
        }
    )
