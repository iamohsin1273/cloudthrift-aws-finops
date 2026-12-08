from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from cloudthrift.handlers import collector


def test_partial_metrics_and_ebs_recommendation_are_reported(monkeypatch):
    monkeypatch.setenv("REPORT_BUCKET", "bucket")
    monkeypatch.setenv("INVENTORY_REGIONS", "ap-south-1")
    monkeypatch.setenv("EBS_MONTHLY_GIB_RATES_USD", '{"ap-south-1":{"gp3":0.1}}')
    session = Mock()
    session.client.return_value.get_caller_identity.return_value = {"Account": "123"}
    monkeypatch.setattr(collector.boto3.session, "Session", lambda: session)
    monkeypatch.setattr(
        collector.cost_explorer,
        "collect",
        Mock(return_value={"start": "2026-01-01", "end_exclusive": "2026-01-02", "days": []}),
    )
    instance = {
        "instance_id": "i-1",
        "state": "running",
        "launch_time": "2020-01-01T00:00:00+00:00",
        "tags": {},
    }
    monkeypatch.setattr(collector.ec2_inventory, "collect", Mock(return_value=[instance]))
    volume = {
        "volume_id": "vol-1",
        "volume_type": "gp3",
        "size_gib": 10,
        "region": "ap-south-1",
        "state": "available",
        "attachments": [],
    }
    monkeypatch.setattr(collector.ebs_inventory, "collect", Mock(return_value=[volume]))
    monkeypatch.setattr(collector.cloudwatch_metrics, "collect", Mock(side_effect=RuntimeError()))
    upload = Mock(return_value="key")
    monkeypatch.setattr(collector, "upload", upload)
    with pytest.raises(RuntimeError, match="incomplete"):
        collector.handler({}, SimpleNamespace(aws_request_id="test"))
    report = upload.call_args.args[2]
    assert report["collection_status"]["metrics:ap-south-1"]["ok"] is False
    assert report["findings"][0]["finding_type"] == "unattached_ebs"
    assert report["recommendations"][0]["estimated_monthly_savings_usd"] == "1.00"


def test_metrics_failure_is_recorded_and_report_is_uploaded(monkeypatch):
    monkeypatch.setenv("REPORT_BUCKET", "bucket")
    monkeypatch.setenv("INVENTORY_REGIONS", "ap-south-1")
    monkeypatch.setenv("PUBLISH_METRICS", "true")
    session = Mock()
    session.client.return_value.get_caller_identity.return_value = {"Account": "123"}
    monkeypatch.setattr(collector.boto3.session, "Session", lambda: session)
    monkeypatch.setattr(
        collector.cost_explorer,
        "collect",
        Mock(return_value={"start": "2026-01-01", "end_exclusive": "2026-01-02", "days": []}),
    )
    monkeypatch.setattr(collector.ec2_inventory, "collect", Mock(return_value=[]))
    monkeypatch.setattr(collector.ebs_inventory, "collect", Mock(return_value=[]))
    monkeypatch.setattr(collector.metrics_publisher, "publish", Mock(side_effect=RuntimeError()))
    upload = Mock(return_value="key")
    monkeypatch.setattr(collector, "upload", upload)
    with pytest.raises(RuntimeError, match="incomplete"):
        collector.handler({}, SimpleNamespace(aws_request_id="test"))
    assert upload.call_args.args[2]["collection_status"]["publish_metrics"]["ok"] is False
