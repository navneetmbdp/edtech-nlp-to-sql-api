"""Natural-language to SQL conversion service with Gemini support."""

import logging
import re
from typing import Any

from fastapi import HTTPException, status

from app.config import get_settings

logger = logging.getLogger(__name__)

SCHEMA_DESCRIPTION = """
Database: SQLite

Tables:
1. students
   - id INTEGER PRIMARY KEY
   - name TEXT
   - grade TEXT
   - created_at DATETIME

2. courses
   - id INTEGER PRIMARY KEY
   - name TEXT
   - category TEXT

3. enrollments
   - id INTEGER PRIMARY KEY
   - student_id INTEGER REFERENCES students(id)
   - course_id INTEGER REFERENCES courses(id)
   - enrolled_at DATETIME

Relationships:
- students.id = enrollments.student_id
- courses.id = enrollments.course_id
"""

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


def _extract_year(question: str) -> str | None:
    """Return a four-digit year from the question when one is present."""

    match = re.search(r"\b(20\d{2})\b", question)
    return match.group(1) if match else None


def _build_gemini_prompt(question: str) -> str:
    """Create the prompt sent to Gemini for SQL generation."""

    return f"""
You are an expert SQLite SQL generator for an EdTech database.

{SCHEMA_DESCRIPTION}

Rules:
- Return SQL only.
- Generate exactly one SELECT query.
- Use only the tables and columns listed above.
- You may use COUNT, SUM, AVG, GROUP BY, ORDER BY, and JOIN.
- Do not generate DELETE, DROP, UPDATE, INSERT, ALTER, TRUNCATE, CREATE, or REPLACE.
- Do not include Markdown, code fences, comments, or explanations.
- For year filters on enrolled_at, use SQLite strftime('%Y', enrollments.enrolled_at).

Question: {question}
""".strip()


def _clean_llm_sql(response_text: str) -> str:
    """Remove common LLM formatting so only SQL remains."""

    cleaned = response_text.strip()

    fenced_match = re.search(r"```(?:sql)?\s*(.*?)```", cleaned, re.DOTALL)
    if fenced_match:
        cleaned = fenced_match.group(1).strip()

    cleaned = re.sub(r"^\s*sql\s*:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = " ".join(cleaned.split())
    return cleaned.rstrip(";").strip()


def _looks_like_safe_select(sql: str) -> bool:
    """Perform a quick safety check before accepting Gemini output."""

    compact_sql = sql.strip().lower()
    if not compact_sql.startswith("select"):
        return False

    if ";" in compact_sql:
        return False

    tokens = set(re.findall(r"\b[a-z_]+\b", compact_sql))
    return not tokens.intersection(BLOCKED_SQL_WORDS)


def _generate_sql_with_gemini(question: str) -> str | None:
    """Ask Gemini to produce a SELECT query, returning None on failure."""

    settings = get_settings()
    if not settings.gemini_api_key:
        return None

    try:
        import google.generativeai as genai

        genai.configure(api_key=settings.gemini_api_key)
        model = genai.GenerativeModel(settings.gemini_model)
        response = model.generate_content(
            _build_gemini_prompt(question),
            generation_config={
                "temperature": 0,
                "max_output_tokens": 512,
            },
        )
        generated_sql = _clean_llm_sql(response.text or "")

    except Exception as exc:
        logger.warning("Gemini SQL generation failed; using fallback. Error: %s", exc)
        return None

    if not generated_sql or not _looks_like_safe_select(generated_sql):
        logger.warning("Gemini returned unsafe or empty SQL; using fallback.")
        return None

    return generated_sql


def _generate_sql_with_rules(question: str) -> tuple[str, dict[str, Any]]:
    """Convert common assessment questions into SQL without an LLM.

    This small fallback keeps the API useful when Gemini is unavailable, the API
    key is missing, or the model returns an invalid response.
    """

    normalized = question.lower().strip()
    params: dict[str, Any] = {}
    year = _extract_year(normalized)

    if "how many" in normalized and "student" in normalized:
        sql = """
            SELECT COUNT(DISTINCT students.id) AS student_count
            FROM students
            JOIN enrollments ON students.id = enrollments.student_id
            JOIN courses ON courses.id = enrollments.course_id
        """
        filters: list[str] = []

        if "python" in normalized:
            filters.append("LOWER(courses.name) LIKE :course_name")
            params["course_name"] = "%python%"

        if year:
            filters.append("strftime('%Y', enrollments.enrolled_at) = :year")
            params["year"] = year

        if filters:
            sql = f"{sql} WHERE {' AND '.join(filters)}"

        return " ".join(sql.split()), params

    if "course" in normalized and ("list" in normalized or "show" in normalized):
        return (
            "SELECT id, name, category FROM courses ORDER BY name",
            params,
        )

    if "student" in normalized and ("list" in normalized or "show" in normalized):
        return (
            "SELECT id, name, grade, created_at FROM students ORDER BY name",
            params,
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            "Could not convert this question into SQL yet. Try asking about "
            "student counts, listing students, or listing courses."
        ),
    )


def generate_sql_from_question(question: str) -> tuple[str, dict[str, Any]]:
    """Convert a natural-language question into SQL and execution parameters.

    Gemini is used first when GEMINI_API_KEY is configured. If Gemini is not
    available, the function falls back to a simple rule-based implementation.
    """

    gemini_sql = _generate_sql_with_gemini(question)
    if gemini_sql:
        # Gemini returns a complete SELECT query, so no extra parameters are used.
        return gemini_sql, {}

    return _generate_sql_with_rules(question)
