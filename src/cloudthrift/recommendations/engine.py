"""Translate candidates into reviewable, non-automated recommendations."""

from typing import Any

from cloudthrift.recommendations.savings_estimator import ebs_storage_monthly, ec2_shutdown_monthly


def generate(
    idle_findings: list[dict[str, Any]],
    unattached_volumes: list[dict[str, Any]],
    *,
    ebs_rates: dict[str, dict[str, Any]] | None = None,
    ec2_rates: dict[str, dict[str, Any]] | None = None,
    monthly_stopped_hours: Any | None = None,
) -> list[dict[str, Any]]:
    """Rates map region to resource type to USD/GiB-month or USD/hour, respectively."""
    recommendations = []
    for finding in idle_findings:
        region = finding["region"]
        kind = finding.get("instance_type") or ""
        estimate = ec2_shutdown_monthly(region, kind, monthly_stopped_hours, ec2_rates or {})
        rate = (ec2_rates or {}).get(region, {}).get(kind)
        recommendations.append(
            {
                "resource_id": finding["resource_id"],
                "resource_type": "EC2",
                "region": region,
                "recommendation": "Review for scheduled shutdown",
                "estimated_monthly_savings_usd": estimate,
                "currency": "USD",
                "savings_status": "estimate" if estimate is not None else "unknown",
                "confidence": "low",
                "risk": "requires assessment",
                "requires_approval": True,
                "evidence": finding.get("evidence", {}),
                "estimate_basis": {
                    "instance_type": kind or None,
                    "usd_per_hour": str(rate) if rate is not None else None,
                    "stopped_hours_per_month": (
                        str(monthly_stopped_hours) if monthly_stopped_hours is not None else None
                    ),
                },
                "assumptions": [
                    "User-supplied USD per instance-hour and stopped hours per month.",
                    "Compute only; EBS and other charges continue while stopped.",
                    "Candidate requires workload review; low utilization does not prove idleness.",
                ],
            }
        )
    for volume in unattached_volumes:
        region = volume["region"]
        estimate = ebs_storage_monthly(
            region, volume["volume_type"], volume["size_gib"], ebs_rates or {}
        )
        rate = (ebs_rates or {}).get(region, {}).get(volume["volume_type"])
        recommendations.append(
            {
                "resource_id": volume["volume_id"],
                "resource_type": "EBS",
                "region": region,
                "recommendation": "Review unattached volume and retention requirements",
                "estimated_monthly_savings_usd": estimate,
                "currency": "USD",
                "savings_status": "estimate" if estimate is not None else "unknown",
                "confidence": "low",
                "risk": "potential data loss",
                "requires_approval": True,
                "evidence": {"volume_type": volume["volume_type"], "size_gib": volume["size_gib"]},
                "estimate_basis": {
                    "usd_per_gib_month": str(rate) if rate is not None else None,
                    "size_gib": volume["size_gib"],
                },
                "assumptions": [
                    "User-supplied USD per GiB-month; base storage only.",
                    "Assumes full month of storage avoided after separately approved removal.",
                    "Provisioned IOPS, throughput, snapshots, and other charges excluded.",
                ],
            }
        )
    return recommendations
