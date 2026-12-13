"""Tests for reliability clamping, recovery, and 30-day suspension."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from src.services.cancellation_service import CancellationService
from src.services.reliability_service import ReliabilityService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def test_reliability_clamped_0_to_5(db) -> None:
    tutor_svc = TutorService(db)
    rel_svc = ReliabilityService(db)
    tutor_svc.register_tutor(make_tutor("T1", reliability_score=Decimal("4.98")))

    new_high = rel_svc.adjust_reliability("T1", Decimal("0.05"), "TEST_HIGH", datetime(2026, 10, 1, 10, 0))
    assert new_high == Decimal("5.00")

    new_low = rel_svc.adjust_reliability("T1", Decimal("-6.00"), "TEST_LOW", datetime(2026, 10, 1, 11, 0))
    assert new_low == Decimal("0.00")


def test_three_cancellations_under_6h_within_30_days_suspends_14_days(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    cancel_svc = CancellationService(db)

    tutor_svc.register_tutor(make_tutor("T1"))
    register_default_student(db, "S1", grade=10)

    # Book 4 sessions: 3 will be cancelled <6h, 4th is already confirmed and must be honoured
    for i in range(1, 5):
        start = datetime(2026, 10, 5 + i, 18, 0)
        session_svc.book_direct(f"S{i}", "S1", "T1", "mathematics", 10, "english", start, 60)
        session_svc.confirm_session(f"S{i}", start - timedelta(days=1))

    for i in range(1, 4):
        start = datetime(2026, 10, 5 + i, 18, 0)
        cancel_svc.cancel_by_tutor(f"S{i}", start - timedelta(hours=2))

    tutor = tutor_svc.get_tutor("T1")
    assert tutor.is_suspended is True
    assert tutor.suspended_until == datetime(2026, 10, 8, 16, 0) + timedelta(days=14)

    # Existing confirmed session S4 can still be completed
    completed = session_svc.complete_session("S4", datetime(2026, 10, 9, 19, 0))
    assert completed.status == "COMPLETED"
