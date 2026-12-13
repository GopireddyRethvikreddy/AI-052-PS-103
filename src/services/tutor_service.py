"""Tutor and Student registration and persistence service."""

from __future__ import annotations

import json
from datetime import datetime, time
from decimal import Decimal

from src.database.db import Database
from src.models.exceptions import NotFoundError, ValidationError
from src.models.student import Student
from src.models.tutor import (
    DAY_NAME_TO_INDEX,
    AvailabilitySlot,
    Tutor,
    grade_to_band,
)


def parse_availability_string(raw: str) -> list[AvailabilitySlot]:
    """Parse availability string like 'MON 18:00-21:00;WED 16:00-20:00' into slots."""
    if not raw or not raw.strip():
        raise ValidationError("weekly_availability cannot be empty")
    slots: list[AvailabilitySlot] = []
    for part in raw.split(";"):
        token = part.strip()
        if not token:
            continue
        pieces = token.split()
        if len(pieces) != 2 or "-" not in pieces[1]:
            raise ValidationError(f"Invalid availability slot format: {token!r}")
        day_key = pieces[0].upper()
        if day_key not in DAY_NAME_TO_INDEX:
            raise ValidationError(f"Invalid weekday in availability: {pieces[0]!r}")
        start_str, end_str = pieces[1].split("-", 1)
        try:
            start_t = time.fromisoformat(start_str.strip())
            end_t = time.fromisoformat(end_str.strip())
        except ValueError as exc:
            raise ValidationError(f"Invalid time in availability slot: {token!r}") from exc
        slots.append(
            AvailabilitySlot(
                day_of_week=DAY_NAME_TO_INDEX[day_key],
                start_time=start_t,
                end_time=end_t,
            )
        )
    return slots


class TutorService:
    """Manages tutor and student registration, lookup, and state updates."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def register_tutor(self, tutor: Tutor) -> Tutor:
        """Persist a validated Tutor record into SQLite."""
        subjects_norm = [s.strip().lower() for s in tutor.subjects if s.strip()]
        bands_norm = [grade_to_band(b) for b in tutor.grade_bands]
        langs_norm = [l.strip().lower() for l in tutor.languages if l.strip()]
        if not subjects_norm or not langs_norm:
            raise ValidationError("Tutor must have valid non-empty subjects and languages")

        avail_json = json.dumps([slot.to_dict() for slot in tutor.weekly_availability])
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tutors (
                    tutor_id, name, subjects, grade_bands, languages,
                    hourly_rate, weekly_availability, rating, reliability_score,
                    rating_count, is_demoted, demotion_direct_sessions_completed,
                    is_suspended, suspended_until, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tutor_id) DO UPDATE SET
                    name = excluded.name,
                    subjects = excluded.subjects,
                    grade_bands = excluded.grade_bands,
                    languages = excluded.languages,
                    hourly_rate = excluded.hourly_rate,
                    weekly_availability = excluded.weekly_availability
                """,
                (
                    tutor.tutor_id,
                    tutor.name,
                    json.dumps(subjects_norm),
                    json.dumps(bands_norm),
                    json.dumps(langs_norm),
                    str(tutor.hourly_rate),
                    avail_json,
                    str(tutor.rating),
                    str(tutor.reliability_score),
                    tutor.rating_count,
                    int(tutor.is_demoted),
                    tutor.demotion_direct_sessions_completed,
                    int(tutor.is_suspended),
                    tutor.suspended_until.isoformat() if tutor.suspended_until else None,
                    tutor.created_at.isoformat(),
                ),
            )
        return self.get_tutor(tutor.tutor_id)

    def register_student(self, student: Student) -> Student:
        """Persist a validated Student record into SQLite."""
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO students (student_id, name, grade, preferred_language, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(student_id) DO UPDATE SET
                    name = excluded.name,
                    grade = excluded.grade,
                    preferred_language = excluded.preferred_language
                """,
                (
                    student.student_id,
                    student.name,
                    student.grade,
                    student.preferred_language.strip().lower(),
                    student.created_at.isoformat(),
                ),
            )
        return self.get_student(student.student_id)

    def get_tutor(self, tutor_id: str) -> Tutor:
        """Fetch a tutor by ID or raise NotFoundError."""
        row = self.db.connect().execute(
            "SELECT * FROM tutors WHERE tutor_id = ?", (tutor_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Tutor {tutor_id!r} not found")
        return self._row_to_tutor(row)

    def get_student(self, student_id: str) -> Student:
        """Fetch a student by ID or raise NotFoundError."""
        row = self.db.connect().execute(
            "SELECT * FROM students WHERE student_id = ?", (student_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Student {student_id!r} not found")
        return Student(
            student_id=row["student_id"],
            name=row["name"],
            grade=int(row["grade"]),
            preferred_language=row["preferred_language"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def list_tutors(self) -> list[Tutor]:
        """Return all registered tutors ordered by tutor_id."""
        rows = self.db.connect().execute(
            "SELECT * FROM tutors ORDER BY tutor_id ASC"
        ).fetchall()
        return [self._row_to_tutor(row) for row in rows]

    @staticmethod
    def _row_to_tutor(row) -> Tutor:
        slots = [AvailabilitySlot.from_dict(item) for item in json.loads(row["weekly_availability"])]
        return Tutor(
            tutor_id=row["tutor_id"],
            name=row["name"],
            subjects=json.loads(row["subjects"]),
            grade_bands=json.loads(row["grade_bands"]),
            languages=json.loads(row["languages"]),
            hourly_rate=Decimal(row["hourly_rate"]),
            weekly_availability=slots,
            rating=Decimal(row["rating"]),
            reliability_score=Decimal(row["reliability_score"]),
            rating_count=int(row["rating_count"]),
            is_demoted=bool(row["is_demoted"]),
            demotion_direct_sessions_completed=int(row["demotion_direct_sessions_completed"]),
            is_suspended=bool(row["is_suspended"]),
            suspended_until=(
                datetime.fromisoformat(row["suspended_until"])
                if row["suspended_until"]
                else None
            ),
            created_at=datetime.fromisoformat(row["created_at"]),
        )
