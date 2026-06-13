"""API endpoint tests for the FastAPI application."""

import os
from collections.abc import Generator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Tests should not depend on a developer's local .env values.
os.environ["DEBUG"] = "false"

from app.database import Base, get_db
from app.main import app
from app.models import Course, Enrollment, Student
from app.services import nlp_to_sql


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite database for each API test."""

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
        python_course = Course(name="Python Foundations", category="Programming")
        web_course = Course(name="Web Development", category="Programming")
        student_one = Student(name="Aarav Sharma", grade="8")
        student_two = Student(name="Mia Johnson", grade="9")

        session.add_all([python_course, web_course, student_one, student_two])
        session.flush()

        # One Python enrollment in 2024 should be counted by the sample query.
        session.add_all(
            [
                Enrollment(
                    student_id=student_one.id,
                    course_id=python_course.id,
                    enrolled_at=datetime(2024, 1, 15, tzinfo=timezone.utc),
                ),
                Enrollment(
                    student_id=student_two.id,
                    course_id=web_course.id,
                    enrolled_at=datetime(2024, 2, 10, tzinfo=timezone.utc),
                ),
            ]
        )
        session.commit()

        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def client(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Return a TestClient that uses the in-memory test database."""

    def override_get_db() -> Generator[Session, None, None]:
        """Yield the test database session instead of the app database."""

        yield db_session

    # Keep endpoint tests deterministic and avoid external Gemini API calls.
    monkeypatch.setattr(nlp_to_sql, "_generate_sql_with_gemini", lambda _question: None)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_post_query_returns_generated_sql_and_result(client: TestClient) -> None:
    """POST /query should generate SQL, execute it, and return the count."""

    response = client.post(
        "/query",
        json={"question": "How many students enrolled in Python courses in 2024?"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["question"] == "How many students enrolled in Python courses in 2024?"
    assert data["generated_sql"].lower().startswith("select")
    assert "students" in data["generated_sql"].lower()
    assert data["result"] == 1
    assert isinstance(data["execution_time_ms"], float)


def test_get_stats_returns_query_analytics(client: TestClient) -> None:
    """GET /stats should summarize queries stored by previous requests."""

    client.post(
        "/query",
        json={"question": "How many students enrolled in Python courses in 2024?"},
    )

    response = client.get("/stats")

    assert response.status_code == 200
    data = response.json()
    assert data["total_queries"] == 1
    assert "students" in data["common_keywords"]
    assert data["slowest_query"]["sql"].lower().startswith("select")
    assert data["slowest_query"]["execution_time_ms"] >= 0
