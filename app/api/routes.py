"""API routes for natural-language querying and basic analytics."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import QueryRequest, QueryResponse, StatsResponse
from app.services.analytics import get_query_stats
from app.services.nlp_to_sql import generate_sql_from_question
from app.services.sql_executor import execute_select_query

router = APIRouter(tags=["queries"])


@router.post("/query", response_model=QueryResponse)
def query_database(
    payload: QueryRequest,
    db: Session = Depends(get_db),
) -> QueryResponse:
    """Convert a plain-English question to SQL, execute it, and log it."""

    generated_sql, params = generate_sql_from_question(payload.question)
    execution = execute_select_query(
        db=db,
        question=payload.question,
        sql=generated_sql,
        params=params,
    )

    return QueryResponse(
        question=payload.question,
        generated_sql=generated_sql,
        result=execution.formatted_result,
        execution_time_ms=execution.execution_time_ms,
    )


@router.get("/stats", response_model=StatsResponse)
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    """Return simple analytics for previously executed questions."""

    return get_query_stats(db)
