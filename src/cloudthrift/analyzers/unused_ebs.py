"""Identify volumes to review, not volumes that are safe to delete."""

from typing import Any


def find(volumes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return volumes confirmed available and unattached in the collected snapshot.

    A missing attachment list is unknown, so it cannot establish a finding. The
    snapshot can become stale and must be rechecked before any action.
    """
    return [
        volume
        for volume in volumes
        if volume.get("state") == "available" and volume.get("attachments") == []
    ]
