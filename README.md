# CloudThrift

**Monitor Smarter. Spend Less. Automate Everything.**

CloudThrift is a serverless AWS FinOps portfolio project. Phase 1 collects account-visible Cost Explorer spending and an explicitly configured set of regional EC2 inventories into private, versioned S3 reports. It is implemented locally; deployment and real-data verification have not been performed.

```mermaid
flowchart LR
  Scheduler[EventBridge Scheduler] --> Lambda[Collector Lambda]
  CE[Cost Explorer] --> Lambda
  EC2[EC2 regions] --> Lambda
  Lambda --> S3[Private S3 reports]
  Lambda --> Logs[CloudWatch logs]
```

The application uses Python 3.12, Boto3, Terraform, S3, Lambda, EventBridge Scheduler, IAM and CloudWatch Logs. The collector cannot alter EC2 resources. GitHub Actions validates changes; the workflows do not deploy.

## Status and scope

Implemented locally: daily service-grouped unblended costs, multi-region EC2 inventory, conservative idle EC2 candidates, unattached EBS inventory and advisory recommendations, partial-failure reporting, and Terraform. Cost Explorer may return estimated and delayed data. Its scope depends on the caller's billing permissions: a management account may see organization data. EC2 and EBS inventory are in the caller account and only configured regions. Tags are included in reports and can contain sensitive values; restrict bucket access.

Available locally: a [synthetic dashboard preview](dashboards/demo-preview.html), optional Grafana configuration and metrics publisher, an optional alerts/budget module, and a guarded dry-run remediation implementation. These are not deployed or verified against AWS. See [dashboard setup](dashboards/README.md), [remediation safeguards](docs/remediation.md), [CI deployment](docs/ci-deployment.md), and [progress](docs/implementation-progress.md).

Still incomplete: scheduled remediation and an independent approval-creation workflow; budget and automation panels; verified savings; live AWS/Grafana testing and a security audit. No deployment or repository configuration has been performed.

Idle findings require a seven-day window by default, at least 80% overlapping hourly CPU and network samples, and low observed peaks. Production, critical, exempt, and Auto Scaling-tagged instances are excluded. Launch age does not prove continuous uptime, and insufficient data is not proof of idleness. No resource is changed. Configure `idle_rules` and optional `ebs_monthly_gib_rates_usd` in Terraform; no default price is assumed. For example, `ebs_monthly_gib_rates_usd = { "ap-south-1" = { gp3 = 0.10 } }` is a **hypothetical** input, not a current AWS price. Without rates, savings are unknown. EC2 savings remain unknown in the deployed collector because no hourly price or shutdown schedule is configured. Estimates are not verified savings.

## Local development

On Windows with the Python launcher:

```powershell
py -3.12 -m pip install -e '.[dev]'
py -3.12 -m ruff check .
py -3.12 -m ruff format --check .
py -3.12 -m pytest -q
py -3.12 scripts/package_lambda.py
terraform fmt -check -recursive terraform
terraform -chdir=terraform/bootstrap init -backend=false
terraform -chdir=terraform/bootstrap validate
terraform -chdir=terraform/environments/dev init -backend=false
terraform -chdir=terraform/environments/dev validate
```

Tests mock AWS and need no credentials. The source-only ZIP has normalized file ordering and timestamps; Lambda supplies Boto3 and botocore, so runtime SDK updates are outside this repository's control. Use IAM Identity Center or other temporary credentials for AWS operations.

See [deployment and cleanup](docs/deployment.md), [architecture and schema](architecture/architecture.md), [security](docs/security.md), and [cost assumptions](docs/cost-estimation.md). Review before seeking explicit approval to deploy. AWS Budgets, even if added later, does not prevent charges.

An [offline infrastructure plan review](docs/infrastructure-plan-review.md) shows synthetic bootstrap and application plans without AWS access. It is not an applyable or account-specific plan.

## Repository

`src/cloudthrift` contains collectors, reporting and a handler; `terraform` holds bootstrap, environment and reusable modules; `tests` contains mocked tests; `scripts` packages Lambda; `.github/workflows` validates changes. `build/` and Terraform state are ignored.
