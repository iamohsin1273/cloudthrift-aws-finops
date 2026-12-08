"""Approval-gated EC2 operations; each live attempt consumes one approval."""

import re
import time
from typing import Any

from cloudthrift.automation.guardrails import check

_INSTANCE_ID = re.compile(r"^i-(?:[0-9a-f]{8}|[0-9a-f]{17})$")
_REGION = re.compile(r"^[a-z]{2}(?:-gov)?-[a-z]+-\d+$")


def execute(
    ec2: Any,
    dynamodb: Any,
    table: str,
    *,
    region: str,
    action: str,
    instance_id: str,
    approval_id: str | None,
    dry_run: bool,
    now: int | None = None,
) -> dict[str, Any]:
    """Describe and check again just before action; fail closed on missing approval.

    Approval table writers must be separate from invokers and this execution role.
    Consumed approvals are not restored on failures or uncertain API outcomes.
    """
    result = {"region": region, "action": action, "instance_id": instance_id, "dry_run": dry_run}
    if (
        not _REGION.fullmatch(region)
        or not _INSTANCE_ID.fullmatch(instance_id)
        or action not in {"start", "stop"}
    ):
        return {**result, "outcome": "invalid_request"}
    try:
        response = ec2.describe_instances(InstanceIds=[instance_id])
        matches = [
            i
            for r in response.get("Reservations", [])
            for i in r.get("Instances", [])
            if i.get("InstanceId") == instance_id
        ]
        if len(matches) != 1:
            return {**result, "outcome": "instance_not_found"}
        allowed, reason = check(matches[0], action)
        if not allowed or reason == "already_desired":
            return {**result, "outcome": reason}
        if dry_run:
            return {**result, "outcome": "would_" + action}
        if not table or not isinstance(approval_id, str) or not 1 <= len(approval_id) <= 128:
            return {**result, "outcome": "approval_required"}
        # This condition is evaluated atomically by DynamoDB; a caller cannot supply approval data.
        dynamodb.update_item(
            TableName=table,
            Key={"approval_id": {"S": approval_id}},
            UpdateExpression="SET #status = :consumed, consumed_at = :now",
            ConditionExpression=(
                "#status = :approved AND resource_id = :resource AND "
                "#action = :action AND #region = :region AND expires_at > :now"
            ),
            ExpressionAttributeNames={
                "#status": "status",
                "#action": "action",
                "#region": "region",
            },
            ExpressionAttributeValues={
                ":approved": {"S": "APPROVED"},
                ":consumed": {"S": "CONSUMED"},
                ":resource": {"S": instance_id},
                ":action": {"S": action},
                ":region": {"S": region},
                ":now": {"N": str(int(time.time()) if now is None else now)},
            },
        )
        if action == "stop":
            ec2.stop_instances(InstanceIds=[instance_id])
        else:
            ec2.start_instances(InstanceIds=[instance_id])
        return {**result, "outcome": "requested_" + action}
    except Exception as exc:
        # No tag values or raw service messages are logged or returned.
        return {**result, "outcome": "error", "error_type": type(exc).__name__}
