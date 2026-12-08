from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from cloudthrift.analyzers.idle_ec2 import IdleRules, analyze, eligible
from cloudthrift.collectors.cloudwatch_metrics import collect

NOW = datetime(2026, 12, 8, 12, tzinfo=UTC)
INSTANCE = {
    "instance_id": "i-123",
    "instance_type": "t3.small",
    "region": "ap-south-1",
    "state": "running",
    "launch_time": "2026-11-01T00:00:00+00:00",
    "tags": {},
}


def sample_metrics(hours=168):
    return {
        metric: [
            {"timestamp": (NOW - timedelta(hours=i + 1)).isoformat(), "value": value}
            for i in range(hours)
        ]
        for metric, value in (("CPUUtilization", 1), ("NetworkIn", 100), ("NetworkOut", 100))
    }


def test_collection_uses_cloudwatch_units_and_preserves_missing_points():
    client = Mock()
    client.get_metric_statistics.side_effect = [
        {"Datapoints": [{"Timestamp": NOW, "Average": 2.0}]},
        {"Datapoints": []},
        {"Datapoints": [{"Timestamp": NOW, "Sum": 5}]},
    ]
    result = collect(client, "i-123", NOW - timedelta(days=7), NOW)
    assert result["CPUUtilization"][0]["value"] == 2
    assert result["NetworkIn"] == []
    assert [c.kwargs["Statistics"] for c in client.get_metric_statistics.call_args_list] == [
        ["Average"],
        ["Sum"],
        ["Sum"],
    ]


def test_cloudwatch_errors_propagate():
    client = Mock()
    client.get_metric_statistics.side_effect = RuntimeError("throttled")
    with pytest.raises(RuntimeError):
        collect(client, "i-123", NOW - timedelta(days=1), NOW)


def test_idle_is_advisory_and_requires_full_window_age():
    finding = analyze(INSTANCE, sample_metrics(), NOW)
    assert finding["finding_type"] == "idle_ec2"
    assert finding["evidence"]["hours_with_all_metrics"] == 168
    assert "Review" in finding["recommendation"]
    assert not eligible({**INSTANCE, "launch_time": (NOW - timedelta(days=1)).isoformat()}, NOW)


@pytest.mark.parametrize(
    "change",
    [
        {"state": "stopped"},
        {"auto_scaling_group": "workers"},
        {"tags": {"Environment": "Production"}},
        {"tags": {"Critical": "true"}},
        {"tags": {"CloudThriftExempt": "true"}},
    ],
)
def test_exclusions(change):
    assert analyze({**INSTANCE, **change}, sample_metrics(), NOW) is None


def test_missing_and_disjoint_metrics_are_not_idle():
    metrics = sample_metrics(100)
    assert analyze(INSTANCE, metrics, NOW) is None
    metrics = sample_metrics()
    metrics["NetworkIn"] = []
    assert analyze(INSTANCE, metrics, NOW) is None


def test_spike_in_either_cpu_or_network_blocks_candidate():
    metrics = sample_metrics()
    metrics["CPUUtilization"][0]["value"] = 90
    assert analyze(INSTANCE, metrics, NOW) is None
    metrics = sample_metrics()
    metrics["NetworkOut"][0]["value"] = 1_000_000
    assert analyze(INSTANCE, metrics, NOW) is None


def test_invalid_rules():
    with pytest.raises(ValueError):
        IdleRules(min_coverage=0)
