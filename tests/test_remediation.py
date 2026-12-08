from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cloudthrift.automation.ec2_scheduler import execute
from cloudthrift.automation.guardrails import check
from cloudthrift.handlers import remediation

INSTANCE = "i-0123456789abcdef0"


def instance(**changes):
    value = {
        "InstanceId": INSTANCE,
        "State": {"Name": "running"},
        "RootDeviceType": "ebs",
        "Tags": [
            {"Key": "Environment", "Value": "dev"},
            {"Key": "ManagedBy", "Value": "CloudThrift"},
            {"Key": "AutoShutdown", "Value": "true"},
        ],
    }
    value.update(changes)
    return value


def run(ec2, db, **kwargs):
    values = {
        "region": "ap-south-1",
        "action": "stop",
        "instance_id": INSTANCE,
        "approval_id": "approval-1",
        "dry_run": False,
        "now": 100,
    }
    values.update(kwargs)
    return execute(ec2, db, "approvals", **values)


@pytest.mark.parametrize(
    "change",
    [
        {"RootDeviceType": "instance-store"},
        {"InstanceLifecycle": "spot"},
        {"Tags": [{"Key": "Environment", "Value": "production"}]},
        {"Tags": []},
        {"State": {"Name": "pending"}},
    ],
)
def test_unsafe_instances_are_excluded(change):
    assert check(instance(**change), "stop")[0] is False


@pytest.mark.parametrize(
    "tag", ["aws:autoscaling:groupName", "aws:eks:cluster-name", "Critical", "CloudThriftExempt"]
)
def test_excluded_tags(tag):
    value = instance()
    value["Tags"].append({"Key": tag, "Value": "true"})
    assert not check(value, "stop")[0]


def test_approval_is_bound_and_consumed_before_action():
    ec2, db = Mock(), Mock()
    ec2.describe_instances.return_value = {"Reservations": [{"Instances": [instance()]}]}
    events = []
    db.update_item.side_effect = lambda **kwargs: events.append("approval")
    ec2.stop_instances.side_effect = lambda **kwargs: events.append("stop")
    assert run(ec2, db)["outcome"] == "requested_stop"
    assert events == ["approval", "stop"]
    args = db.update_item.call_args.kwargs
    assert "expires_at > :now" in args["ConditionExpression"]
    assert args["ExpressionAttributeValues"][":resource"]["S"] == INSTANCE
    assert args["ExpressionAttributeValues"][":action"]["S"] == "stop"
    assert args["ExpressionAttributeValues"][":region"]["S"] == "ap-south-1"


def test_rejected_approval_or_dry_run_never_stops():
    ec2, db = Mock(), Mock()
    ec2.describe_instances.return_value = {"Reservations": [{"Instances": [instance()]}]}
    db.update_item.side_effect = RuntimeError("conditional check failed")
    assert run(ec2, db)["outcome"] == "error"
    assert run(ec2, db, dry_run=True)["outcome"] == "would_stop"
    ec2.stop_instances.assert_not_called()


def test_start_and_already_desired_are_idempotent():
    ec2, db = Mock(), Mock()
    ec2.describe_instances.return_value = {"Reservations": [{"Instances": [instance()]}]}
    assert run(ec2, db, action="start")["outcome"] == "already_desired"
    db.update_item.assert_not_called()
    ec2.describe_instances.return_value = {
        "Reservations": [{"Instances": [instance(State={"Name": "stopped"})]}]
    }
    assert run(ec2, db, action="start")["outcome"] == "requested_start"
    ec2.start_instances.assert_called_once_with(InstanceIds=[INSTANCE])


def test_handler_defaults_to_dry_run_even_when_event_requests_live(monkeypatch):
    monkeypatch.delenv("REMEDIATION_DRY_RUN", raising=False)
    session = Mock()
    ec2 = session.client.return_value
    ec2.describe_instances.return_value = {"Reservations": [{"Instances": [instance()]}]}
    monkeypatch.setattr(remediation.boto3.session, "Session", lambda: session)
    event = {"region": "ap-south-1", "action": "stop", "instance_ids": [INSTANCE], "dry_run": False}
    result = remediation.handler(event, SimpleNamespace(aws_request_id="test"))
    assert result["results"][0]["outcome"] == "would_stop"
    ec2.stop_instances.assert_not_called()
    assert session.client.call_count == 1
