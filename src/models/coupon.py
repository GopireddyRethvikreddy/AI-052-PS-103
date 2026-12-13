"""Credit coupon domain model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from src.models.exceptions import ValidationError


@dataclass
class Coupon:
    """Represents a one-time credit coupon issued to a student (e.g. 20% off)."""

    coupon_id: str
    student_id: str
    discount_rate: Decimal
    issued_at: datetime
    source_session_id: str | None = None
    is_used: bool = False
    used_session_id: str | None = None

    def __post_init__(self) -> None:
        if not (Decimal("0") < self.discount_rate <= Decimal("1")):
            raise ValidationError(
                f"discount_rate must be in (0, 1], got {self.discount_rate}"
            )
