variable "aws_region" {
  type    = string
  default = "ap-south-1"
}
variable "environment" {
  type    = string
  default = "dev"
  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{0,15}$", var.environment))
    error_message = "Environment must be a lowercase name of at most 16 characters."
  }
}
variable "inventory_regions" {
  type    = list(string)
  default = ["ap-south-1"]
  validation {
    condition     = length(var.inventory_regions) > 0 && alltrue([for r in var.inventory_regions : can(regex("^[a-z]{2}(-gov)?-[a-z]+-[0-9]+$", r))])
    error_message = "Provide at least one valid AWS region."
  }
}
variable "schedule_expression" {
  type    = string
  default = "cron(0 6 * * ? *)"
}
variable "schedule_timezone" {
  type    = string
  default = "Asia/Kolkata"
}
variable "lambda_zip" {
  type    = string
  default = "../../../build/cloudthrift.zip"
}
variable "ebs_monthly_gib_rates_usd" {
  description = "Explicit region -> volume type -> USD per GiB-month assumptions; empty means unknown."
  type        = map(map(number))
  default     = {}
  validation {
    condition     = alltrue(flatten([for types in values(var.ebs_monthly_gib_rates_usd) : [for rate in values(types) : rate >= 0]]))
    error_message = "EBS rates must be non-negative."
  }
}
variable "idle_rules" {
  description = "Idle candidate evaluation rules; review candidates manually."
  type = object({
    evaluation_days        = number
    period_seconds         = number
    cpu_percent            = number
    network_bytes_per_hour = number
    min_coverage           = number
  })
  default = {
    evaluation_days        = 7, period_seconds = 3600, cpu_percent = 5,
    network_bytes_per_hour = 1000000, min_coverage = 0.8
  }
  validation {
    condition     = var.idle_rules.evaluation_days >= 1 && var.idle_rules.evaluation_days <= 14 && floor(var.idle_rules.evaluation_days) == var.idle_rules.evaluation_days && var.idle_rules.period_seconds == 3600 && var.idle_rules.cpu_percent >= 0 && var.idle_rules.cpu_percent <= 100 && var.idle_rules.network_bytes_per_hour >= 0 && var.idle_rules.min_coverage > 0 && var.idle_rules.min_coverage <= 1
    error_message = "Invalid idle detection rules."
  }
}
variable "publish_metrics" {
  description = "Publish billable CloudThrift custom metrics."
  type        = bool
  default     = false
}
variable "publish_service_metrics" {
  description = "Publish additional per-service cost series when metrics are enabled."
  type        = bool
  default     = false
}
variable "enable_alerts" {
  description = "Create SNS and a Lambda errors alarm."
  type        = bool
  default     = false
}
variable "alert_email" {
  type    = string
  default = null
}
variable "monthly_budget_usd" {
  description = "Optional monthly account budget in USD; AWS Budgets does not block spending."
  type        = number
  default     = null
  validation {
    condition     = var.monthly_budget_usd == null ? true : var.monthly_budget_usd > 0
    error_message = "Budget must be positive."
  }
}
variable "enable_remediation" {
  description = "Provision the separately isolated remediation function and approval table."
  type        = bool
  default     = false
}
variable "remediation_dry_run" {
  description = "Keep true unless a separately approved live remediation rollout is intended."
  type        = bool
  default     = true
}
