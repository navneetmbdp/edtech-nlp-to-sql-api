"""Analytics service for query history statistics."""

import logging
import re
from collections import Counter

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import QueryLog
from app.schemas import SlowestQuery, StatsResponse

logger = logging.getLogger(__name__)

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "many",
    "me",
    "of",
    "on",
    "show",
    "the",
    "to",
    "with",
}


def get_common_keywords(questions: list[str]) -> list[str]:
    """Calculate the most common meaningful words from stored questions."""

    words: list[str] = []
    for question in questions:
        words.extend(
            word
            for word in re.findall(r"\b[a-zA-Z]{3,}\b", question.lower())
            if word not in STOP_WORDS
        )

    return [word for word, _count in Counter(words).most_common(5)]


def get_query_stats(db: Session) -> StatsResponse:
    """Return total queries, common keywords, and slowest query details."""

    try:
        total_queries = db.scalar(select(func.count(QueryLog.id))) or 0
        questions = db.scalars(select(QueryLog.question)).all()
        slowest = db.scalar(
            select(QueryLog).order_by(desc(QueryLog.execution_time_ms)).limit(1)
        )
    except SQLAlchemyError as exc:
        logger.exception("Failed to load query analytics")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load query statistics.",
        ) from exc

    slowest_query = None
    if slowest:
        slowest_query = SlowestQuery(
            sql=slowest.generated_sql,
            execution_time_ms=slowest.execution_time_ms,
        )

    return StatsResponse(
        total_queries=total_queries,
        common_keywords=get_common_keywords(list(questions)),
        slowest_query=slowest_query,
    )
