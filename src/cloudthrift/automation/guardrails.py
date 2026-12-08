"""Fail-closed eligibility checks for a freshly described EC2 instance."""

from typing import Any


def check(instance: dict[str, Any], action: str) -> tuple[bool, str]:
    if action not in {"start", "stop"}:
        return False, "unsupported_action"
    tags = {
        str(t.get("Key", "")).lower(): str(t.get("Value", "")).strip().lower()
        for t in instance.get("Tags", [])
    }
    if (
        tags.get("environment")
        not in {"dev", "development", "test", "testing", "staging", "sandbox"}
        or tags.get("autoshutdown") != "true"
        or tags.get("managedby") != "cloudthrift"
    ):
        return False, "missing_nonproduction_opt_in"
    if (
        tags.get("critical", "") not in {"", "false", "no", "0"}
        or tags.get("cloudthriftexempt", "") not in {"", "false", "no", "0"}
        or tags.get("production", "") not in {"", "false", "no", "0"}
        or any(
            key.startswith(
                ("aws:autoscaling:", "aws:eks:", "eks:", "aws:ecs:", "aws:elasticbeanstalk:")
            )
            for key in tags
        )
    ):
        return False, "excluded_workload"
    if instance.get("InstanceLifecycle") not in {None, "on-demand"}:
        return False, "unsupported_lifecycle"
    if instance.get("RootDeviceType") != "ebs":
        return False, "unsupported_root_device"
    if any(mapping.get("VirtualName") for mapping in instance.get("BlockDeviceMappings", [])):
        return False, "instance_store_mapping"
    state = instance.get("State", {}).get("Name")
    if state == ("stopped" if action == "stop" else "running"):
        return True, "already_desired"
    if state != ("running" if action == "stop" else "stopped"):
        return False, "unsupported_state"
    return True, "eligible"
