"""Session pricing engine with surge, package discounts, coupons, and floor."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal

from src.models.coupon import Coupon
from src.models.exceptions import ValidationError
from src.models.package import Package
from src.models.session import ALLOWED_DURATIONS

TWO_PLACES = Decimal("0.01")
SURGE_MULTIPLIER = Decimal("1.25")
SURGE_START = time(18, 0)
SURGE_END = time(21, 0)
MINIMUM_COUPON_PRICE = Decimal("100.00")


def round_money(amount: Decimal) -> Decimal:
    """Round a Decimal monetary amount to 2 decimal places using ROUND_HALF_UP."""
    return amount.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class PriceBreakdown:
    """Detailed breakdown of session pricing."""

    base_price: Decimal
    package_discount_amount: Decimal
    surge_applied: bool
    surge_amount: Decimal
    coupon_discount_amount: Decimal
    final_price: Decimal


class PricingService:
    """Computes deterministic session pricing according to BR precedence rules."""

    @staticmethod
    def is_surge_window(start_dt: datetime) -> bool:
        """Return True if start_dt is a weekday between 18:00 and 21:00 inclusive."""
        is_weekday = 0 <= start_dt.weekday() <= 4
        start_t = start_dt.time()
        return is_weekday and (SURGE_START <= start_t <= SURGE_END)

    def calculate_price(
        self,
        hourly_rate: Decimal,
        duration_minutes: int,
        start_dt: datetime,
        eligible_tutor_count: int,
        package: Package | None = None,
        coupon: Coupon | None = None,
        tutor_id: str | None = None,
    ) -> PriceBreakdown:
        """Compute session price following precedence: package -> surge -> coupon -> Rs 100 floor."""
        if duration_minutes not in ALLOWED_DURATIONS:
            raise ValidationError(f"Invalid duration: {duration_minutes}")
        if hourly_rate <= Decimal("0"):
            raise ValidationError("hourly_rate must be positive")

        base_price = round_money(hourly_rate * Decimal(duration_minutes) / Decimal(60))
        current_price = base_price

        # 1. Package discount (and validation)
        package_discount_amount = Decimal("0.00")
        is_package_session = package is not None
        if package is not None:
            if tutor_id is not None and package.tutor_id != tutor_id:
                raise ValidationError(
                    f"Package {package.package_id} is bound to tutor {package.tutor_id}, not {tutor_id}"
                )
            if not package.is_valid_for_session(package.tutor_id, start_dt):
                raise ValidationError(
                    f"Package {package.package_id} is expired, exhausted, or inactive for {start_dt.isoformat()}"
                )
            package_discount_amount = round_money(current_price * package.discount_rate)
            current_price = round_money(current_price - package_discount_amount)

        # 2. Surge pricing (never applied to package sessions)
        surge_applied = False
        surge_amount = Decimal("0.00")
        if (
            not is_package_session
            and self.is_surge_window(start_dt)
            and eligible_tutor_count < 3
        ):
            surge_applied = True
            surge_amount = round_money(current_price * (SURGE_MULTIPLIER - Decimal("1.00")))
            current_price = round_money(current_price + surge_amount)

        # 3. Coupon credit (max one coupon per session, applied last, floor Rs 100)
        coupon_discount_amount = Decimal("0.00")
        if coupon is not None:
            if coupon.is_used:
                raise ValidationError(f"Coupon {coupon.coupon_id} has already been used")
            discounted = round_money(current_price * (Decimal("1.00") - coupon.discount_rate))
            if current_price >= MINIMUM_COUPON_PRICE and discounted < MINIMUM_COUPON_PRICE:
                final_after_coupon = MINIMUM_COUPON_PRICE
            elif current_price < MINIMUM_COUPON_PRICE:
                final_after_coupon = current_price
            else:
                final_after_coupon = discounted
            coupon_discount_amount = round_money(current_price - final_after_coupon)
            current_price = final_after_coupon

        return PriceBreakdown(
            base_price=base_price,
            package_discount_amount=package_discount_amount,
            surge_applied=surge_applied,
            surge_amount=surge_amount,
            coupon_discount_amount=coupon_discount_amount,
            final_price=round_money(current_price),
        )
