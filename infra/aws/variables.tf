variable "project_name" {
  description = "Base project name."
  type        = string
  default     = "cloudframe"
}

variable "environment" {
  description = "Deployment environment name."
  type        = string
  default     = "prod"
}

variable "aws_region" {
  description = "AWS region for S3, Secrets Manager, and thumbnailer Lambda."
  type        = string
  default     = "eu-central-1"
}

variable "cors_allowed_origins" {
  description = "Browser origins allowed to PUT/GET presigned objects directly from S3."
  type        = list(string)
  default     = ["http://localhost:5173"]
}

variable "callback_url" {
  description = "GCP Cloud Run internal callback URL invoked by the S3 thumbnailer Lambda."
  type        = string
  default     = ""
}

variable "webhook_secret" {
  description = "Shared HMAC-SHA256 secret between AWS Lambda and GCP Cloud Run."
  type        = string
  sensitive   = true
}

variable "lambda_package_path" {
  description = "Path to packaged thumbnailer Lambda ZIP archive."
  type        = string
  default     = "../../dist/lambdas/thumbnailer_lambda.zip"
}

variable "budget_limit_usd" {
  description = "Monthly AWS budget threshold in USD."
  type        = string
  default     = "5"
}

variable "budget_alert_email" {
  description = "Optional email for AWS Budget alerts."
  type        = string
  default     = ""
}
