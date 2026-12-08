data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}
locals {
  name = "cloudthrift-${var.environment}"
}
module "storage" {
  source      = "../../modules/report-storage"
  bucket_name = "${local.name}-reports-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
}
module "collector" {
  source                    = "../../modules/collector-lambda"
  name                      = local.name
  bucket_arn                = module.storage.arn
  bucket_name               = module.storage.name
  inventory_regions         = var.inventory_regions
  lambda_zip                = var.lambda_zip
  ebs_monthly_gib_rates_usd = var.ebs_monthly_gib_rates_usd
  idle_rules                = var.idle_rules
  publish_metrics           = var.publish_metrics
  publish_service_metrics   = var.publish_service_metrics
}
module "monitoring" {
  source             = "../../modules/monitoring"
  count              = var.enable_alerts ? 1 : 0
  name               = local.name
  collector_name     = module.collector.name
  account_id         = data.aws_caller_identity.current.account_id
  alert_email        = var.alert_email
  monthly_budget_usd = var.monthly_budget_usd
}
module "remediation" {
  count      = var.enable_remediation ? 1 : 0
  source     = "../../modules/remediation"
  name       = local.name
  account_id = data.aws_caller_identity.current.account_id
  lambda_zip = var.lambda_zip
  dry_run    = var.remediation_dry_run
}
module "schedule" {
  source              = "../../modules/scheduler"
  name                = local.name
  lambda_arn          = module.collector.arn
  schedule_expression = var.schedule_expression
  timezone            = var.schedule_timezone
}
