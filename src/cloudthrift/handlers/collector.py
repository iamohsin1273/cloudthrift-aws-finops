"""Collector orchestration. Partial results are persisted and then reported as failure."""

import hashlib
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
from botocore.config import Config

from cloudthrift.analyzers import idle_ec2, unused_ebs
from cloudthrift.collectors import cloudwatch_metrics, cost_explorer, ebs_inventory, ec2_inventory
from cloudthrift.recommendations.engine import generate
from cloudthrift.reporting import metrics_publisher
from cloudthrift.reporting.report import build_costs, upload

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
RETRIES = Config(retries={"max_attempts": 5, "mode": "standard"})


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    regions = list(
        dict.fromkeys(r.strip() for r in os.environ["INVENTORY_REGIONS"].split(",") if r.strip())
    )
    if not regions:
        raise ValueError("At least one inventory region is required")
    session = boto3.session.Session()
    account = session.client("sts", config=RETRIES).get_caller_identity()["Account"]
    status: dict[str, Any] = {}
    report: dict[str, Any] = {
        "schema_version": "1.1",
        "project": "CloudThrift",
        "generated_at": now.isoformat(),
        "account_id": account,
        "billing_scope": "caller account Cost Explorer scope",
        "inventory_regions": regions,
        "cost_summary": None,
        "service_costs": [],
        "ec2_inventory": [],
        "ebs_inventory": [],
        "findings": [],
        "recommendations": [],
        "collection_status": status,
    }
    try:
        raw = cost_explorer.collect(
            session.client("ce", region_name="us-east-1", config=RETRIES), now.date()
        )
        report["cost_summary"], report["service_costs"] = build_costs(raw, now)
        status["cost_explorer"] = {"ok": True}
    except Exception as exc:
        status["cost_explorer"] = {"ok": False, "error_type": type(exc).__name__}
    rules = idle_ec2.IdleRules(**json.loads(os.environ.get("IDLE_RULES", "{}")))
    end = now.replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=rules.evaluation_days)
    for region in regions:
        instances = []
        try:
            ec2 = session.client("ec2", region_name=region, config=RETRIES)
            instances = ec2_inventory.collect(ec2, region)
            report["ec2_inventory"].extend(instances)
            status[f"ec2:{region}"] = {"ok": True}
        except Exception as exc:
            status[f"ec2:{region}"] = {"ok": False, "error_type": type(exc).__name__}
        try:
            ec2 = session.client("ec2", region_name=region, config=RETRIES)
            report["ebs_inventory"].extend(ebs_inventory.collect(ec2, region))
            status[f"ebs:{region}"] = {"ok": True}
        except Exception as exc:
            status[f"ebs:{region}"] = {"ok": False, "error_type": type(exc).__name__}
        failed_metrics = 0
        for instance in instances:
            if not idle_ec2.eligible(instance, end, rules):
                continue
            try:
                metrics = cloudwatch_metrics.collect(
                    session.client("cloudwatch", region_name=region, config=RETRIES),
                    instance["instance_id"],
                    start,
                    end,
                    rules.period_seconds,
                )
                finding = idle_ec2.analyze(instance, metrics, end, rules)
                if finding:
                    report["findings"].append(finding)
            except Exception:
                failed_metrics += 1
        status[f"metrics:{region}"] = {
            "ok": failed_metrics == 0 and status[f"ec2:{region}"]["ok"],
            "failed_instances": failed_metrics,
        }
    unattached = unused_ebs.find(report["ebs_inventory"])
    idle_findings = report["findings"][:]
    report["findings"].extend(
        {
            "resource_id": volume["volume_id"],
            "resource_type": "EBS",
            "region": volume["region"],
            "finding_type": "unattached_ebs",
        }
        for volume in unattached
    )
    report["recommendations"] = generate(
        idle_findings,
        unattached,
        ebs_rates=json.loads(os.environ.get("EBS_MONTHLY_GIB_RATES_USD", "{}")),
        ec2_rates={},
        monthly_stopped_hours=None,
    )
    if os.environ.get("PUBLISH_METRICS", "false").lower() == "true":
        try:
            metrics_publisher.publish(
                session.client("cloudwatch", config=RETRIES),
                report,
                include_service_metrics=os.environ.get("PUBLISH_SERVICE_METRICS", "false").lower()
                == "true",
            )
            status["publish_metrics"] = {"ok": True}
        except Exception as exc:
            status["publish_metrics"] = {"ok": False, "error_type": type(exc).__name__}
    # Scheduler supplies a stable scheduled time; retries overwrite the same object.
    scheduled = event.get("scheduled_time")
    partition_time = datetime.fromisoformat(scheduled.replace("Z", "+00:00")) if scheduled else now
    request_id = (
        hashlib.sha256(scheduled.encode()).hexdigest() if scheduled else context.aws_request_id
    )
    key = upload(
        session.client("s3", config=RETRIES),
        os.environ["REPORT_BUCKET"],
        report,
        request_id,
        partition_time,
    )
    LOG.info(json.dumps({"event": "report_uploaded", "key": key, "status": status}))
    if not all(item["ok"] for item in status.values()):
        raise RuntimeError("Collection incomplete; see report and structured log")
    return {"status": "complete", "key": key}
