"""Deterministic tutor matching and ranking service."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from src.database.db import Database
from src.models.exceptions import ValidationError
from src.models.session import ALLOWED_DURATIONS
from src.models.tutor import Tutor, grade_to_band
from src.services.tutor_service import TutorService

SCORE_PRECISION = Decimal("0.0001")


def get_week_bounds(dt: datetime) -> tuple[datetime, datetime]:
    """Return Monday 00:00:00 and Sunday 23:59:59.999999 for the week containing dt."""
    monday = (dt - timedelta(days=dt.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    sunday = monday + timedelta(days=6, hours=23, minutes=59, seconds=59, microseconds=999999)
    return monday, sunday


@dataclass(frozen=True)
class RankedTutor:
    """Eligible tutor with computed rank score and weekly session count."""

    tutor: Tutor
    score: Decimal
    weekly_sessions: int


@dataclass(frozen=True)
class MatchResult:
    """Outcome of matching a session request."""

    request_id: str
    student_id: str
    selected_tutor: Tutor | None
    selected_score: Decimal | None
    eligible_tutors: list[RankedTutor]
    status: str  # MATCHED or UNMATCHED
    reason: str


class MatchingService:
    """Filters and ranks tutors deterministically for session requests."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.tutor_service = TutorService(db)

    def _tutor_has_conflict(
        self, tutor_id: str, start_dt: datetime, end_dt: datetime, exclude_session_id: str | None = None
    ) -> bool:
        """Check whether the tutor already has an overlapping MATCHED/CONFIRMED session."""
        query = """
            SELECT session_id, scheduled_start, scheduled_end
            FROM sessions
            WHERE tutor_id = ?
              AND status IN ('MATCHED', 'CONFIRMED')
        """
        params: list[str] = [tutor_id]
        if exclude_session_id is not None:
            query += " AND session_id != ?"
            params.append(exclude_session_id)

        rows = self.db.connect().execute(query, params).fetchall()
        for row in rows:
            existing_start = datetime.fromisoformat(row["scheduled_start"])
            existing_end = datetime.fromisoformat(row["scheduled_end"])
            if start_dt < existing_end and existing_start < end_dt:
                return True
        return False

    def _weekly_session_count(self, tutor_id: str, ref_dt: datetime) -> int:
        """Count active/completed sessions for tutor in the Monday-Sunday week of ref_dt."""
        week_start, week_end = get_week_bounds(ref_dt)
        row = self.db.connect().execute(
            """
            SELECT COUNT(*) AS cnt
            FROM sessions
            WHERE tutor_id = ?
              AND status IN ('MATCHED', 'CONFIRMED', 'COMPLETED')
              AND scheduled_start >= ?
              AND scheduled_start <= ?
            """,
            (tutor_id, week_start.isoformat(), week_end.isoformat()),
        ).fetchone()
        return int(row["cnt"]) if row else 0

    def is_tutor_available(
        self, tutor: Tutor, start_dt: datetime, end_dt: datetime, exclude_session_id: str | None = None
    ) -> bool:
        """Return True if tutor has a covering weekly slot and no conflicting session."""
        covers = any(slot.covers(start_dt, end_dt) for slot in tutor.weekly_availability)
        if not covers:
            return False
        return not self._tutor_has_conflict(tutor.tutor_id, start_dt, end_dt, exclude_session_id)

    def find_best_tutor(
        self,
        request_id: str,
        student_id: str,
        subject: str,
        grade: int | str,
        language: str,
        start_dt: datetime,
        duration_minutes: int,
        record_decision: bool = True,
    ) -> MatchResult:
        """Filter eligible tutors, rank deterministically, and optionally record decision."""
        if duration_minutes not in ALLOWED_DURATIONS:
            raise ValidationError(
                f"Invalid duration {duration_minutes}; allowed: {ALLOWED_DURATIONS}"
            )

        grade_band = grade_to_band(grade)
        subj_norm = subject.strip().lower()
        lang_norm = language.strip().lower()
        end_dt = start_dt + timedelta(minutes=duration_minutes)

        all_tutors = self.tutor_service.list_tutors()
        eligible: list[Tutor] = []

        for tutor in all_tutors:
            # Precedence: suspension / demotion first
            if tutor.is_currently_suspended(start_dt):
                continue
            if tutor.is_demoted:
                continue
            # Eligibility filter
            if subj_norm not in tutor.subjects:
                continue
            if grade_band not in tutor.grade_bands:
                continue
            if lang_norm not in tutor.languages:
                continue
            if not self.is_tutor_available(tutor, start_dt, end_dt):
                continue
            eligible.append(tutor)

        if not eligible:
            result = MatchResult(
                request_id=request_id,
                student_id=student_id,
                selected_tutor=None,
                selected_score=None,
                eligible_tutors=[],
                status="UNMATCHED",
                reason="No eligible tutors available",
            )
            if record_decision:
                self._save_decision(result, surge_applied=False, recorded_at=start_dt)
            return result

        cheapest_rate = min(t.hourly_rate for t in eligible)
        ranked: list[RankedTutor] = []
        for tutor in eligible:
            rate_penalty = (tutor.hourly_rate - cheapest_rate) / Decimal("100")
            raw_score = (
                tutor.rating * Decimal("10")
                + tutor.reliability_score * Decimal("5")
                - rate_penalty
            )
            score = raw_score.quantize(SCORE_PRECISION, rounding=ROUND_HALF_UP)
            weekly_count = self._weekly_session_count(tutor.tutor_id, start_dt)
            ranked.append(RankedTutor(tutor=tutor, score=score, weekly_sessions=weekly_count))

        # Tie-break: highest score, fewer sessions this week, lower tutor_id
        ranked.sort(key=lambda r: (-r.score, r.weekly_sessions, r.tutor.tutor_id))
        winner = ranked[0]

        result = MatchResult(
            request_id=request_id,
            student_id=student_id,
            selected_tutor=winner.tutor,
            selected_score=winner.score,
            eligible_tutors=ranked,
            status="MATCHED",
            reason="Matched successfully",
        )
        if record_decision:
            is_surge = (
                0 <= start_dt.weekday() <= 4
                and 18 <= start_dt.hour <= 21
                and (start_dt.hour < 21 or start_dt.minute == 0)
                and len(eligible) < 3
            )
            self._save_decision(result, surge_applied=is_surge, recorded_at=start_dt)
        return result

    def _save_decision(self, result: MatchResult, surge_applied: bool, recorded_at: datetime) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO match_decisions (
                    request_id, student_id, selected_tutor_id, eligible_tutor_ids,
                    match_score, surge_applied, status, reason, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.request_id,
                    result.student_id,
                    result.selected_tutor.tutor_id if result.selected_tutor else None,
                    json.dumps([r.tutor.tutor_id for r in result.eligible_tutors]),
                    str(result.selected_score) if result.selected_score is not None else None,
                    int(surge_applied),
                    result.status,
                    result.reason,
                    recorded_at.isoformat(),
                ),
            )
