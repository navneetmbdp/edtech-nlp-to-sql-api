"""Seed script for populating the local EdTech SQLite database."""

from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import Course, Enrollment, Student


def seed_database(db: Session) -> None:
    """Insert deterministic sample students, courses, and enrollments."""

    # Clear dependent rows first so repeated seed runs remain predictable.
    db.execute(delete(Enrollment))
    db.execute(delete(Student))
    db.execute(delete(Course))

    students = [
        Student(name="Aarav Sharma", grade="8"),
        Student(name="Mia Johnson", grade="9"),
        Student(name="Liam Brown", grade="10"),
        Student(name="Sophia Davis", grade="8"),
        Student(name="Noah Wilson", grade="11"),
        Student(name="Emma Martinez", grade="9"),
        Student(name="Ethan Anderson", grade="10"),
        Student(name="Olivia Thomas", grade="12"),
        Student(name="Lucas Moore", grade="11"),
        Student(name="Ava Taylor", grade="12"),
    ]

    courses = [
        Course(name="Python Foundations", category="Programming"),
        Course(name="Advanced Python", category="Programming"),
        Course(name="Data Science Basics", category="Data Science"),
        Course(name="Web Development", category="Programming"),
        Course(name="Machine Learning Intro", category="AI"),
    ]

    db.add_all(students)
    db.add_all(courses)
    db.flush()

    enrollment_specs = [
        (0, 0, 2024, 1, 15),
        (1, 0, 2024, 2, 10),
        (2, 1, 2024, 3, 5),
        (3, 2, 2024, 3, 21),
        (4, 3, 2024, 4, 8),
        (5, 4, 2024, 4, 16),
        (6, 1, 2024, 5, 2),
        (7, 0, 2024, 5, 28),
        (8, 2, 2024, 6, 9),
        (9, 4, 2024, 6, 18),
        (0, 3, 2023, 8, 12),
        (1, 2, 2023, 9, 14),
        (2, 0, 2023, 10, 3),
        (3, 1, 2023, 11, 19),
        (4, 4, 2023, 12, 1),
        (5, 0, 2025, 1, 7),
        (6, 2, 2025, 2, 13),
        (7, 3, 2025, 3, 20),
        (8, 1, 2025, 4, 11),
        (9, 0, 2025, 5, 6),
    ]

    enrollments = [
        Enrollment(
            student_id=students[student_index].id,
            course_id=courses[course_index].id,
            enrolled_at=datetime(year, month, day, tzinfo=timezone.utc),
        )
        for student_index, course_index, year, month, day in enrollment_specs
    ]

    db.add_all(enrollments)
    db.commit()


def main() -> None:
    """Create tables and seed the database."""

    init_db()
    with SessionLocal() as db:
        seed_database(db)


if __name__ == "__main__":
    main()
