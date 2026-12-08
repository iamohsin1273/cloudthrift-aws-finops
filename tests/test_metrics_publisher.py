from unittest.mock import Mock

import pytest

from cloudthrift.reporting.metrics_publisher import publish


def sample_report():
    return {
        "inventory_regions": ["ap-south-1"],
        "collection_status": {
            "cost_explorer": {"ok": True},
            "ec2:ap-south-1": {"ok": True},
            "metrics:ap-south-1": {"ok": True},
            "ebs:ap-south-1": {"ok": True},
        },
        "cost_summary": {
            "period": {"end_exclusive": "2026-12-08"},
            "daily": [
                {"period": {"End": "2026-12-08"}, "totals": [{"currency": "USD", "amount": "2.5"}]}
            ],
            "month_to_date": [{"currency": "USD", "amount": "20"}],
        },
        "service_costs": [{"service": "EC2", "currency": "USD", "amount": "12"}],
        "findings": [{"finding_type": "idle_ec2"}, {"finding_type": "unattached_ebs"}],
        "recommendations": [{"estimated_monthly_savings_usd": None}],
    }


def test_publishes_known_values_and_not_unknown_savings():
    client = Mock()
    publish(client, sample_report())
    args = client.put_metric_data.call_args.kwargs
    assert args["Namespace"] == "CloudThrift"
    names = {metric["MetricName"] for metric in args["MetricData"]}
    assert names == {
        "PreviousDayUSD",
        "MonthToDateUSD",
        "IdleEC2Candidates",
        "UnattachedEBSVolumes",
    }


def test_incomplete_collections_do_not_emit_misleading_values():
    report = sample_report()
    report["collection_status"]["metrics:ap-south-1"]["ok"] = False
    report["collection_status"]["cost_explorer"]["ok"] = False
    client = Mock()
    publish(client, report)
    assert [
        item["MetricName"] for item in client.put_metric_data.call_args.kwargs["MetricData"]
    ] == ["UnattachedEBSVolumes"]


def test_optional_service_metrics_and_known_savings():
    report = sample_report()
    report["recommendations"] = [{"estimated_monthly_savings_usd": "2.50"}]
    client = Mock()
    publish(client, report, include_service_metrics=True)
    metrics = client.put_metric_data.call_args.kwargs["MetricData"]
    assert (
        next(m for m in metrics if m["MetricName"] == "EstimatedMonthlySavingsUSD")["Value"] == 2.5
    )
    assert (
        next(m for m in metrics if m["MetricName"] == "ServiceMonthToDateUSD")["Dimensions"][0][
            "Value"
        ]
        == "EC2"
    )


def test_api_errors_propagate():
    client = Mock()
    client.put_metric_data.side_effect = RuntimeError("denied")
    with pytest.raises(RuntimeError):
        publish(client, sample_report())
