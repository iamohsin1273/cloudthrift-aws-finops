"""Retrieve hourly EC2 utilization without treating absent data as zero."""

from datetime import UTC, datetime
from typing import Any


def collect(
    client: Any, instance_id: str, start: datetime, end: datetime, period: int = 3600
) -> dict[str, list[dict[str, Any]]]:
    if start.tzinfo is None or end.tzinfo is None or start >= end or period < 60:
        raise ValueError("A valid timezone-aware interval and period are required")
    result = {}
    for metric, statistic in (
        ("CPUUtilization", "Average"),
        ("NetworkIn", "Sum"),
        ("NetworkOut", "Sum"),
    ):
        response = client.get_metric_statistics(
            Namespace="AWS/EC2",
            MetricName=metric,
            Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
            StartTime=start,
            EndTime=end,
            Period=period,
            Statistics=[statistic],
        )
        result[metric] = [
            {"timestamp": point["Timestamp"].astimezone(UTC).isoformat(), "value": point[statistic]}
            for point in response.get("Datapoints", [])
            if statistic in point
        ]
    return result
