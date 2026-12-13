"""Shared pytest fixtures for AI-052-PS-103 tests."""

from __future__ import annotations

from datetime import time
from decimal import Decimal

import pytest

from src.database.db import Database
from src.models.student import Student
from src.models.tutor import AvailabilitySlot, Tutor
from src.services.tutor_service import TutorService


@pytest.fixture
def db() -> Database:
    """Provide a fresh in-memory SQLite database for each test."""
    database = Database(":memory:")
    database.initialize()
    yield database
    database.close()


def make_tutor(
    tutor_id: str = "T1",
    name: str = "Tutor One",
    subjects: list[str] | None = None,
    grade_bands: list[str] | None = None,
    languages: list[str] | None = None,
    hourly_rate: Decimal = Decimal("500"),
    slots: list[AvailabilitySlot] | None = None,
    rating: Decimal = Decimal("4.50"),
    reliability_score: Decimal = Decimal("4.80"),
) -> Tutor:
    """Factory helper for creating Tutor instances in tests."""
    return Tutor(
        tutor_id=tutor_id,
        name=name,
        subjects=subjects or ["mathematics"],
        grade_bands=grade_bands or ["9-10"],
        languages=languages or ["english"],
        hourly_rate=hourly_rate,
        weekly_availability=slots
        or [
            AvailabilitySlot(d, time(9, 0), time(22, 0))
            for d in range(7)
        ],
        rating=rating,
        reliability_score=reliability_score,
    )


def register_default_student(db: Database, student_id: str = "S1", grade: int = 10) -> Student:
    """Register and return a default test student."""
    svc = TutorService(db)
    return svc.register_student(
        Student(student_id=student_id, name=f"Student {student_id}", grade=grade, preferred_language="english")
    )
