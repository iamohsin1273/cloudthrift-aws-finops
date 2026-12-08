# CloudThrift dashboards

Open [demo-preview.html](demo-preview.html) directly in a browser to see an offline preview. **All values in that page are synthetic** and it does not contact AWS. It is an illustrative UI, not the Grafana dashboard or a report of actual spending.

The separate provisioned Grafana dashboard queries CloudWatch namespace `CloudThrift`. Empty panels mean data was not published or is unavailable; they do not mean zero. Cost data is USD only, is based on Cost Explorer unblended costs through the prior UTC day, and may be delayed or revised. The previous-day panel plots the value when collected. Candidate counts are advisory. Savings appear only when every recommendation has an estimate; they are not verified savings. Service series need optional per-service publishing and increase metric cardinality and costs. Budget status and automation success/failure are not yet implemented in this dashboard.

After separately approved deployment and explicit enablement of metric publishing, configure Grafana with an AWS credential provider having read-only CloudWatch metrics permissions (`cloudwatch:ListMetrics`, `cloudwatch:GetMetricData`, and `cloudwatch:GetMetricStatistics`, as applicable). Use temporary credentials or a role. This Compose file does not mount local AWS credentials; supply credentials securely using a local override appropriate for your environment. Never bake credentials into the image or commit them. Check Grafana's AWS authentication documentation for supported credential providers.

To run Grafana locally, install/start Docker, set a strong local password, then from this directory run:

```powershell
$env:GRAFANA_ADMIN_PASSWORD = '<choose-a-strong-password>'
docker compose up -d
```

Visit `http://localhost:3000`; log in as `admin` with that password and open **CloudThrift — CloudWatch (real data)**. Grafana binds to loopback only. Data is retained in a Docker named volume; `docker compose down` stops the service without deleting it. Do not run `down -v` unless intentionally deleting that data. To regenerate the dashboard JSON after editing its definition, run `py -3.12 dashboards/build_dashboard.py` from the repository root.

Custom CloudWatch metrics, especially per-service dimensions, can incur charges. Publishing is opt-in: set `publish_metrics = true` and, only if needed, `publish_service_metrics = true` in Terraform. Grafana needs network access to AWS only for the real datasource; opening the static demo needs no Docker or AWS access. Live datasource and dashboard queries have not been tested against AWS.
