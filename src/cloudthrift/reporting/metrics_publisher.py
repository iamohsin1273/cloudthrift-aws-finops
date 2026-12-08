"""Optional CloudWatch metrics derived from a completed collection report.

Costs use USD only. Unknown or incomplete inputs never become zero metrics.
"""

import math
from decimal import Decimal, InvalidOperation
from typing import Any

NAMESPACE = "CloudThrift"


def _amount(value: Any) -> float | None:
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            return None
        result = float(amount)
        return result if math.isfinite(result) else None
    except (InvalidOperation, ValueError, TypeError, OverflowError):
        return None


def _all_ok(status: dict[str, Any], prefix: str, regions: list[str]) -> bool:
    return bool(regions) and all(status.get(f"{prefix}:{r}", {}).get("ok") for r in regions)


def publish(client: Any, report: dict[str, Any], *, include_service_metrics: bool = False) -> None:
    """Publish once per report; retries may duplicate samples, so use Average, not Sum.

    Each optional service dimension adds a billable custom metric. No metric is
    emitted for unknown prices or partial input collections.
    """
    status = report.get("collection_status", {})
    regions = report.get("inventory_regions", [])
    metrics: list[dict[str, Any]] = []

    def add(name: str, value: Any, *, unit: str = "None", service: str | None = None) -> None:
        numeric = _amount(value)
        if numeric is None:
            return
        datum: dict[str, Any] = {"MetricName": name, "Value": numeric, "Unit": unit}
        if service:
            datum["Dimensions"] = [{"Name": "Service", "Value": service}]
        metrics.append(datum)

    summary = report.get("cost_summary")
    if summary and status.get("cost_explorer", {}).get("ok"):
        for total in summary.get("month_to_date", []):
            if total.get("currency") == "USD":
                add("MonthToDateUSD", total.get("amount"))
        end = summary.get("period", {}).get("end_exclusive")
        for day in summary.get("daily", []):
            if day.get("period", {}).get("End") == end:
                for total in day.get("totals", []):
                    if total.get("currency") == "USD":
                        add("PreviousDayUSD", total.get("amount"))
        if include_service_metrics:
            for item in report.get("service_costs", []):
                service = item.get("service")
                if item.get("currency") == "USD" and isinstance(service, str) and service:
                    add("ServiceMonthToDateUSD", item.get("amount"), service=service)

    findings = report.get("findings", [])
    ec2_complete = _all_ok(status, "metrics", regions) and _all_ok(status, "ec2", regions)
    ebs_complete = _all_ok(status, "ebs", regions)
    if ec2_complete:
        add(
            "IdleEC2Candidates",
            sum(f.get("finding_type") == "idle_ec2" for f in findings),
            unit="Count",
        )
    if ebs_complete:
        add(
            "UnattachedEBSVolumes",
            sum(f.get("finding_type") == "unattached_ebs" for f in findings),
            unit="Count",
        )
    recommendations = report.get("recommendations", [])
    if ec2_complete and ebs_complete and recommendations:
        values = [_amount(r.get("estimated_monthly_savings_usd")) for r in recommendations]
        if all(value is not None for value in values):
            add("EstimatedMonthlySavingsUSD", sum(values))
    for offset in range(0, len(metrics), 1000):
        client.put_metric_data(Namespace=NAMESPACE, MetricData=metrics[offset : offset + 1000])
