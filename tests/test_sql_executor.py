"""Tests for SQL validation and execution services."""

import os
from collections.abc import Generator
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Tests should not depend on a developer's local .env values.
os.environ["DEBUG"] = "false"

from app.database import Base
from app.models import Course, Enrollment, QueryLog, Student
from app.services.sql_executor import execute_select_query, validate_select_sql


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a small in-memory database for SQL executor tests."""

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as session:
        course = Course(name="Python Foundations", category="Programming")
        student = Student(name="Aarav Sharma", grade="8")
        session.add_all([course, student])
        session.flush()
        session.add(
            Enrollment(
                student_id=student.id,
                course_id=course.id,
                enrolled_at=datetime(2024, 1, 15, tzinfo=timezone.utc),
            )
        )
        session.commit()

        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_validate_select_sql_allows_safe_select() -> None:
    """A normal SELECT query should pass validation without raising."""

    validate_select_sql("SELECT id, name FROM students ORDER BY name")


@pytest.mark.parametrize(
    "unsafe_sql, blocked_word",
    [
        ("DELETE FROM students", "only select"),
        ("DROP TABLE students", "only select"),
        ("UPDATE students SET name = 'Bad'", "only select"),
        ("INSERT INTO students (name) VALUES ('Bad')", "only select"),
        ("ALTER TABLE students ADD COLUMN email TEXT", "only select"),
        ("TRUNCATE TABLE students", "only select"),
        ("SELECT * FROM students; DELETE FROM students", "multiple"),
    ],
)
def test_validate_select_sql_blocks_unsafe_queries(
    unsafe_sql: str,
    blocked_word: str,
) -> None:
    """Unsafe SQL statements and multi-statement SQL should be rejected."""

    with pytest.raises(HTTPException) as exc_info:
        validate_select_sql(unsafe_sql)

    assert exc_info.value.status_code == 400
    assert blocked_word in exc_info.value.detail.lower()


def test_validate_select_sql_blocks_keyword_inside_select() -> None:
    """Blocked SQL keywords should be rejected even if SQL starts with SELECT."""

    with pytest.raises(HTTPException) as exc_info:
        validate_select_sql("SELECT * FROM students WHERE name = 'drop'")

    assert exc_info.value.status_code == 400
    assert "unsafe sql keyword" in exc_info.value.detail.lower()


def test_execute_select_query_returns_scalar_and_logs_query(
    db_session: Session,
) -> None:
    """The executor should run safe SQL, format scalar results, and log history."""

    execution = execute_select_query(
        db=db_session,
        question="How many students are enrolled?",
        sql="SELECT COUNT(*) AS total_students FROM students",
        params={},
    )

    query_logs = db_session.scalars(select(QueryLog)).all()

    assert execution.formatted_result == 1
    assert execution.rows == [{"total_students": 1}]
    assert execution.execution_time_ms >= 0
    assert len(query_logs) == 1
    assert query_logs[0].generated_sql == "SELECT COUNT(*) AS total_students FROM students"


def test_execute_select_query_returns_multiple_rows(db_session: Session) -> None:
    """The executor should return a list when a query has multiple rows."""

    db_session.add(Student(name="Mia Johnson", grade="9"))
    db_session.commit()

    execution = execute_select_query(
        db=db_session,
        question="Show students",
        sql="SELECT name, grade FROM students ORDER BY name",
        params={},
    )

    assert execution.formatted_result == [
        {"name": "Aarav Sharma", "grade": "8"},
        {"name": "Mia Johnson", "grade": "9"},
    ]
