"""Explicitly invoked, dry-run-by-default remediation Lambda."""

import json
import logging
import os
from typing import Any

import boto3
from botocore.config import Config

from cloudthrift.automation.ec2_scheduler import execute

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)
CONFIG = Config(retries={"max_attempts": 3, "mode": "standard"})


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    configured = os.environ.get("REMEDIATION_DRY_RUN", "true").lower()
    if configured not in {"true", "false"}:
        raise ValueError("REMEDIATION_DRY_RUN must be true or false")
    ids = event.get("instance_ids")
    region = event.get("region")
    action = event.get("action")
    approval_ids = event.get("approval_ids", {})
    requested_dry_run = event.get("dry_run", False)
    if (
        not isinstance(ids, list)
        or not 1 <= len(ids) <= 50
        or not all(isinstance(i, str) for i in ids)
        or len(ids) != len(set(ids))
        or not isinstance(region, str)
        or not isinstance(action, str)
        or not isinstance(approval_ids, dict)
        or not isinstance(requested_dry_run, bool)
    ):
        raise ValueError("Invalid remediation request")
    dry_run = configured == "true" or requested_dry_run
    table = os.environ.get("APPROVAL_TABLE", "")
    if not dry_run and not table:
        raise ValueError("APPROVAL_TABLE is required for live remediation")
    session = boto3.session.Session()
    ec2 = session.client("ec2", region_name=region, config=CONFIG)
    dynamodb = session.client("dynamodb", config=CONFIG) if not dry_run else None
    results = []
    for instance_id in ids:
        result = execute(
            ec2,
            dynamodb,
            table,
            region=region,
            action=action,
            instance_id=instance_id,
            approval_id=approval_ids.get(instance_id),
            dry_run=dry_run,
        )
        LOG.info(
            json.dumps(
                {"event": "remediation_decision", "request_id": context.aws_request_id, **result}
            )
        )
        results.append(result)
    if any(r["outcome"] == "error" for r in results):
        raise RuntimeError("One or more remediation attempts failed; inspect audit logs")
    return {"results": results}
