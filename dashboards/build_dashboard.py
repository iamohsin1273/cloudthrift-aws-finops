"""Generate a Grafana dashboard for the optional real CloudWatch metrics."""

import json
from pathlib import Path


def panel(number: int, title: str, metric: str, x: int, y: int, *, service: bool = False) -> dict:
    return {
        "id": number,
        "title": title,
        "type": "timeseries",
        "datasource": {"type": "cloudwatch", "uid": "cloudwatch"},
        "gridPos": {"x": x, "y": y, "w": 12, "h": 8},
        "targets": [
            {
                "refId": "A",
                "region": "default",
                "namespace": "CloudThrift",
                "metricName": metric,
                "statistic": "Average",
                "period": "86400",
                "queryMode": "Metrics",
                "metricQueryType": 0,
                "dimensions": {"Service": "*"} if service else {},
                "matchExact": True,
            }
        ],
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}},
    }


dashboard = {
    "uid": "cloudthrift-real",
    "title": "CloudThrift — CloudWatch (real data)",
    "schemaVersion": 39,
    "version": 1,
    "editable": True,
    "description": "Only published CloudThrift metrics. Empty panels mean no data, not zero.",
    "time": {"from": "now-30d", "to": "now"},
    "panels": [
        panel(1, "Previous UTC day spend (USD)", "PreviousDayUSD", 0, 0),
        panel(2, "Month to date through prior UTC day (USD)", "MonthToDateUSD", 12, 0),
        panel(3, "Idle EC2 candidates", "IdleEC2Candidates", 0, 8),
        panel(4, "Unattached EBS volumes", "UnattachedEBSVolumes", 12, 8),
        panel(
            5,
            "Estimated monthly savings, when all inputs known (USD)",
            "EstimatedMonthlySavingsUSD",
            0,
            16,
        ),
        panel(
            6,
            "Service month to date (USD; optional series)",
            "ServiceMonthToDateUSD",
            12,
            16,
            service=True,
        ),
    ],
}
target = Path(__file__).parent / "definitions" / "cloudthrift.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
