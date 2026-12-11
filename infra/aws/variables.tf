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
  description = "AWS region for API Gateway, Lambdas, S3, and Secrets Manager."
  type        = string
  default     = "eu-central-1"
}

variable "cors_allowed_origins" {
  description = "Browser origins allowed to call API Gateway and presigned S3 URLs."
  type        = list(string)
  default     = ["http://localhost:5173"]
}

variable "entra_tenant_id" {
  description = "Microsoft Entra ID tenant ID (or 'consumers' / 'common' for personal accounts)."
  type        = string
  sensitive   = true
}

variable "entra_client_id" {
  description = "Microsoft Entra ID SPA application (client) ID."
  type        = string
  sensitive   = true
}

variable "entra_api_audience" {
  description = "Optional custom Entra API audience."
  type        = string
  default     = ""
  sensitive   = true
}

variable "gcp_project_id" {
  description = "Google Cloud / Firebase Project ID hosting Firestore."
  type        = string
}

variable "gcp_service_account_json_b64" {
  description = "Base64-encoded GCP Service Account JSON key for Firestore REST access."
  type        = string
  sensitive   = true
}

variable "api_package_path" {
  description = "Path to packaged FastAPI API Lambda ZIP archive."
  type        = string
  default     = "../../dist/lambdas/api_lambda.zip"
}

variable "thumbnailer_package_path" {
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
