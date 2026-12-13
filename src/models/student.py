"""Student domain model."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from src.models.exceptions import ValidationError
from src.models.tutor import grade_to_band


@dataclass
class Student:
    """Represents a registered student on the marketplace."""

    student_id: str
    name: str
    grade: int
    preferred_language: str
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if not self.student_id or not self.student_id.strip():
            raise ValidationError("student_id cannot be empty")
        if not self.name or not self.name.strip():
            raise ValidationError("Student name cannot be empty")
        if not (1 <= self.grade <= 12):
            raise ValidationError(f"Student grade must be between 1 and 12, got {self.grade}")
        if not self.preferred_language or not self.preferred_language.strip():
            raise ValidationError("preferred_language cannot be empty")

    @property
    def grade_band(self) -> str:
        """Return the canonical grade band for this student's grade."""
        return grade_to_band(self.grade)
