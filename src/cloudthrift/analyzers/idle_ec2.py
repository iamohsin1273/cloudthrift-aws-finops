"""Conservative idle candidates; this module never changes AWS resources."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass(frozen=True)
class IdleRules:
    evaluation_days: int = 7
    period_seconds: int = 3600
    cpu_percent: float = 5.0
    network_bytes_per_hour: float = 1_000_000
    min_coverage: float = 0.8

    def __post_init__(self) -> None:
        if (
            not 1 <= self.evaluation_days <= 14
            or self.period_seconds != 3600
            or not 0 < self.min_coverage <= 1
            or not 0 <= self.cpu_percent <= 100
            or not math.isfinite(self.network_bytes_per_hour)
            or self.network_bytes_per_hour < 0
        ):
            raise ValueError("Invalid idle detection rules")


def _series(points: list[dict[str, Any]], start: datetime, end: datetime) -> dict[datetime, float]:
    values = {}
    for point in points:
        try:
            timestamp = datetime.fromisoformat(point["timestamp"].replace("Z", "+00:00"))
            value = float(point["value"])
            if timestamp.tzinfo is None or not math.isfinite(value) or value < 0:
                continue
            timestamp = timestamp.astimezone(UTC)
            if (
                start <= timestamp < end
                and timestamp.minute == timestamp.second == timestamp.microsecond == 0
            ):
                values[timestamp] = max(value, values.get(timestamp, 0))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return values


def eligible(instance: dict[str, Any], now: datetime, rules: IdleRules = IdleRules()) -> bool:
    """Screen before API calls; launch age does not prove continuous uptime."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=rules.evaluation_days)
    tags = {str(k).lower(): str(v).strip().lower() for k, v in instance.get("tags", {}).items()}
    if (
        instance.get("state") != "running"
        or instance.get("auto_scaling_group")
        or tags.get("environment") in {"prod", "production"}
        or tags.get("critical") in {"true", "yes", "1"}
        or tags.get("cloudthriftexempt") in {"true", "yes", "1"}
    ):
        return False
    try:
        launch = datetime.fromisoformat(instance["launch_time"].replace("Z", "+00:00"))
        if launch.tzinfo is None or launch > start:
            return False
    except (KeyError, TypeError, ValueError, AttributeError):
        return False
    return True


def analyze(
    instance: dict[str, Any],
    metrics: dict[str, list[dict[str, Any]]],
    now: datetime,
    rules: IdleRules = IdleRules(),
) -> dict[str, Any] | None:
    """Return only review candidates with sufficiently complete, consistently low metrics."""
    if not eligible(instance, now, rules):
        return None
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=rules.evaluation_days)
    names = ("CPUUtilization", "NetworkIn", "NetworkOut")
    series = {name: _series(metrics.get(name, []), start, end) for name in names}
    common = set.intersection(*(set(series[name]) for name in names))
    expected = rules.evaluation_days * 24
    if len(common) < math.ceil(expected * rules.min_coverage):
        return None
    # An observed spike must not disappear just because another metric is missing that hour.
    peak_cpu = max(series["CPUUtilization"].values())
    network_hours = set(series["NetworkIn"]) | set(series["NetworkOut"])
    peak_network = max(
        series["NetworkIn"].get(t, 0) + series["NetworkOut"].get(t, 0) for t in network_hours
    )
    if peak_cpu > rules.cpu_percent or peak_network > rules.network_bytes_per_hour:
        return None
    return {
        "resource_id": instance["instance_id"],
        "resource_type": "EC2",
        "instance_type": instance.get("instance_type"),
        "region": instance.get("region"),
        "finding_type": "idle_ec2",
        "recommendation": "Review for scheduled shutdown",
        "evidence": {
            "window_start": start.isoformat(),
            "window_end_exclusive": end.isoformat(),
            "hours_with_all_metrics": len(common),
            "expected_hours": expected,
            "peak_hourly_average_cpu_percent": peak_cpu,
            "peak_hourly_network_bytes": peak_network,
            "launch_time": instance["launch_time"],
            "note": "Launch age does not prove continuous uptime; low utilization needs review.",
        },
    }
