"""Session domain model."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from src.models.exceptions import ValidationError

ALLOWED_DURATIONS = (30, 45, 60)

SESSION_STATUSES = (
    "MATCHED",
    "CONFIRMED",
    "COMPLETED",
    "CANCELLED_STUDENT",
    "CANCELLED_TUTOR",
    "NO_SHOW_STUDENT",
    "NO_SHOW_TUTOR",
    "RESCHEDULED",
)


@dataclass
class Session:
    """Represents a tutoring session booking and its financial/lifecycle state."""

    session_id: str
    student_id: str
    tutor_id: str
    subject: str
    grade_band: str
    language: str
    scheduled_start: datetime
    scheduled_end: datetime
    duration_minutes: int
    status: str = "MATCHED"
    booking_type: str = "MATCHED"  # MATCHED or DIRECT
    request_id: str | None = None
    package_id: str | None = None
    coupon_id: str | None = None
    base_price: Decimal = Decimal("0.00")
    package_discount_amount: Decimal = Decimal("0.00")
    surge_applied: bool = False
    surge_amount: Decimal = Decimal("0.00")
    coupon_discount_amount: Decimal = Decimal("0.00")
    final_price: Decimal = Decimal("0.00")
    refund_amount: Decimal = Decimal("0.00")
    penalty_amount: Decimal = Decimal("0.00")
    reschedule_chain_id: str | None = None
    free_reschedule_count: int = 0
    match_score: Decimal | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if self.duration_minutes not in ALLOWED_DURATIONS:
            raise ValidationError(
                f"Session duration must be one of {ALLOWED_DURATIONS}, got {self.duration_minutes}"
            )
        if self.status not in SESSION_STATUSES:
            raise ValidationError(f"Invalid session status: {self.status!r}")
        if self.scheduled_end <= self.scheduled_start:
            raise ValidationError("scheduled_end must be after scheduled_start")
