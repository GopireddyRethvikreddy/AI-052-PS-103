"""Tutor reliability score updates, logging, and 30-day suspension enforcement."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from src.database.db import Database
from src.models.exceptions import NotFoundError

MIN_RELIABILITY = Decimal("0.00")
MAX_RELIABILITY = Decimal("5.00")
COMPLETION_RECOVERY = Decimal("0.05")
SUSPENSION_WINDOW_DAYS = 30
SUSPENSION_THRESHOLD_COUNT = 3
SUSPENSION_DURATION_DAYS = 14


def clamp_reliability(value: Decimal) -> Decimal:
    """Clamp reliability score to [0.00, 5.00]."""
    if value < MIN_RELIABILITY:
        return MIN_RELIABILITY
    if value > MAX_RELIABILITY:
        return MAX_RELIABILITY
    return value.quantize(Decimal("0.01"))


class ReliabilityService:
    """Manages tutor reliability updates, audit logs, and 14-day suspensions."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def adjust_reliability(
        self,
        tutor_id: str,
        delta: Decimal,
        reason: str,
        logged_at: datetime,
        session_id: str | None = None,
    ) -> Decimal:
        """Apply delta to tutor's reliability score, clamp [0, 5], and log the change."""
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT reliability_score FROM tutors WHERE tutor_id = ?", (tutor_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Tutor {tutor_id!r} not found")

            prev_score = Decimal(row["reliability_score"])
            new_score = clamp_reliability(prev_score + delta)

            conn.execute(
                "UPDATE tutors SET reliability_score = ? WHERE tutor_id = ?",
                (str(new_score), tutor_id),
            )
            conn.execute(
                """
                INSERT INTO reliability_logs (
                    tutor_id, session_id, previous_score, delta, new_score, reason, logged_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tutor_id,
                    session_id,
                    str(prev_score),
                    str(delta),
                    str(new_score),
                    reason,
                    logged_at.isoformat(),
                ),
            )
        return new_score

    def record_completed_session(
        self, tutor_id: str, session_id: str, completed_at: datetime
    ) -> Decimal:
        """Recover +0.05 reliability after a completed session."""
        return self.adjust_reliability(
            tutor_id=tutor_id,
            delta=COMPLETION_RECOVERY,
            reason="COMPLETED_SESSION",
            logged_at=completed_at,
            session_id=session_id,
        )

    def record_tutor_cancellation(
        self,
        tutor_id: str,
        session_id: str,
        cancelled_at: datetime,
        hours_before: float,
        penalty_amount: Decimal,
        reliability_delta: Decimal,
        reason: str,
    ) -> tuple[Decimal, bool]:
        """Record a tutor cancellation, update reliability, and check 30-day suspension."""
        is_under_6h = hours_before < 6.0
        new_score = self.adjust_reliability(
            tutor_id=tutor_id,
            delta=reliability_delta,
            reason=reason,
            logged_at=cancelled_at,
            session_id=session_id,
        )

        suspended_now = False
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tutor_cancellations (
                    tutor_id, session_id, cancelled_at, hours_before, is_under_6h, penalty_amount
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    tutor_id,
                    session_id,
                    cancelled_at.isoformat(),
                    hours_before,
                    int(is_under_6h),
                    str(penalty_amount),
                ),
            )

            if is_under_6h:
                window_start = (cancelled_at - timedelta(days=SUSPENSION_WINDOW_DAYS)).isoformat()
                count_row = conn.execute(
                    """
                    SELECT COUNT(*) AS cnt
                    FROM tutor_cancellations
                    WHERE tutor_id = ? AND is_under_6h = 1
                      AND cancelled_at >= ? AND cancelled_at <= ?
                    """,
                    (tutor_id, window_start, cancelled_at.isoformat()),
                ).fetchone()
                if count_row and int(count_row["cnt"]) >= SUSPENSION_THRESHOLD_COUNT:
                    suspended_until = cancelled_at + timedelta(days=SUSPENSION_DURATION_DAYS)
                    conn.execute(
                        """
                        UPDATE tutors
                        SET is_suspended = 1, suspended_until = ?
                        WHERE tutor_id = ?
                        """,
                        (suspended_until.isoformat(), tutor_id),
                    )
                    suspended_now = True

        return new_score, suspended_now
