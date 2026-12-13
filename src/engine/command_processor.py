"""Command-file processor for CSV tutors, students, requests and JSON events."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from src.database.db import Database
from src.models.exceptions import DuplicateEventError, ValidationError
from src.models.student import Student
from src.models.tutor import Tutor
from src.services.cancellation_service import CancellationService
from src.services.rating_service import RatingService
from src.services.session_service import SessionService
from src.services.tutor_service import TutorService, parse_availability_string


def _require_fields(row: dict, required: tuple[str, ...], context: str) -> None:
    missing = [col for col in required if col not in row or str(row[col]).strip() == ""]
    if missing:
        raise ValidationError(f"Missing required field(s) {missing} in {context}")


class CommandProcessor:
    """Parses and executes command files against the marketplace services."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.tutor_service = TutorService(db)
        self.session_service = SessionService(db)
        self.cancellation_service = CancellationService(db)
        self.rating_service = RatingService(db)

    def load_tutors_csv(self, csv_path: str | Path) -> int:
        """Register tutors from a CSV file and return count registered."""
        path = Path(csv_path)
        if not path.exists():
            raise ValidationError(f"Tutor CSV file not found: {path}")

        required = (
            "tutor_id",
            "name",
            "subjects",
            "grade_bands",
            "languages",
            "hourly_rate",
            "weekly_availability",
        )
        count = 0
        with path.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                _require_fields(row, required, f"{path.name} row {idx}")
                try:
                    rate = Decimal(row["hourly_rate"].strip())
                    rating = Decimal(row.get("rating", "5.00").strip() or "5.00")
                    reliability = Decimal(row.get("reliability_score", "5.00").strip() or "5.00")
                except InvalidOperation as exc:
                    raise ValidationError(
                        f"Invalid numeric value in {path.name} row {idx}"
                    ) from exc

                tutor = Tutor(
                    tutor_id=row["tutor_id"].strip(),
                    name=row["name"].strip(),
                    subjects=[s.strip() for s in row["subjects"].split("|") if s.strip()],
                    grade_bands=[g.strip() for g in row["grade_bands"].split("|") if g.strip()],
                    languages=[l.strip() for l in row["languages"].split("|") if l.strip()],
                    hourly_rate=rate,
                    weekly_availability=parse_availability_string(row["weekly_availability"]),
                    rating=rating,
                    reliability_score=reliability,
                )
                self.tutor_service.register_tutor(tutor)
                count += 1
        return count

    def load_students_csv(self, csv_path: str | Path) -> int:
        """Register students from a CSV file and return count registered."""
        path = Path(csv_path)
        if not path.exists():
            raise ValidationError(f"Student CSV file not found: {path}")

        required = ("student_id", "name", "grade", "preferred_language")
        count = 0
        with path.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                _require_fields(row, required, f"{path.name} row {idx}")
                try:
                    grade = int(row["grade"].strip())
                except ValueError as exc:
                    raise ValidationError(f"Invalid grade in {path.name} row {idx}") from exc

                student = Student(
                    student_id=row["student_id"].strip(),
                    name=row["name"].strip(),
                    grade=grade,
                    preferred_language=row["preferred_language"].strip(),
                )
                self.tutor_service.register_student(student)
                count += 1
        return count

    def process_requests_csv(self, csv_path: str | Path) -> int:
        """Process student session requests from CSV and return count processed."""
        path = Path(csv_path)
        if not path.exists():
            raise ValidationError(f"Requests CSV file not found: {path}")

        required = (
            "request_id",
            "session_id",
            "student_id",
            "subject",
            "grade",
            "language",
            "preferred_start",
            "duration_minutes",
        )
        count = 0
        with path.open("r", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            for idx, row in enumerate(reader, start=1):
                _require_fields(row, required, f"{path.name} row {idx}")
                try:
                    start_dt = datetime.fromisoformat(row["preferred_start"].strip())
                    duration = int(row["duration_minutes"].strip())
                except ValueError as exc:
                    raise ValidationError(
                        f"Invalid date/duration in {path.name} row {idx}"
                    ) from exc

                pkg_id = (row.get("package_id") or "").strip() or None
                cpn_id = (row.get("coupon_id") or "").strip() or None
                booking_type = (row.get("booking_type") or "MATCHED").strip().upper()
                direct_tutor_id = (row.get("tutor_id") or "").strip() or None

                if booking_type == "DIRECT":
                    if not direct_tutor_id:
                        raise ValidationError(
                            f"DIRECT booking in {path.name} row {idx} requires tutor_id"
                        )
                    self.session_service.book_direct(
                        session_id=row["session_id"].strip(),
                        student_id=row["student_id"].strip(),
                        tutor_id=direct_tutor_id,
                        subject=row["subject"].strip(),
                        grade=row["grade"].strip(),
                        language=row["language"].strip(),
                        start_dt=start_dt,
                        duration_minutes=duration,
                        package_id=pkg_id,
                        coupon_id=cpn_id,
                    )
                else:
                    self.session_service.book_from_request(
                        session_id=row["session_id"].strip(),
                        request_id=row["request_id"].strip(),
                        student_id=row["student_id"].strip(),
                        subject=row["subject"].strip(),
                        grade=row["grade"].strip(),
                        language=row["language"].strip(),
                        start_dt=start_dt,
                        duration_minutes=duration,
                        package_id=pkg_id,
                        coupon_id=cpn_id,
                    )
                count += 1
        return count

    def process_events_json(self, json_path: str | Path) -> int:
        """Process lifecycle events from a JSON file, rejecting duplicate event IDs."""
        path = Path(json_path)
        if not path.exists():
            raise ValidationError(f"Events JSON file not found: {path}")

        events = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(events, list):
            raise ValidationError("Events JSON must contain a list of event objects")

        count = 0
        for idx, ev in enumerate(events, start=1):
            if not isinstance(ev, dict):
                raise ValidationError(f"Event #{idx} must be a JSON object")
            _require_fields(ev, ("event_id", "event_type", "timestamp"), f"{path.name} event #{idx}")

            event_id = str(ev["event_id"]).strip()
            event_type = str(ev["event_type"]).strip().upper()
            timestamp = datetime.fromisoformat(str(ev["timestamp"]).strip())

            existing = self.db.connect().execute(
                "SELECT event_id FROM processed_events WHERE event_id = ?", (event_id,)
            ).fetchone()
            if existing is not None:
                raise DuplicateEventError(f"Duplicate event_id: {event_id!r}")

            self._dispatch_event(event_type, ev, timestamp)

            with self.db.transaction() as conn:
                conn.execute(
                    "INSERT INTO processed_events (event_id, event_type, processed_at) VALUES (?, ?, ?)",
                    (event_id, event_type, timestamp.isoformat()),
                )
            count += 1
        return count

    def _dispatch_event(self, event_type: str, ev: dict, timestamp: datetime) -> None:
        if event_type == "PURCHASE_PACKAGE":
            _require_fields(ev, ("package_id", "student_id", "tutor_id", "pack_size"), event_type)
            self.session_service.create_package(
                package_id=str(ev["package_id"]).strip(),
                student_id=str(ev["student_id"]).strip(),
                tutor_id=str(ev["tutor_id"]).strip(),
                pack_size=int(ev["pack_size"]),
                purchased_at=timestamp,
            )
        elif event_type == "CONFIRM":
            _require_fields(ev, ("session_id",), event_type)
            self.session_service.confirm_session(str(ev["session_id"]).strip(), timestamp)
        elif event_type == "COMPLETE":
            _require_fields(ev, ("session_id",), event_type)
            self.session_service.complete_session(str(ev["session_id"]).strip(), timestamp)
        elif event_type == "CANCEL_STUDENT":
            _require_fields(ev, ("session_id",), event_type)
            self.cancellation_service.cancel_by_student(str(ev["session_id"]).strip(), timestamp)
        elif event_type == "CANCEL_TUTOR":
            _require_fields(ev, ("session_id",), event_type)
            self.cancellation_service.cancel_by_tutor(str(ev["session_id"]).strip(), timestamp)
        elif event_type == "RESCHEDULE":
            _require_fields(ev, ("session_id", "new_start"), event_type)
            self.cancellation_service.reschedule(
                session_id=str(ev["session_id"]).strip(),
                new_start=datetime.fromisoformat(str(ev["new_start"]).strip()),
                requested_at=timestamp,
                new_session_id=str(ev["new_session_id"]).strip() if ev.get("new_session_id") else None,
                new_tutor_id=str(ev["new_tutor_id"]).strip() if ev.get("new_tutor_id") else None,
            )
        elif event_type == "NO_SHOW_STUDENT":
            _require_fields(ev, ("session_id", "waited_minutes"), event_type)
            self.cancellation_service.record_student_no_show(
                session_id=str(ev["session_id"]).strip(),
                waited_minutes=int(ev["waited_minutes"]),
                event_time=timestamp,
            )
        elif event_type == "NO_SHOW_TUTOR":
            _require_fields(ev, ("session_id",), event_type)
            self.cancellation_service.record_tutor_no_show(
                session_id=str(ev["session_id"]).strip(),
                event_time=timestamp,
            )
        elif event_type == "RATE":
            _require_fields(ev, ("session_id", "score"), event_type)
            self.rating_service.submit_rating(
                session_id=str(ev["session_id"]).strip(),
                score=int(ev["score"]),
                rated_at=timestamp,
            )
        else:
            raise ValidationError(f"Unsupported event_type: {event_type!r}")
