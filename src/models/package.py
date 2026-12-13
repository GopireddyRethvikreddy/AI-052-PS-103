"""Session package domain model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from src.models.exceptions import ValidationError

PACKAGE_DISCOUNTS = {
    8: Decimal("0.10"),
    16: Decimal("0.15"),
}
PACKAGE_VALIDITY_DAYS = 60


@dataclass
class Package:
    """Represents a prepaid 8- or 16-session package tied to a specific tutor."""

    package_id: str
    student_id: str
    tutor_id: str
    pack_size: int
    discount_rate: Decimal
    purchased_at: datetime
    expires_at: datetime
    sessions_remaining: int
    status: str = "ACTIVE"  # ACTIVE, EXPIRED, EXHAUSTED

    def __post_init__(self) -> None:
        if self.pack_size not in PACKAGE_DISCOUNTS:
            raise ValidationError(f"pack_size must be 8 or 16, got {self.pack_size}")
        if self.sessions_remaining < 0:
            raise ValidationError("sessions_remaining cannot be negative")

    @classmethod
    def create(
        cls,
        package_id: str,
        student_id: str,
        tutor_id: str,
        pack_size: int,
        purchased_at: datetime,
    ) -> Package:
        """Factory creating a package with canonical discount and 60-day expiry."""
        if pack_size not in PACKAGE_DISCOUNTS:
            raise ValidationError(f"pack_size must be 8 or 16, got {pack_size}")
        return cls(
            package_id=package_id,
            student_id=student_id,
            tutor_id=tutor_id,
            pack_size=pack_size,
            discount_rate=PACKAGE_DISCOUNTS[pack_size],
            purchased_at=purchased_at,
            expires_at=purchased_at + timedelta(days=PACKAGE_VALIDITY_DAYS),
            sessions_remaining=pack_size,
            status="ACTIVE",
        )

    def is_valid_for_session(self, tutor_id: str, session_start: datetime) -> bool:
        """Check whether this package can be used for a session with tutor_id at session_start."""
        if self.status != "ACTIVE" or self.sessions_remaining <= 0:
            return False
        if self.tutor_id != tutor_id:
            return False
        return session_start <= self.expires_at
