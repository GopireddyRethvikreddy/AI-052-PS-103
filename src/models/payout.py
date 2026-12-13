"""Weekly tutor payout domain model."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal


@dataclass
class Payout:
    """Represents a weekly tutor payout statement (Monday-Sunday, paid Wednesday)."""

    payout_id: str
    tutor_id: str
    week_start: date
    week_end: date
    payout_date: date
    completed_sessions: int
    commission_rate: Decimal
    gross_earnings: Decimal
    commission_amount: Decimal
    penalties_amount: Decimal
    carried_forward_in: Decimal
    eligible_payout_before_tds: Decimal
    tds_amount: Decimal
    net_payout: Decimal
    carried_forward_out: Decimal
    status: str  # PAID or CARRIED_FORWARD
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
