"""Tests for rolling 20-rating average, demotion, and 5-direct-session restoration."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from src.services.matching_service import MatchingService
from src.services.rating_service import RatingService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService
from tests.conftest import make_tutor, register_default_student


def test_rolling_20_rating_and_demotion_restoration(db) -> None:
    tutor_svc = TutorService(db)
    session_svc = SessionService(db)
    rating_svc = RatingService(db)
    matching = MatchingService(db)

    tutor_svc.register_tutor(make_tutor("T1", rating=Decimal("5.00")))
    register_default_student(db, "S1", grade=10)

    base_dt = datetime(2026, 9, 1, 10, 0)
    # Complete and rate 10 sessions with low scores (3 each -> avg 3.00 < 3.50)
    for i in range(10):
        sid = f"SES_{i}"
        start = base_dt + timedelta(days=i)
        session_svc.book_direct(
            sid, "S1", "T1", "mathematics", 10, "english", start, 60
        )
        session_svc.confirm_session(sid, start - timedelta(hours=2))
        session_svc.complete_session(sid, start + timedelta(hours=1))
        avg, is_demoted = rating_svc.submit_rating(sid, 3, start + timedelta(hours=2))

    assert avg == Decimal("3.00")
    assert is_demoted is True
    assert tutor_svc.get_tutor("T1").is_demoted is True

    # Excluded from matching while demoted
    match_res = matching.find_best_tutor(
        "REQ_DEM", "S1", "mathematics", 10, "english", datetime(2026, 9, 20, 10, 0), 60
    )
    assert match_res.status == "UNMATCHED"

    # Complete 5 direct sessions to restore matching eligibility
    for j in range(5):
        dsid = f"DIR_{j}"
        start = datetime(2026, 9, 21, 10, 0) + timedelta(days=j)
        session_svc.book_direct(
            dsid, "S1", "T1", "mathematics", 10, "english", start, 60
        )
        session_svc.confirm_session(dsid, start - timedelta(hours=2))
        session_svc.complete_session(dsid, start + timedelta(hours=1))

    assert tutor_svc.get_tutor("T1").is_demoted is False
    match_after = matching.find_best_tutor(
        "REQ_RESTORED", "S1", "mathematics", 10, "english", datetime(2026, 9, 30, 10, 0), 60
    )
    assert match_after.status == "MATCHED"
    assert match_after.selected_tutor.tutor_id == "T1"
