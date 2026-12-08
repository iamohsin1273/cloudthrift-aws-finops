"""Arithmetic for caller-supplied USD price assumptions, not AWS price discovery."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any


def _nonnegative(value: Any, name: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{name} must be a finite nonnegative number") from exc
    if not number.is_finite() or number < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return number


def _rate(rates: dict[str, dict[str, Any]], region: str, kind: str) -> Decimal | None:
    value = rates.get(region, {}).get(kind)
    return None if value is None else _nonnegative(value, "rate")


def _money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def ebs_storage_monthly(
    region: str, volume_type: str, size_gib: Any, rates: dict[str, dict[str, Any]]
) -> str | None:
    """Estimate base storage in USD/month using an explicit USD/GiB-month rate."""
    size = _nonnegative(size_gib, "size_gib")
    rate = _rate(rates, region, volume_type)
    return None if rate is None else _money(size * rate)


def ec2_shutdown_monthly(
    region: str,
    instance_type: str,
    monthly_stopped_hours: Any | None,
    rates: dict[str, dict[str, Any]],
) -> str | None:
    """Estimate compute-only savings from explicit hours and USD/hour assumptions."""
    if monthly_stopped_hours is None:
        return None
    hours = _nonnegative(monthly_stopped_hours, "monthly_stopped_hours")
    if hours > 744:
        raise ValueError("monthly_stopped_hours cannot exceed 744")
    rate = _rate(rates, region, instance_type)
    return None if rate is None else _money(hours * rate)
