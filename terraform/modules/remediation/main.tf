variable "name" { type = string }
variable "account_id" { type = string }
variable "lambda_zip" { type = string }
variable "dry_run" { type = bool }
data "aws_partition" "current" {}
data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}
resource "aws_dynamodb_table" "approvals" {
  name         = "${var.name}-approvals"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "approval_id"
  attribute {
    name = "approval_id"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}
resource "aws_iam_role" "lambda" {
  name               = "${var.name}-remediation"
  assume_role_policy = data.aws_iam_policy_document.trust.json
}
resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.name}-remediation"
  retention_in_days = 14
}
data "aws_iam_policy_document" "lambda" {
  statement {
    actions   = ["ec2:DescribeInstances"]
    resources = ["*"]
  }
  statement {
    actions   = ["ec2:StartInstances", "ec2:StopInstances"]
    resources = ["arn:${data.aws_partition.current.partition}:ec2:*:${var.account_id}:instance/*"]
    condition {
      test     = "StringEquals"
      variable = "ec2:ResourceTag/ManagedBy"
      values   = ["CloudThrift"]
    }
    condition {
      test     = "StringEquals"
      variable = "ec2:ResourceTag/AutoShutdown"
      values   = ["true"]
    }
    condition {
      test     = "StringEquals"
      variable = "ec2:ResourceTag/Environment"
      values   = ["dev", "development", "test", "testing", "staging", "sandbox"]
    }
  }
  statement {
    actions   = ["dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.approvals.arn]
  }
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda.arn}:*"]
  }
}
resource "aws_iam_role_policy" "lambda" {
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.lambda.json
}
resource "aws_lambda_function" "this" {
  function_name                  = "${var.name}-remediation"
  role                           = aws_iam_role.lambda.arn
  runtime                        = "python3.12"
  handler                        = "cloudthrift.handlers.remediation.handler"
  filename                       = var.lambda_zip
  source_code_hash               = filebase64sha256(var.lambda_zip)
  timeout                        = 300
  reserved_concurrent_executions = 1
  environment {
    variables = { REMEDIATION_DRY_RUN = tostring(var.dry_run), APPROVAL_TABLE = aws_dynamodb_table.approvals.name }
  }
  depends_on = [aws_iam_role_policy.lambda, aws_cloudwatch_log_group.lambda]
}
output "approval_table" { value = aws_dynamodb_table.approvals.name }
output "function_name" { value = aws_lambda_function.this.function_name }
