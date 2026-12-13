"""Tutor domain model and availability slot representation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from decimal import Decimal
from typing import Iterable

from src.models.exceptions import ValidationError

VALID_GRADE_BANDS = ("1-5", "6-8", "9-10", "11-12")
DAY_NAME_TO_INDEX = {
    "MON": 0,
    "MONDAY": 0,
    "TUE": 1,
    "TUESDAY": 1,
    "WED": 2,
    "WEDNESDAY": 2,
    "THU": 3,
    "THURSDAY": 3,
    "FRI": 4,
    "FRIDAY": 4,
    "SAT": 5,
    "SATURDAY": 5,
    "SUN": 6,
    "SUNDAY": 6,
}


def grade_to_band(grade: int | str) -> str:
    """Map an integer grade (1..12) or band string to a canonical grade band."""
    if isinstance(grade, str):
        cleaned = grade.strip()
        if cleaned in VALID_GRADE_BANDS:
            return cleaned
        try:
            grade_num = int(cleaned)
        except ValueError as exc:
            raise ValidationError(f"Invalid grade or grade band: {grade!r}") from exc
    else:
        grade_num = grade

    if 1 <= grade_num <= 5:
        return "1-5"
    if 6 <= grade_num <= 8:
        return "6-8"
    if 9 <= grade_num <= 10:
        return "9-10"
    if 11 <= grade_num <= 12:
        return "11-12"
    raise ValidationError(f"Grade must be between 1 and 12, got {grade_num}")


@dataclass(frozen=True)
class AvailabilitySlot:
    """Weekly recurring availability window for a tutor."""

    day_of_week: int  # 0 = Monday .. 6 = Sunday
    start_time: time
    end_time: time

    def __post_init__(self) -> None:
        if not 0 <= self.day_of_week <= 6:
            raise ValidationError(f"day_of_week must be 0..6, got {self.day_of_week}")
        if self.end_time <= self.start_time:
            raise ValidationError(
                f"Availability end_time ({self.end_time}) must be after start_time ({self.start_time})"
            )

    def covers(self, start_dt: datetime, end_dt: datetime) -> bool:
        """Return True if this slot fully covers [start_dt, end_dt] on the same weekday."""
        if start_dt.date() != end_dt.date():
            return False
        if start_dt.weekday() != self.day_of_week:
            return False
        return self.start_time <= start_dt.time() and end_dt.time() <= self.end_time

    def overlaps(self, other: AvailabilitySlot) -> bool:
        """Return True if two slots on the same day overlap."""
        if self.day_of_week != other.day_of_week:
            return False
        return self.start_time < other.end_time and other.start_time < self.end_time

    def to_dict(self) -> dict[str, str | int]:
        """Serialize to JSON-compatible dict."""
        return {
            "day": self.day_of_week,
            "start": self.start_time.strftime("%H:%M"),
            "end": self.end_time.strftime("%H:%M"),
        }

    @classmethod
    def from_dict(cls, data: dict) -> AvailabilitySlot:
        """Deserialize from dict."""
        return cls(
            day_of_week=int(data["day"]),
            start_time=time.fromisoformat(str(data["start"])),
            end_time=time.fromisoformat(str(data["end"])),
        )


def validate_non_overlapping_slots(slots: Iterable[AvailabilitySlot]) -> list[AvailabilitySlot]:
    """Validate that a tutor's weekly availability slots do not overlap."""
    ordered = sorted(slots, key=lambda s: (s.day_of_week, s.start_time, s.end_time))
    for i in range(1, len(ordered)):
        if ordered[i - 1].overlaps(ordered[i]):
            raise ValidationError(
                f"Overlapping availability slots on day {ordered[i].day_of_week}: "
                f"{ordered[i - 1].start_time}-{ordered[i - 1].end_time} and "
                f"{ordered[i].start_time}-{ordered[i].end_time}"
            )
    return ordered


@dataclass
class Tutor:
    """Represents a registered tutor on the marketplace."""

    tutor_id: str
    name: str
    subjects: list[str]
    grade_bands: list[str]
    languages: list[str]
    hourly_rate: Decimal
    weekly_availability: list[AvailabilitySlot]
    rating: Decimal = Decimal("5.00")
    reliability_score: Decimal = Decimal("5.00")
    rating_count: int = 0
    is_demoted: bool = False
    demotion_direct_sessions_completed: int = 0
    is_suspended: bool = False
    suspended_until: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if not self.tutor_id or not self.tutor_id.strip():
            raise ValidationError("tutor_id cannot be empty")
        if not self.name or not self.name.strip():
            raise ValidationError("Tutor name cannot be empty")
        if not self.subjects:
            raise ValidationError("Tutor must teach at least one subject")
        if not self.grade_bands:
            raise ValidationError("Tutor must teach at least one grade band")
        for band in self.grade_bands:
            if band not in VALID_GRADE_BANDS:
                raise ValidationError(f"Invalid grade band: {band!r}")
        if not self.languages:
            raise ValidationError("Tutor must speak at least one language")
        if self.hourly_rate <= Decimal("0"):
            raise ValidationError(f"hourly_rate must be positive, got {self.hourly_rate}")
        if not (Decimal("0") <= self.rating <= Decimal("5")):
            raise ValidationError(f"rating must be between 0 and 5, got {self.rating}")
        if not (Decimal("0") <= self.reliability_score <= Decimal("5")):
            raise ValidationError(
                f"reliability_score must be between 0 and 5, got {self.reliability_score}"
            )
        self.weekly_availability = validate_non_overlapping_slots(self.weekly_availability)

    def is_currently_suspended(self, at_time: datetime) -> bool:
        """Return True if tutor is suspended at the given timestamp."""
        if not self.is_suspended:
            return False
        if self.suspended_until is None:
            return True
        return at_time < self.suspended_until
