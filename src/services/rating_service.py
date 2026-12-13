"""Tutor rating calculation and demotion/restoration service."""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from src.database.db import Database
from src.models.exceptions import InvalidStateTransitionError, NotFoundError, ValidationError

DEMOTION_THRESHOLD = Decimal("3.50")
MIN_RATINGS_FOR_DEMOTION = 10
ROLLING_RATING_WINDOW = 20
DIRECT_SESSIONS_TO_RESTORE = 5


class RatingService:
    """Handles student ratings (1-5), rolling 20-rating average, and tutor demotion."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def submit_rating(
        self, session_id: str, score: int, rated_at: datetime
    ) -> tuple[Decimal, bool]:
        """Record a 1-5 rating for a completed session, update tutor rating and demotion."""
        if not isinstance(score, int) or not (1 <= score <= 5):
            raise ValidationError(f"Rating score must be an integer 1..5, got {score!r}")

        with self.db.transaction() as conn:
            sess = conn.execute(
                "SELECT session_id, tutor_id, student_id, status FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if sess is None:
                raise NotFoundError(f"Session {session_id!r} not found")
            if sess["status"] != "COMPLETED":
                raise InvalidStateTransitionError(
                    f"Cannot rate session {session_id!r} with status {sess['status']!r}"
                )

            existing = conn.execute(
                "SELECT rating_id FROM ratings WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing is not None:
                raise ValidationError(f"Session {session_id!r} has already been rated")

            tutor_id = sess["tutor_id"]
            conn.execute(
                """
                INSERT INTO ratings (session_id, tutor_id, student_id, score, rated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, tutor_id, sess["student_id"], score, rated_at.isoformat()),
            )

            recent_rows = conn.execute(
                """
                SELECT score FROM ratings
                WHERE tutor_id = ?
                ORDER BY rated_at DESC, rating_id DESC
                LIMIT ?
                """,
                (tutor_id, ROLLING_RATING_WINDOW),
            ).fetchall()

            total_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM ratings WHERE tutor_id = ?", (tutor_id,)
            ).fetchone()
            total_count = int(total_row["cnt"])

            avg = (
                Decimal(sum(int(r["score"]) for r in recent_rows)) / Decimal(len(recent_rows))
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            tutor_row = conn.execute(
                "SELECT is_demoted FROM tutors WHERE tutor_id = ?", (tutor_id,)
            ).fetchone()
            is_demoted = bool(tutor_row["is_demoted"])

            if total_count >= MIN_RATINGS_FOR_DEMOTION and avg < DEMOTION_THRESHOLD:
                if not is_demoted:
                    is_demoted = True
                    conn.execute(
                        """
                        UPDATE tutors
                        SET rating = ?, rating_count = ?, is_demoted = 1,
                            demotion_direct_sessions_completed = 0
                        WHERE tutor_id = ?
                        """,
                        (str(avg), total_count, tutor_id),
                    )
                else:
                    conn.execute(
                        "UPDATE tutors SET rating = ?, rating_count = ? WHERE tutor_id = ?",
                        (str(avg), total_count, tutor_id),
                    )
            else:
                conn.execute(
                    "UPDATE tutors SET rating = ?, rating_count = ? WHERE tutor_id = ?",
                    (str(avg), total_count, tutor_id),
                )

        return avg, is_demoted

    def record_direct_session_completion(self, tutor_id: str) -> bool:
        """Increment direct-booking completion count for a demoted tutor; restore at 5."""
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT is_demoted, demotion_direct_sessions_completed FROM tutors WHERE tutor_id = ?",
                (tutor_id,),
            ).fetchone()
            if row is None or not bool(row["is_demoted"]):
                return False

            completed = int(row["demotion_direct_sessions_completed"]) + 1
            if completed >= DIRECT_SESSIONS_TO_RESTORE:
                conn.execute(
                    """
                    UPDATE tutors
                    SET is_demoted = 0, demotion_direct_sessions_completed = 0
                    WHERE tutor_id = ?
                    """,
                    (tutor_id,),
                )
                return True
            else:
                conn.execute(
                    """
                    UPDATE tutors
                    SET demotion_direct_sessions_completed = ?
                    WHERE tutor_id = ?
                    """,
                    (completed, tutor_id),
                )
                return False
