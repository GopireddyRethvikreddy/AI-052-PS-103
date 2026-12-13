"""Tests for weekly payout tiers, carry-forward, and Section 194J TDS."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from src.services.payout_service import PayoutService, commission_rate_for_sessions
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def test_commission_tiers_at_week_close() -> None:
    assert commission_rate_for_sessions(0) == Decimal("0.25")
    assert commission_rate_for_sessions(9) == Decimal("0.25")
    assert commission_rate_for_sessions(10) == Decimal("0.20")
    assert commission_rate_for_sessions(24) == Decimal("0.20")
    assert commission_rate_for_sessions(25) == Decimal("0.15")


def test_weekly_payout_tier_20_percent_and_wednesday_date(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    payout_svc = PayoutService(db)

    tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("1000")))
    register_default_student(db, "S1", grade=10)

    # Complete 10 sessions in week 2026-10-05..2026-10-11 -> 20% commission
    for i in range(10):
        day_offset = i % 7
        hour = 10 + (i // 7) * 2
        start = datetime(2026, 10, 5, hour, 0) + timedelta(days=day_offset)
        session_svc.book_direct(f"W1_{i}", "S1", "T1", "mathematics", 10, "english", start, 60)
        session_svc.confirm_session(f"W1_{i}", start - timedelta(hours=2))
        session_svc.complete_session(f"W1_{i}", start + timedelta(hours=1))

    payout = payout_svc.calculate_weekly_payout("T1", date(2026, 10, 5))
    assert payout.week_start == date(2026, 10, 5)
    assert payout.week_end == date(2026, 10, 11)
    assert payout.payout_date == date(2026, 10, 14)  # Wednesday
    assert payout.completed_sessions == 10
    assert payout.commission_rate == Decimal("0.20")
    assert payout.gross_earnings == Decimal("10000.00")
    assert payout.commission_amount == Decimal("2000.00")
    assert payout.net_payout == Decimal("8000.00")
    assert payout.status == "PAID"
