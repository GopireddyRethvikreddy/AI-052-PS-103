"""Tests for student/tutor cancellations and no-show policies."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from src.models.exceptions import ValidationError
from src.services.cancellation_service import CancellationService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def _book_confirmed_session(db, session_id: str = "SES1", start: datetime | None = None):
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    if "T1" not in [t.tutor_id for t in tutor_svc.list_tutors()]:
        tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("1000")))
    try:
        tutor_svc.get_student("S1")
    except Exception:
        register_default_student(db, "S1", grade=10)

    start_dt = start or datetime(2026, 10, 10, 15, 0)
    session_svc.book_direct(
        session_id=session_id,
        student_id="S1",
        tutor_id="T1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=start_dt,
        duration_minutes=60,
    )
    return session_svc.confirm_session(session_id, datetime(2026, 10, 1, 10, 0))


def test_student_cancellation_refund_tiers(db) -> None:
    cancel_svc = CancellationService(db)
    # >24h -> full refund
    s1 = _book_confirmed_session(db, "S_GT24", datetime(2026, 10, 10, 15, 0))
    res1 = cancel_svc.cancel_by_student(s1.session_id, datetime(2026, 10, 9, 10, 0))
    assert res1.refund_amount == Decimal("1000.00")

    # 6-24h -> 50% refund
    s2 = _book_confirmed_session(db, "S_6_24", datetime(2026, 10, 11, 15, 0))
    res2 = cancel_svc.cancel_by_student(s2.session_id, datetime(2026, 10, 11, 3, 0))
    assert res2.refund_amount == Decimal("500.00")

    # <6h -> 0% refund
    s3 = _book_confirmed_session(db, "S_LT6", datetime(2026, 10, 12, 15, 0))
    res3 = cancel_svc.cancel_by_student(s3.session_id, datetime(2026, 10, 12, 12, 0))
    assert res3.refund_amount == Decimal("0.00")


def test_tutor_cancellation_tiers_and_coupon(db) -> None:
    cancel_svc = CancellationService(db)
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)

    # >24h -> reliability -0.1, Rs 0 penalty
    _book_confirmed_session(db, "T_GT24", datetime(2026, 10, 10, 15, 0))
    res1, cpn1 = cancel_svc.cancel_by_tutor("T_GT24", datetime(2026, 10, 9, 10, 0))
    assert res1.penalty_amount == Decimal("0.00")
    assert cpn1 is None
    assert tutor_svc.get_tutor("T1").reliability_score == Decimal("4.70")

    # 6-24h -> reliability -0.3, Rs 200 penalty
    _book_confirmed_session(db, "T_6_24", datetime(2026, 10, 11, 15, 0))
    res2, cpn2 = cancel_svc.cancel_by_tutor("T_6_24", datetime(2026, 10, 11, 3, 0))
    assert res2.penalty_amount == Decimal("200.00")
    assert cpn2 is None
    assert tutor_svc.get_tutor("T1").reliability_score == Decimal("4.40")

    # <6h -> reliability -0.5, Rs 500 penalty, 20% coupon
    _book_confirmed_session(db, "T_LT6", datetime(2026, 10, 12, 15, 0))
    res3, cpn3 = cancel_svc.cancel_by_tutor("T_LT6", datetime(2026, 10, 12, 12, 0))
    assert res3.penalty_amount == Decimal("500.00")
    assert cpn3 is not None
    assert session_svc.get_coupon(cpn3).discount_rate == Decimal("0.20")
    assert tutor_svc.get_tutor("T1").reliability_score == Decimal("3.90")


def test_student_and_tutor_no_show(db) -> None:
    cancel_svc = CancellationService(db)
    tutor_svc = TutorService(db)

    _book_confirmed_session(db, "NS_STU", datetime(2026, 10, 10, 15, 0))
    with pytest.raises(ValidationError):
        cancel_svc.record_student_no_show("NS_STU", waited_minutes=5, event_time=datetime(2026, 10, 10, 15, 5))

    ns_stu = cancel_svc.record_student_no_show("NS_STU", waited_minutes=10, event_time=datetime(2026, 10, 10, 15, 10))
    assert ns_stu.status == "NO_SHOW_STUDENT"
    assert ns_stu.refund_amount == Decimal("0.00")

    _book_confirmed_session(db, "NS_TUT", datetime(2026, 10, 11, 15, 0))
    ns_tut, cpn = cancel_svc.record_tutor_no_show("NS_TUT", event_time=datetime(2026, 10, 11, 15, 5))
    assert ns_tut.status == "NO_SHOW_TUTOR"
    assert ns_tut.penalty_amount == Decimal("500.00")
    assert ns_tut.refund_amount == Decimal("1000.00")
    assert cpn is not None
    assert tutor_svc.get_tutor("T1").reliability_score == Decimal("4.30")
