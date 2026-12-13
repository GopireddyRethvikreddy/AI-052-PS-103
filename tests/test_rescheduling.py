"""Tests for free vs paid rescheduling rules."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from src.services.cancellation_service import CancellationService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def test_free_reschedule_max_two_per_chain(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    cancel_svc = CancellationService(db)

    tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("1000")))
    register_default_student(db, "S1", grade=10)

    session_svc.book_direct(
        session_id="SES1",
        student_id="S1",
        tutor_id="T1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 10, 15, 0),
        duration_minutes=60,
    )
    session_svc.confirm_session("SES1", datetime(2026, 10, 1, 10, 0))

    # 1st free reschedule (>12h before, within 7 days, same tutor)
    s1, is_free1 = cancel_svc.reschedule(
        "SES1",
        new_start=datetime(2026, 10, 12, 15, 0),
        requested_at=datetime(2026, 10, 9, 10, 0),
    )
    assert is_free1 is True
    assert s1.free_reschedule_count == 1

    # 2nd free reschedule
    s2, is_free2 = cancel_svc.reschedule(
        "SES1",
        new_start=datetime(2026, 10, 14, 15, 0),
        requested_at=datetime(2026, 10, 10, 10, 0),
    )
    assert is_free2 is True
    assert s2.free_reschedule_count == 2

    # 3rd reschedule -> exceeds max 2 free -> cancel + new booking
    s3, is_free3 = cancel_svc.reschedule(
        "SES1",
        new_start=datetime(2026, 10, 16, 15, 0),
        requested_at=datetime(2026, 10, 12, 10, 0),
        new_session_id="SES1_NEW",
    )
    assert is_free3 is False
    assert s3.session_id == "SES1_NEW"
    assert session_svc.get_session("SES1").status == "CANCELLED_STUDENT"
