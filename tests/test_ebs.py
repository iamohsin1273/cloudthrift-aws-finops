from unittest.mock import Mock

import pytest

from cloudthrift.analyzers import unused_ebs
from cloudthrift.collectors import ebs_inventory


def test_paginated_ebs_inventory_and_normalization():
    client = Mock()
    paginator = client.get_paginator.return_value
    paginator.paginate.return_value = [
        {
            "Volumes": [
                {
                    "VolumeId": "vol-1",
                    "State": "available",
                    "VolumeType": "gp3",
                    "Size": 20,
                    "AvailabilityZone": "ap-south-1a",
                    "Attachments": [],
                    "Encrypted": True,
                    "Iops": 3000,
                    "Throughput": 125,
                    "Tags": [{"Key": "Name", "Value": "data"}],
                }
            ]
        },
        {"Volumes": [{"VolumeId": "vol-2", "State": "available", "Attachments": []}]},
    ]
    result = ebs_inventory.collect(client, "ap-south-1")
    paginator.paginate.assert_called_once_with(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )
    assert [item["volume_id"] for item in result] == ["vol-1", "vol-2"]
    assert result[0]["size_gib"] == 20
    assert result[0]["region"] == "ap-south-1"
    assert result[0]["tags"] == {"Name": "data"}
    assert result[0]["iops"] == 3000
    assert result[0]["throughput"] == 125


def test_partial_page_failure_propagates():
    def pages():
        yield {"Volumes": [{"VolumeId": "vol-1"}]}
        raise RuntimeError("API unavailable")

    client = Mock()
    client.get_paginator.return_value.paginate.return_value = pages()
    with pytest.raises(RuntimeError, match="API unavailable"):
        ebs_inventory.collect(client, "ap-south-1")


def test_only_confirmed_unattached_available_volumes_are_candidates():
    volumes = [
        {"volume_id": "vol-good", "state": "available", "attachments": []},
        {"volume_id": "vol-busy", "state": "in-use", "attachments": []},
        {"volume_id": "vol-unknown", "state": "available"},
        {"volume_id": "vol-attached", "state": "available", "attachments": [{}]},
    ]
    assert [volume["volume_id"] for volume in unused_ebs.find(volumes)] == ["vol-good"]
