"""Session lifecycle, package, and coupon management service."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from src.database.db import Database
from src.models.coupon import Coupon
from src.models.exceptions import InvalidStateTransitionError, NotFoundError, ValidationError
from src.models.package import Package
from src.models.session import Session
from src.models.tutor import grade_to_band
from src.services.matching_service import MatchingService
from src.services.pricing_service import PricingService
from src.services.rating_service import RatingService
from src.services.reliability_service import ReliabilityService
from src.services.tutor_service import TutorService


class SessionService:
    """Manages session creation, confirmation, completion, packages, and coupons."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.tutor_service = TutorService(db)
        self.matching_service = MatchingService(db)
        self.pricing_service = PricingService()
        self.reliability_service = ReliabilityService(db)
        self.rating_service = RatingService(db)

    def create_package(
        self,
        package_id: str,
        student_id: str,
        tutor_id: str,
        pack_size: int,
        purchased_at: datetime,
    ) -> Package:
        """Create and persist a 8- or 16-session package."""
        self.tutor_service.get_student(student_id)
        self.tutor_service.get_tutor(tutor_id)
        pkg = Package.create(
            package_id=package_id,
            student_id=student_id,
            tutor_id=tutor_id,
            pack_size=pack_size,
            purchased_at=purchased_at,
        )
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO packages (
                    package_id, student_id, tutor_id, pack_size, discount_rate,
                    purchased_at, expires_at, sessions_remaining, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pkg.package_id,
                    pkg.student_id,
                    pkg.tutor_id,
                    pkg.pack_size,
                    str(pkg.discount_rate),
                    pkg.purchased_at.isoformat(),
                    pkg.expires_at.isoformat(),
                    pkg.sessions_remaining,
                    pkg.status,
                ),
            )
        return pkg

    def get_package(self, package_id: str) -> Package:
        """Fetch a package by ID or raise NotFoundError."""
        row = self.db.connect().execute(
            "SELECT * FROM packages WHERE package_id = ?", (package_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Package {package_id!r} not found")
        return Package(
            package_id=row["package_id"],
            student_id=row["student_id"],
            tutor_id=row["tutor_id"],
            pack_size=int(row["pack_size"]),
            discount_rate=Decimal(row["discount_rate"]),
            purchased_at=datetime.fromisoformat(row["purchased_at"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
            sessions_remaining=int(row["sessions_remaining"]),
            status=row["status"],
        )

    def issue_coupon(
        self,
        coupon_id: str,
        student_id: str,
        discount_rate: Decimal,
        issued_at: datetime,
        source_session_id: str | None = None,
    ) -> Coupon:
        """Issue and persist a credit coupon for a student."""
        coupon = Coupon(
            coupon_id=coupon_id,
            student_id=student_id,
            discount_rate=discount_rate,
            issued_at=issued_at,
            source_session_id=source_session_id,
        )
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO coupons (
                    coupon_id, student_id, discount_rate, issued_at,
                    source_session_id, is_used, used_session_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    coupon.coupon_id,
                    coupon.student_id,
                    str(coupon.discount_rate),
                    coupon.issued_at.isoformat(),
                    coupon.source_session_id,
                    0,
                    None,
                ),
            )
        return coupon

    def get_coupon(self, coupon_id: str) -> Coupon:
        """Fetch a coupon by ID or raise NotFoundError."""
        row = self.db.connect().execute(
            "SELECT * FROM coupons WHERE coupon_id = ?", (coupon_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Coupon {coupon_id!r} not found")
        return Coupon(
            coupon_id=row["coupon_id"],
            student_id=row["student_id"],
            discount_rate=Decimal(row["discount_rate"]),
            issued_at=datetime.fromisoformat(row["issued_at"]),
            source_session_id=row["source_session_id"],
            is_used=bool(row["is_used"]),
            used_session_id=row["used_session_id"],
        )

    def book_from_request(
        self,
        session_id: str,
        request_id: str,
        student_id: str,
        subject: str,
        grade: int | str,
        language: str,
        start_dt: datetime,
        duration_minutes: int,
        package_id: str | None = None,
        coupon_id: str | None = None,
        created_at: datetime | None = None,
    ) -> Session | None:
        """Match a student request to a tutor, price it, and persist the session."""
        self.tutor_service.get_student(student_id)
        match = self.matching_service.find_best_tutor(
            request_id=request_id,
            student_id=student_id,
            subject=subject,
            grade=grade,
            language=language,
            start_dt=start_dt,
            duration_minutes=duration_minutes,
            record_decision=True,
        )
        if match.selected_tutor is None:
            return None

        tutor = match.selected_tutor
        eligible_count = len(match.eligible_tutors)
        return self._create_session_record(
            session_id=session_id,
            request_id=request_id,
            student_id=student_id,
            tutor_id=tutor.tutor_id,
            subject=subject.strip().lower(),
            grade_band=grade_to_band(grade),
            language=language.strip().lower(),
            start_dt=start_dt,
            duration_minutes=duration_minutes,
            eligible_tutor_count=eligible_count,
            booking_type="MATCHED",
            package_id=package_id,
            coupon_id=coupon_id,
            match_score=match.selected_score,
            created_at=created_at or start_dt,
        )

    def book_direct(
        self,
        session_id: str,
        student_id: str,
        tutor_id: str,
        subject: str,
        grade: int | str,
        language: str,
        start_dt: datetime,
        duration_minutes: int,
        package_id: str | None = None,
        coupon_id: str | None = None,
        created_at: datetime | None = None,
    ) -> Session:
        """Create a direct booking with a specific tutor (allowed even if demoted)."""
        self.tutor_service.get_student(student_id)
        tutor = self.tutor_service.get_tutor(tutor_id)
        if tutor.is_currently_suspended(start_dt):
            raise ValidationError(f"Tutor {tutor_id!r} is suspended at {start_dt.isoformat()}")
        end_dt = start_dt + timedelta(minutes=duration_minutes)
        if not self.matching_service.is_tutor_available(tutor, start_dt, end_dt):
            raise ValidationError(f"Tutor {tutor_id!r} is not available at {start_dt.isoformat()}")

        return self._create_session_record(
            session_id=session_id,
            request_id=None,
            student_id=student_id,
            tutor_id=tutor_id,
            subject=subject.strip().lower(),
            grade_band=grade_to_band(grade),
            language=language.strip().lower(),
            start_dt=start_dt,
            duration_minutes=duration_minutes,
            eligible_tutor_count=1,
            booking_type="DIRECT",
            package_id=package_id,
            coupon_id=coupon_id,
            match_score=None,
            created_at=created_at or start_dt,
        )

    def _create_session_record(
        self,
        session_id: str,
        request_id: str | None,
        student_id: str,
        tutor_id: str,
        subject: str,
        grade_band: str,
        language: str,
        start_dt: datetime,
        duration_minutes: int,
        eligible_tutor_count: int,
        booking_type: str,
        package_id: str | None,
        coupon_id: str | None,
        match_score: Decimal | None,
        created_at: datetime,
        reschedule_chain_id: str | None = None,
        free_reschedule_count: int = 0,
    ) -> Session:
        tutor = self.tutor_service.get_tutor(tutor_id)
        package = self.get_package(package_id) if package_id else None
        coupon = self.get_coupon(coupon_id) if coupon_id else None
        if coupon is not None and coupon.student_id != student_id:
            raise ValidationError(f"Coupon {coupon_id!r} does not belong to student {student_id!r}")
        if package is not None and package.student_id != student_id:
            raise ValidationError(
                f"Package {package_id!r} does not belong to student {student_id!r}"
            )

        pricing = self.pricing_service.calculate_price(
            hourly_rate=tutor.hourly_rate,
            duration_minutes=duration_minutes,
            start_dt=start_dt,
            eligible_tutor_count=eligible_tutor_count,
            package=package,
            coupon=coupon,
            tutor_id=tutor_id,
        )

        end_dt = start_dt + timedelta(minutes=duration_minutes)
        chain_id = reschedule_chain_id or session_id
        session = Session(
            session_id=session_id,
            request_id=request_id,
            student_id=student_id,
            tutor_id=tutor_id,
            subject=subject,
            grade_band=grade_band,
            language=language,
            scheduled_start=start_dt,
            scheduled_end=end_dt,
            duration_minutes=duration_minutes,
            status="MATCHED",
            booking_type=booking_type,
            package_id=package_id,
            coupon_id=coupon_id,
            base_price=pricing.base_price,
            package_discount_amount=pricing.package_discount_amount,
            surge_applied=pricing.surge_applied,
            surge_amount=pricing.surge_amount,
            coupon_discount_amount=pricing.coupon_discount_amount,
            final_price=pricing.final_price,
            reschedule_chain_id=chain_id,
            free_reschedule_count=free_reschedule_count,
            match_score=match_score,
            created_at=created_at,
            updated_at=created_at,
        )

        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, request_id, student_id, tutor_id, subject, grade_band,
                    language, scheduled_start, scheduled_end, duration_minutes, status,
                    booking_type, package_id, coupon_id, base_price, package_discount_amount,
                    surge_applied, surge_amount, coupon_discount_amount, final_price,
                    refund_amount, penalty_amount, reschedule_chain_id, free_reschedule_count,
                    match_score, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.session_id,
                    session.request_id,
                    session.student_id,
                    session.tutor_id,
                    session.subject,
                    session.grade_band,
                    session.language,
                    session.scheduled_start.isoformat(),
                    session.scheduled_end.isoformat(),
                    session.duration_minutes,
                    session.status,
                    session.booking_type,
                    session.package_id,
                    session.coupon_id,
                    str(session.base_price),
                    str(session.package_discount_amount),
                    int(session.surge_applied),
                    str(session.surge_amount),
                    str(session.coupon_discount_amount),
                    str(session.final_price),
                    str(session.refund_amount),
                    str(session.penalty_amount),
                    session.reschedule_chain_id,
                    session.free_reschedule_count,
                    str(session.match_score) if session.match_score is not None else None,
                    session.created_at.isoformat(),
                    session.updated_at.isoformat(),
                ),
            )
            if package is not None:
                new_rem = package.sessions_remaining - 1
                new_status = "EXHAUSTED" if new_rem == 0 else "ACTIVE"
                conn.execute(
                    "UPDATE packages SET sessions_remaining = ?, status = ? WHERE package_id = ?",
                    (new_rem, new_status, package.package_id),
                )
            if coupon is not None:
                conn.execute(
                    "UPDATE coupons SET is_used = 1, used_session_id = ? WHERE coupon_id = ?",
                    (session.session_id, coupon.coupon_id),
                )
        return session

    def get_session(self, session_id: str) -> Session:
        """Fetch a session by ID or raise NotFoundError."""
        row = self.db.connect().execute(
            "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
        if row is None:
            raise NotFoundError(f"Session {session_id!r} not found")
        return self._row_to_session(row)

    def confirm_session(self, session_id: str, event_time: datetime) -> Session:
        """Transition a MATCHED session to CONFIRMED."""
        session = self.get_session(session_id)
        if session.status != "MATCHED":
            raise InvalidStateTransitionError(
                f"Cannot confirm session {session_id!r} in status {session.status!r}"
            )
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE sessions SET status = 'CONFIRMED', updated_at = ? WHERE session_id = ?",
                (event_time.isoformat(), session_id),
            )
        return self.get_session(session_id)

    def complete_session(self, session_id: str, completed_at: datetime) -> Session:
        """Transition a CONFIRMED session to COMPLETED, recover reliability, and update demotion."""
        session = self.get_session(session_id)
        if session.status != "CONFIRMED":
            raise InvalidStateTransitionError(
                f"Cannot complete session {session_id!r} in status {session.status!r}"
            )
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE sessions SET status = 'COMPLETED', updated_at = ? WHERE session_id = ?",
                (completed_at.isoformat(), session_id),
            )
        self.reliability_service.record_completed_session(
            tutor_id=session.tutor_id,
            session_id=session_id,
            completed_at=completed_at,
        )
        if session.booking_type == "DIRECT":
            self.rating_service.record_direct_session_completion(session.tutor_id)
        return self.get_session(session_id)

    @staticmethod
    def _row_to_session(row) -> Session:
        return Session(
            session_id=row["session_id"],
            request_id=row["request_id"],
            student_id=row["student_id"],
            tutor_id=row["tutor_id"],
            subject=row["subject"],
            grade_band=row["grade_band"],
            language=row["language"],
            scheduled_start=datetime.fromisoformat(row["scheduled_start"]),
            scheduled_end=datetime.fromisoformat(row["scheduled_end"]),
            duration_minutes=int(row["duration_minutes"]),
            status=row["status"],
            booking_type=row["booking_type"],
            package_id=row["package_id"],
            coupon_id=row["coupon_id"],
            base_price=Decimal(row["base_price"]),
            package_discount_amount=Decimal(row["package_discount_amount"]),
            surge_applied=bool(row["surge_applied"]),
            surge_amount=Decimal(row["surge_amount"]),
            coupon_discount_amount=Decimal(row["coupon_discount_amount"]),
            final_price=Decimal(row["final_price"]),
            refund_amount=Decimal(row["refund_amount"]),
            penalty_amount=Decimal(row["penalty_amount"]),
            reschedule_chain_id=row["reschedule_chain_id"],
            free_reschedule_count=int(row["free_reschedule_count"]),
            match_score=Decimal(row["match_score"]) if row["match_score"] is not None else None,
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
