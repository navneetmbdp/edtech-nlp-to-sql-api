"""Tests for natural-language to SQL generation."""

import pytest
from fastapi import HTTPException

from app.services import nlp_to_sql


def test_rule_based_student_count_query(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fallback generator should handle the assessment example question."""

    monkeypatch.setattr(nlp_to_sql, "_generate_sql_with_gemini", lambda _question: None)

    sql, params = nlp_to_sql.generate_sql_from_question(
        "How many students enrolled in Python courses in 2024?"
    )

    assert sql.lower().startswith("select")
    assert "count(distinct students.id)" in sql.lower()
    assert "join enrollments" in sql.lower()
    assert "join courses" in sql.lower()
    assert "lower(courses.name) like :course_name" in sql.lower()
    assert "strftime('%Y', enrollments.enrolled_at) = :year" in sql
    assert params == {"course_name": "%python%", "year": "2024"}


def test_rule_based_list_courses_query(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fallback generator should support simple course listing questions."""

    monkeypatch.setattr(nlp_to_sql, "_generate_sql_with_gemini", lambda _question: None)

    sql, params = nlp_to_sql.generate_sql_from_question("Show me all courses")

    assert sql == "SELECT id, name, category FROM courses ORDER BY name"
    assert params == {}


def test_unknown_question_returns_clear_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unsupported fallback questions should raise a readable HTTP error."""

    monkeypatch.setattr(nlp_to_sql, "_generate_sql_with_gemini", lambda _question: None)

    with pytest.raises(HTTPException) as exc_info:
        nlp_to_sql.generate_sql_from_question("Which teacher has the best rating?")

    assert exc_info.value.status_code == 400
    assert "Could not convert" in exc_info.value.detail


def test_gemini_sql_is_used_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    """If Gemini returns safe SQL, the public service should use it."""

    monkeypatch.setattr(
        nlp_to_sql,
        "_generate_sql_with_gemini",
        lambda _question: "SELECT COUNT(*) FROM students",
    )

    sql, params = nlp_to_sql.generate_sql_from_question("How many students exist?")

    assert sql == "SELECT COUNT(*) FROM students"
    assert params == {}


def test_gemini_fallback_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    """If Gemini is unavailable, the service should fall back to rule-based SQL."""

    monkeypatch.setattr(nlp_to_sql, "_generate_sql_with_gemini", lambda _question: None)

    sql, params = nlp_to_sql.generate_sql_from_question(
        "How many students enrolled in Python courses in 2024?"
    )

    assert sql.lower().startswith("select")
    assert params["course_name"] == "%python%"
    assert params["year"] == "2024"


def test_clean_llm_sql_removes_markdown_fences() -> None:
    """Gemini cleanup should return SQL only when a model adds code fences."""

    raw_response = "```sql\nSELECT id, name FROM students;\n```"

    assert nlp_to_sql._clean_llm_sql(raw_response) == "SELECT id, name FROM students"
