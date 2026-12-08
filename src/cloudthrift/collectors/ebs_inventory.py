"""Collect available EBS volumes, without logging resource tags."""

from typing import Any


def collect(client: Any, region: str) -> list[dict[str, Any]]:
    """Read available volumes from every DescribeVolumes page in one region.

    API failures propagate to the caller so a partial inventory is not marked complete.
    """
    volumes: list[dict[str, Any]] = []
    paginator = client.get_paginator("describe_volumes")
    for page in paginator.paginate(Filters=[{"Name": "status", "Values": ["available"]}]):
        for item in page.get("Volumes", []):
            raw_attachments = item.get("Attachments")
            attachments = (
                [
                    {"instance_id": a.get("InstanceId"), "state": a.get("State")}
                    for a in raw_attachments
                ]
                if raw_attachments is not None
                else None
            )
            volumes.append(
                {
                    "volume_id": item["VolumeId"],
                    "volume_type": item.get("VolumeType"),
                    "size_gib": item.get("Size"),
                    "region": region,
                    "availability_zone": item.get("AvailabilityZone"),
                    "state": item.get("State"),
                    "attachments": attachments,
                    "encrypted": item.get("Encrypted"),
                    "tags": {tag["Key"]: tag.get("Value", "") for tag in item.get("Tags", [])},
                    "iops": item.get("Iops"),
                    "throughput": item.get("Throughput"),
                }
            )
    return volumes
