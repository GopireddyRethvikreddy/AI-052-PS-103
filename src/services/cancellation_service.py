"""Cancellation, rescheduling, and no-show handling service."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from src.database.db import Database
from src.models.exceptions import InvalidStateTransitionError, ValidationError
from src.models.session import Session
from src.services.matching_service import MatchingService
from src.services.pricing_service import round_money
from src.services.reliability_service import ReliabilityService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService

MAX_FREE_RESCHEDULES = 2
FREE_RESCHEDULE_MIN_HOURS = 12.0
FREE_RESCHEDULE_WINDOW_DAYS = 7
STUDENT_NO_SHOW_WAIT_MINUTES = 10


class CancellationService:
    """Enforces student/tutor cancellation, rescheduling, and no-show policies."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.session_service = SessionService(db)
        self.tutor_service = TutorService(db)
        self.matching_service = MatchingService(db)
        self.reliability_service = ReliabilityService(db)

    def _ensure_cancellable(self, session: Session) -> None:
        if session.status not in ("MATCHED", "CONFIRMED"):
            raise InvalidStateTransitionError(
                f"Session {session.session_id!r} in status {session.status!r} cannot be modified"
            )

    def cancel_by_student(self, session_id: str, cancelled_at: datetime) -> Session:
        """Apply student cancellation refund rules (>24h: 100%, 6-24h: 50%, <6h: 0%)."""
        session = self.session_service.get_session(session_id)
        self._ensure_cancellable(session)

        hours_before = (session.scheduled_start - cancelled_at).total_seconds() / 3600.0
        if hours_before > 24.0:
            refund = session.final_price
        elif hours_before >= 6.0:
            refund = round_money(session.final_price * Decimal("0.50"))
        else:
            refund = Decimal("0.00")

        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = 'CANCELLED_STUDENT', refund_amount = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (str(refund), cancelled_at.isoformat(), session_id),
            )
        return self.session_service.get_session(session_id)

    def cancel_by_tutor(self, session_id: str, cancelled_at: datetime) -> tuple[Session, str | None]:
        """Apply tutor cancellation reliability, penalty, suspension, and coupon rules."""
        session = self.session_service.get_session(session_id)
        self._ensure_cancellable(session)

        hours_before = (session.scheduled_start - cancelled_at).total_seconds() / 3600.0
        coupon_id: str | None = None

        if hours_before > 24.0:
            rel_delta = Decimal("-0.10")
            penalty = Decimal("0.00")
            reason = "TUTOR_CANCEL_GT_24H"
        elif hours_before >= 6.0:
            rel_delta = Decimal("-0.30")
            penalty = Decimal("200.00")
            reason = "TUTOR_CANCEL_6_24H"
        else:
            rel_delta = Decimal("-0.50")
            penalty = Decimal("500.00")
            reason = "TUTOR_CANCEL_LT_6H"
            coupon_id = f"CPN-{session.session_id}-{uuid.uuid4().hex[:6].upper()}"
            self.session_service.issue_coupon(
                coupon_id=coupon_id,
                student_id=session.student_id,
                discount_rate=Decimal("0.20"),
                issued_at=cancelled_at,
                source_session_id=session.session_id,
            )

        refund = session.final_price
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = 'CANCELLED_TUTOR', refund_amount = ?, penalty_amount = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (str(refund), str(penalty), cancelled_at.isoformat(), session_id),
            )

        self.reliability_service.record_tutor_cancellation(
            tutor_id=session.tutor_id,
            session_id=session_id,
            cancelled_at=cancelled_at,
            hours_before=hours_before,
            penalty_amount=penalty,
            reliability_delta=rel_delta,
            reason=reason,
        )
        return self.session_service.get_session(session_id), coupon_id

    def reschedule(
        self,
        session_id: str,
        new_start: datetime,
        requested_at: datetime,
        new_session_id: str | None = None,
        new_tutor_id: str | None = None,
    ) -> tuple[Session, bool]:
        """Reschedule a session: free if >12h before, same tutor, <=7 days, and <2 prior free reschedules."""
        session = self.session_service.get_session(session_id)
        self._ensure_cancellable(session)

        target_tutor_id = new_tutor_id or session.tutor_id
        hours_before = (session.scheduled_start - requested_at).total_seconds() / 3600.0
        within_7_days = new_start <= (session.scheduled_start + timedelta(days=FREE_RESCHEDULE_WINDOW_DAYS))
        same_tutor = target_tutor_id == session.tutor_id

        is_free_eligible = (
            hours_before > FREE_RESCHEDULE_MIN_HOURS
            and same_tutor
            and within_7_days
            and session.free_reschedule_count < MAX_FREE_RESCHEDULES
        )

        new_end = new_start + timedelta(minutes=session.duration_minutes)
        if is_free_eligible:
            tutor = self.tutor_service.get_tutor(session.tutor_id)
            if not self.matching_service.is_tutor_available(
                tutor, new_start, new_end, exclude_session_id=session.session_id
            ):
                raise ValidationError(
                    f"Tutor {session.tutor_id!r} is not available at {new_start.isoformat()} for reschedule"
                )
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE sessions
                    SET scheduled_start = ?, scheduled_end = ?,
                        free_reschedule_count = free_reschedule_count + 1,
                        updated_at = ?
                    WHERE session_id = ?
                    """,
                    (
                        new_start.isoformat(),
                        new_end.isoformat(),
                        requested_at.isoformat(),
                        session_id,
                    ),
                )
            return self.session_service.get_session(session_id), True

        # Otherwise: treated as student cancellation + new booking
        self.cancel_by_student(session_id, cancelled_at=requested_at)
        generated_id = new_session_id or f"{session_id}-R{session.free_reschedule_count + 1}"
        if new_tutor_id and new_tutor_id != session.tutor_id:
            new_sess = self.session_service.book_direct(
                session_id=generated_id,
                student_id=session.student_id,
                tutor_id=new_tutor_id,
                subject=session.subject,
                grade=session.grade_band,
                language=session.language,
                start_dt=new_start,
                duration_minutes=session.duration_minutes,
                created_at=requested_at,
            )
        else:
            new_sess = self.session_service.book_from_request(
                session_id=generated_id,
                request_id=f"RESCHED-{session_id}",
                student_id=session.student_id,
                subject=session.subject,
                grade=session.grade_band,
                language=session.language,
                start_dt=new_start,
                duration_minutes=session.duration_minutes,
                created_at=requested_at,
            )
            if new_sess is None:
                raise ValidationError("No eligible tutor available for paid reschedule booking")
        return new_sess, False

    def record_student_no_show(
        self, session_id: str, waited_minutes: int, event_time: datetime
    ) -> Session:
        """Mark student no-show (requires tutor waited >= 10 minutes); full session fee charged."""
        session = self.session_service.get_session(session_id)
        if session.status != "CONFIRMED":
            raise InvalidStateTransitionError(
                f"Cannot mark student no-show for session {session_id!r} in status {session.status!r}"
            )
        if waited_minutes < STUDENT_NO_SHOW_WAIT_MINUTES:
            raise ValidationError(
                f"Tutor must wait at least {STUDENT_NO_SHOW_WAIT_MINUTES} minutes, got {waited_minutes}"
            )
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = 'NO_SHOW_STUDENT', refund_amount = '0.00', updated_at = ?
                WHERE session_id = ?
                """,
                (event_time.isoformat(), session_id),
            )
        return self.session_service.get_session(session_id)

    def record_tutor_no_show(
        self, session_id: str, event_time: datetime
    ) -> tuple[Session, str]:
        """Treat tutor no-show as <6h tutor cancellation plus full student refund."""
        session = self.session_service.get_session(session_id)
        if session.status != "CONFIRMED":
            raise InvalidStateTransitionError(
                f"Cannot mark tutor no-show for session {session_id!r} in status {session.status!r}"
            )

        penalty = Decimal("500.00")
        refund = session.final_price
        coupon_id = f"CPN-{session.session_id}-{uuid.uuid4().hex[:6].upper()}"
        self.session_service.issue_coupon(
            coupon_id=coupon_id,
            student_id=session.student_id,
            discount_rate=Decimal("0.20"),
            issued_at=event_time,
            source_session_id=session.session_id,
        )

        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = 'NO_SHOW_TUTOR', refund_amount = ?, penalty_amount = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (str(refund), str(penalty), event_time.isoformat(), session_id),
            )

        self.reliability_service.record_tutor_cancellation(
            tutor_id=session.tutor_id,
            session_id=session_id,
            cancelled_at=event_time,
            hours_before=0.0,
            penalty_amount=penalty,
            reliability_delta=Decimal("-0.50"),
            reason="TUTOR_NO_SHOW",
        )
        return self.session_service.get_session(session_id), coupon_id
