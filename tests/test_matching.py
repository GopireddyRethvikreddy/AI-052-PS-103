"""Tests for deterministic tutor matching, filtering, ranking, and tie-breaking."""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal

from src.models.tutor import AvailabilitySlot
from src.services.matching_service import MatchingService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def test_matching_filters_subject_grade_language_availability(db) -> None:
    tutor_svc = TutorService(db)
    matching = MatchingService(db)
    register_default_student(db, "S1", grade=10)

    # Wrong subject
    tutor_svc.register_tutor(make_tutor("T1", subjects=["physics"]))
    # Wrong grade band
    tutor_svc.register_tutor(make_tutor("T2", grade_bands=["1-5"]))
    # Wrong language
    tutor_svc.register_tutor(make_tutor("T3", languages=["tamil"]))
    # Unavailable on Monday 18:00-19:00
    tutor_svc.register_tutor(
        make_tutor("T4", slots=[AvailabilitySlot(1, time(9, 0), time(21, 0))])
    )
    # Eligible
    tutor_svc.register_tutor(make_tutor("T5"))

    res = matching.find_best_tutor(
        request_id="R1",
        student_id="S1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 18, 0),
        duration_minutes=60,
    )
    assert res.status == "MATCHED"
    assert res.selected_tutor is not None
    assert res.selected_tutor.tutor_id == "T5"


def test_ranking_formula_with_rate_penalty(db) -> None:
    tutor_svc = TutorService(db)
    matching = MatchingService(db)
    register_default_student(db, "S1", grade=10)

    # Cheapest rate = 500 -> penalty 0; score = 4.5*10 + 4.0*5 - 0 = 65.0
    tutor_svc.register_tutor(
        make_tutor("T1", hourly_rate=Decimal("500"), rating=Decimal("4.50"), reliability_score=Decimal("4.00"))
    )
    # Rate = 800 -> penalty (800-500)/100 = 3.0; score = 4.8*10 + 4.2*5 - 3 = 48 + 21 - 3 = 66.0
    tutor_svc.register_tutor(
        make_tutor("T2", hourly_rate=Decimal("800"), rating=Decimal("4.80"), reliability_score=Decimal("4.20"))
    )

    res = matching.find_best_tutor(
        request_id="R1",
        student_id="S1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 10, 0),
        duration_minutes=60,
    )
    assert res.selected_tutor.tutor_id == "T2"
    assert res.selected_score == Decimal("66.0000")


def test_tie_break_fewer_weekly_sessions_then_lower_id(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    matching = MatchingService(db)
    register_default_student(db, "S1", grade=10)

    # Identical score tutors
    tutor_svc.register_tutor(make_tutor("T2"))
    tutor_svc.register_tutor(make_tutor("T1"))

    # Give T1 a session earlier in the same week
    session_svc.book_direct(
        session_id="SES0",
        student_id="S1",
        tutor_id="T1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 10, 0),
        duration_minutes=60,
    )

    res = matching.find_best_tutor(
        request_id="R2",
        student_id="S1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 6, 10, 0),
        duration_minutes=60,
    )
    # T2 has 0 sessions this week vs T1's 1 session -> T2 wins
    assert res.selected_tutor.tutor_id == "T2"


def test_conflicting_session_excludes_tutor(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    matching = MatchingService(db)
    register_default_student(db, "S1", grade=10)

    tutor_svc.register_tutor(make_tutor("T1"))
    session_svc.book_direct(
        session_id="SES0",
        student_id="S1",
        tutor_id="T1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 18, 0),
        duration_minutes=60,
    )

    res = matching.find_best_tutor(
        request_id="R1",
        student_id="S1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 18, 30),
        duration_minutes=30,
    )
    assert res.status == "UNMATCHED"
    assert res.selected_tutor is None
