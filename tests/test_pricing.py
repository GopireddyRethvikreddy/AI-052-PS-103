"""Tests for pricing engine: base, surge, packages, coupons, and Rs 100 floor."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from src.models.coupon import Coupon
from src.models.exceptions import ValidationError
from src.models.package import Package
from src.services.pricing_service import PricingService


def test_base_pricing_durations() -> None:
    svc = PricingService()
    dt = datetime(2026, 10, 10, 11, 0)  # Saturday, no surge
    assert svc.calculate_price(Decimal("600"), 30, dt, eligible_tutor_count=1).final_price == Decimal("300.00")
    assert svc.calculate_price(Decimal("600"), 45, dt, eligible_tutor_count=1).final_price == Decimal("450.00")
    assert svc.calculate_price(Decimal("600"), 60, dt, eligible_tutor_count=1).final_price == Decimal("600.00")


def test_surge_applies_weekday_evening_lt_3_tutors() -> None:
    svc = PricingService()
    dt = datetime(2026, 10, 5, 18, 30)  # Monday 18:30
    res = svc.calculate_price(Decimal("800"), 60, dt, eligible_tutor_count=2)
    assert res.surge_applied is True
    assert res.surge_amount == Decimal("200.00")
    assert res.final_price == Decimal("1000.00")


def test_surge_not_applied_on_weekend() -> None:
    svc = PricingService()
    dt = datetime(2026, 10, 10, 19, 0)  # Saturday 19:00
    res = svc.calculate_price(Decimal("800"), 60, dt, eligible_tutor_count=1)
    assert res.surge_applied is False
    assert res.final_price == Decimal("800.00")


def test_package_discount_excludes_surge() -> None:
    svc = PricingService()
    purchased = datetime(2026, 10, 1, 10, 0)
    pkg = Package.create("PKG1", "S1", "T1", pack_size=8, purchased_at=purchased)
    dt = datetime(2026, 10, 5, 19, 0)  # Weekday evening, <3 tutors

    res = svc.calculate_price(
        Decimal("1000"), 60, dt, eligible_tutor_count=1, package=pkg, tutor_id="T1"
    )
    assert res.package_discount_amount == Decimal("100.00")
    assert res.surge_applied is False
    assert res.final_price == Decimal("900.00")


def test_package_wrong_tutor_rejected() -> None:
    svc = PricingService()
    pkg = Package.create("PKG1", "S1", "T1", pack_size=16, purchased_at=datetime(2026, 10, 1, 10, 0))
    with pytest.raises(ValidationError):
        svc.calculate_price(
            Decimal("1000"), 60, datetime(2026, 10, 5, 10, 0), 1, package=pkg, tutor_id="T2"
        )


def test_coupon_applied_last_with_100_floor() -> None:
    svc = PricingService()
    coupon = Coupon("CPN1", "S1", Decimal("0.20"), datetime(2026, 10, 1, 10, 0))
    res = svc.calculate_price(
        Decimal("220"), 30, datetime(2026, 10, 10, 10, 0), 1, coupon=coupon
    )
    assert res.base_price == Decimal("110.00")
    assert res.final_price == Decimal("100.00")
    assert res.coupon_discount_amount == Decimal("10.00")
