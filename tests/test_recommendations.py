import pytest

from cloudthrift.recommendations.engine import generate
from cloudthrift.recommendations.savings_estimator import ebs_storage_monthly, ec2_shutdown_monthly


def test_explicit_rates_and_missing_prices():
    assert ebs_storage_monthly("ap-south-1", "gp3", 100, {"ap-south-1": {"gp3": "0.08"}}) == "8.00"
    assert ebs_storage_monthly("other", "gp3", 100, {}) is None
    assert (
        ec2_shutdown_monthly("ap-south-1", "t3.small", 120, {"ap-south-1": {"t3.small": "0.02"}})
        == "2.40"
    )
    assert ec2_shutdown_monthly("ap-south-1", "t3.small", None, {}) is None


@pytest.mark.parametrize("bad", [-1, "NaN", "Infinity", "invalid"])
def test_invalid_rate_or_size_rejected(bad):
    with pytest.raises(ValueError):
        ebs_storage_monthly("r", "gp3", 10, {"r": {"gp3": bad}})
    with pytest.raises(ValueError):
        ebs_storage_monthly("r", "gp3", bad, {})


def test_hours_guard_and_zero():
    with pytest.raises(ValueError):
        ec2_shutdown_monthly("r", "x", 745, {"r": {"x": 1}})
    assert ec2_shutdown_monthly("r", "x", 0, {"r": {"x": 1}}) == "0.00"


def test_recommendations_are_advisory_and_distinguish_unknown():
    findings = [{"resource_id": "i-1", "region": "r", "instance_type": "x", "evidence": {"cpu": 1}}]
    volumes = [{"volume_id": "vol-1", "region": "r", "volume_type": "gp3", "size_gib": 20}]
    ec2, ebs = generate(findings, volumes, ebs_rates={"r": {"gp3": "0.10"}})
    assert ec2["estimated_monthly_savings_usd"] is None
    assert ec2["savings_status"] == "unknown"
    assert ebs["estimated_monthly_savings_usd"] == "2.00"
    assert all(item["requires_approval"] for item in (ec2, ebs))
    assert "charges continue" in ec2["assumptions"][1]
