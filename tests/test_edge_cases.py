"""Dedicated automated tests for all 12 explicit edge cases and validation boundaries."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest

from src.engine.command_processor import CommandProcessor
from src.models.coupon import Coupon
from src.models.exceptions import DuplicateEventError, InvalidStateTransitionError, ValidationError
from src.models.package import Package
from src.models.tutor import AvailabilitySlot, Tutor
from src.services.cancellation_service import CancellationService
from src.services.matching_service import MatchingService
from src.services.payout_service import PayoutService
from src.services.pricing_service import PricingService
from src.services.rating_service import RatingService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


# Edge Cases 1, 2, 3: Identical scores, identical weekly sessions, lower tutor ID tie-break
def test_edge_case_1_2_3_identical_score_and_weekly_sessions_lower_id_wins(db) -> None:
    tutor_svc = TutorService(db)
    matching = MatchingService(db)
    register_default_student(db, "S1", grade=10)

    tutor_svc.register_tutor(make_tutor("T10"))
    tutor_svc.register_tutor(make_tutor("T02"))
    tutor_svc.register_tutor(make_tutor("T05"))

    res = matching.find_best_tutor(
        "REQ_TIE", "S1", "mathematics", 10, "english", datetime(2026, 10, 5, 10, 0), 60
    )
    assert res.selected_tutor is not None
    assert res.selected_tutor.tutor_id == "T02"


# Edge Case 4: Session request at 20:30 weekday with exactly 3 eligible tutors -> no surge
def test_edge_case_4_exactly_3_eligible_tutors_at_2030_no_surge(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    register_default_student(db, "S1", grade=10)

    for tid in ("T1", "T2", "T3"):
        tutor_svc.register_tutor(make_tutor(tid, hourly_rate=Decimal("800")))

    # Monday 20:30, 30 min (ends 21:00)
    sess = session_svc.book_from_request(
        session_id="SES_2030",
        request_id="REQ_2030",
        student_id="S1",
        subject="mathematics",
        grade=10,
        language="english",
        start_dt=datetime(2026, 10, 5, 20, 30),
        duration_minutes=30,
    )
    assert sess is not None
    assert sess.surge_applied is False
    assert sess.final_price == Decimal("400.00")


# Edge Case 5: Reschedule exactly 12 hours before start -> NOT eligible for free reschedule
def test_edge_case_5_reschedule_exactly_12h_not_free(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    cancel_svc = CancellationService(db)

    tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("1000")))
    register_default_student(db, "S1", grade=10)

    start_dt = datetime(2026, 10, 10, 18, 0)
    session_svc.book_direct("SES12", "S1", "T1", "mathematics", 10, "english", start_dt, 60)
    session_svc.confirm_session("SES12", datetime(2026, 10, 1, 10, 0))

    new_sess, is_free = cancel_svc.reschedule(
        "SES12",
        new_start=datetime(2026, 10, 11, 18, 0),
        requested_at=datetime(2026, 10, 10, 6, 0),  # Exactly 12.0 hours before
        new_session_id="SES12_NEW",
    )
    assert is_free is False
    assert new_sess.session_id == "SES12_NEW"
    # Old session cancelled with 6-24h rule (50% refund)
    old = session_svc.get_session("SES12")
    assert old.status == "CANCELLED_STUDENT"
    assert old.refund_amount == Decimal("500.00")


# Edge Case 6: Annual payout crosses Rs 30,000 mid-week -> 10% TDS on full crossing payout
def test_edge_case_6_annual_payout_crosses_30000(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    payout_svc = PayoutService(db)

    tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("4000")))
    register_default_student(db, "S1", grade=10)

    # Week 1: 9 sessions @ 4000 = 36,000 gross, 25% comm = 9,000 -> 27,000 eligible (<30,000 -> 0 TDS)
    for i in range(9):
        start = datetime(2026, 10, 5, 10 + (i // 5) * 2, 0) + timedelta(days=i % 5)
        session_svc.book_direct(f"W1_{i}", "S1", "T1", "mathematics", 10, "english", start, 60)
        session_svc.confirm_session(f"W1_{i}", start - timedelta(hours=2))
        session_svc.complete_session(f"W1_{i}", start + timedelta(hours=1))

    p1 = payout_svc.calculate_weekly_payout("T1", date(2026, 10, 5))
    assert p1.eligible_payout_before_tds == Decimal("27000.00")
    assert p1.tds_amount == Decimal("0.00")
    assert p1.net_payout == Decimal("27000.00")

    # Week 2: 2 sessions @ 4000 = 8,000 gross, 25% comm = 2,000 -> 6,000 eligible (27k+6k=33k > 30k)
    for i in range(2):
        start = datetime(2026, 10, 12, 10, 0) + timedelta(days=i)
        session_svc.book_direct(f"W2_{i}", "S1", "T1", "mathematics", 10, "english", start, 60)
        session_svc.confirm_session(f"W2_{i}", start - timedelta(hours=2))
        session_svc.complete_session(f"W2_{i}", start + timedelta(hours=1))

    p2 = payout_svc.calculate_weekly_payout("T1", date(2026, 10, 12))
    assert p2.eligible_payout_before_tds == Decimal("6000.00")
    assert p2.tds_amount == Decimal("600.00")  # 10% on full crossing payout
    assert p2.net_payout == Decimal("5400.00")


# Edge Case 7: Package expires with a booking after expiry -> rejected
def test_edge_case_7_package_expires_with_booking_after_expiry(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    tutor_svc.register_tutor(make_tutor("T1"))
    register_default_student(db, "S1", grade=10)

    purchased = datetime(2026, 8, 1, 10, 0)
    pkg = session_svc.create_package("PKG_EXP", "S1", "T1", 8, purchased)
    after_expiry = purchased + timedelta(days=61)

    with pytest.raises(ValidationError):
        session_svc.book_direct(
            "SES_AFTER", "S1", "T1", "mathematics", 10, "english", after_expiry, 60, package_id=pkg.package_id
        )


# Edge Case 8: Rating falls below 3.5 on the 10th rating -> demoted
def test_edge_case_8_rating_falls_below_3_5_on_tenth_rating(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    rating_svc = RatingService(db)

    tutor_svc.register_tutor(make_tutor("T1"))
    register_default_student(db, "S1", grade=10)

    # First 9 ratings: 4,4,4,4,4,4,4,3,3 -> sum=34/9=3.78 (>=3.5, count<10)
    scores = [4, 4, 4, 4, 4, 4, 4, 3, 3, 1]  # 10th rating drops sum to 35/10 = 3.50? Wait: 34+0? Let's make 10th drop < 3.5:
    scores = [4, 4, 4, 4, 3, 3, 4, 4, 3, 1]  # 9th avg = 33/9=3.67; 10th avg = 34/10=3.40 < 3.50!
    base = datetime(2026, 9, 1, 10, 0)
    for idx, sc in enumerate(scores):
        sid = f"R10_{idx}"
        st = base + timedelta(days=idx)
        session_svc.book_direct(sid, "S1", "T1", "mathematics", 10, "english", st, 60)
        session_svc.confirm_session(sid, st - timedelta(hours=1))
        session_svc.complete_session(sid, st + timedelta(hours=1))
        avg, demoted = rating_svc.submit_rating(sid, sc, st + timedelta(hours=2))
        if idx < 9:
            assert demoted is False

    assert avg == Decimal("3.40")
    assert demoted is True


# Edge Cases 9 & 10: Rs 499 payout carried forward; next week's tier independent
def test_edge_case_9_10_499_payout_carried_forward_and_next_week_tier_independent(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    payout_svc = PayoutService(db)

    # Hourly rate 665.33 -> 1 session * 0.75 = 499.00 (< 500 -> carried forward)
    tutor_svc.register_tutor(make_tutor("T1", hourly_rate=Decimal("665.33")))
    register_default_student(db, "S1", grade=10)

    st1 = datetime(2026, 10, 5, 10, 0)
    session_svc.book_direct("CF_1", "S1", "T1", "mathematics", 10, "english", st1, 60)
    session_svc.confirm_session("CF_1", st1 - timedelta(hours=1))
    session_svc.complete_session("CF_1", st1 + timedelta(hours=1))

    p1 = payout_svc.calculate_weekly_payout("T1", date(2026, 10, 5))
    assert p1.eligible_payout_before_tds == Decimal("499.00")
    assert p1.status == "CARRIED_FORWARD"
    assert p1.net_payout == Decimal("0.00")
    assert p1.carried_forward_out == Decimal("499.00")

    # Week 2: 10 completed sessions -> tier must be 20% (not affected by carry-forward)
    for i in range(10):
        st = datetime(2026, 10, 12, 10 + (i // 7) * 2, 0) + timedelta(days=i % 7)
        session_svc.book_direct(f"CF2_{i}", "S1", "T1", "mathematics", 10, "english", st, 60)
        session_svc.confirm_session(f"CF2_{i}", st - timedelta(hours=1))
        session_svc.complete_session(f"CF2_{i}", st + timedelta(hours=1))

    p2 = payout_svc.calculate_weekly_payout("T1", date(2026, 10, 12))
    assert p2.completed_sessions == 10
    assert p2.commission_rate == Decimal("0.20")
    assert p2.carried_forward_in == Decimal("499.00")
    assert p2.status == "PAID"


# Edge Cases 11 & 12: Rs 110 session with coupon cannot go below Rs 100
def test_edge_case_11_12_110_session_with_coupon_floor_100() -> None:
    svc = PricingService()
    coupon = Coupon("CPN_FLOOR", "S1", Decimal("0.20"), datetime(2026, 10, 1, 10, 0))
    res = svc.calculate_price(
        hourly_rate=Decimal("220"),
        duration_minutes=30,
        start_dt=datetime(2026, 10, 10, 10, 0),
        eligible_tutor_count=1,
        coupon=coupon,
    )
    assert res.base_price == Decimal("110.00")
    assert res.final_price == Decimal("100.00")


# Additional validation & boundary tests
def test_validation_invalid_tutor_duration_overlap_duplicate_and_state(db, tmp_path) -> None:
    # Invalid duration
    with pytest.raises(ValidationError):
        PricingService().calculate_price(Decimal("500"), 25, datetime(2026, 10, 5, 10, 0), 1)

    # Overlapping availability
    with pytest.raises(ValidationError):
        Tutor(
            tutor_id="T_OV",
            name="Overlap",
            subjects=["math"],
            grade_bands=["9-10"],
            languages=["english"],
            hourly_rate=Decimal("500"),
            weekly_availability=[
                AvailabilitySlot(0, time(10, 0), time(12, 0)),
                AvailabilitySlot(0, time(11, 0), time(13, 0)),
            ],
        )

    # Missing fields in CSV
    bad_csv = tmp_path / "bad_tutors.csv"
    bad_csv.write_text("tutor_id,name\nT1,Alice\n", encoding="utf-8")
    proc = CommandProcessor(db)
    with pytest.raises(ValidationError):
        proc.load_tutors_csv(bad_csv)

    # Duplicate event IDs
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    tutor_svc.register_tutor(make_tutor("T1"))
    register_default_student(db, "S1", grade=10)
    session_svc.book_direct("SES_DUP", "S1", "T1", "mathematics", 10, "english", datetime(2026, 10, 5, 10, 0), 60)

    ev_file = tmp_path / "events.json"
    ev_file.write_text(
        json.dumps([
            {"event_id": "E1", "event_type": "CONFIRM", "session_id": "SES_DUP", "timestamp": "2026-10-05T09:00:00"},
            {"event_id": "E1", "event_type": "COMPLETE", "session_id": "SES_DUP", "timestamp": "2026-10-05T11:00:00"},
        ]),
        encoding="utf-8",
    )
    with pytest.raises(DuplicateEventError):
        proc.process_events_json(ev_file)

    # Invalid state transition (completing a cancelled session)
    cancel_svc = CancellationService(db)
    cancel_svc.cancel_by_student("SES_DUP", datetime(2026, 10, 5, 9, 30))
    with pytest.raises(InvalidStateTransitionError):
        session_svc.complete_session("SES_DUP", datetime(2026, 10, 5, 11, 0))
