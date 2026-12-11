variable "project_name" {
  description = "Base resource name prefix."
  type        = string
  default     = "cloudframe"
}

variable "environment" {
  description = "Deployment environment label."
  type        = string
  default     = "prod"
}

variable "gcp_project_id" {
  description = "Google Cloud Project ID."
  type        = string
}

variable "gcp_region" {
  description = "Google Cloud region for Cloud Run, Artifact Registry, and Firestore."
  type        = string
  default     = "europe-west3"
}

variable "firestore_location" {
  description = "Firestore Native database location."
  type        = string
  default     = "eur3"
}

variable "container_image" {
  description = "Artifact Registry container image URI for Cloud Run API."
  type        = string
}

variable "cors_allowed_origins" {
  description = "Allowed frontend origins for Cloud Run CORS."
  type        = list(string)
  default     = ["http://localhost:5173"]
}

variable "aws_region" {
  description = "AWS region hosting the S3 media bucket."
  type        = string
  default     = "eu-central-1"
}

variable "aws_s3_bucket" {
  description = "Private AWS S3 media bucket name."
  type        = string
}

variable "entra_tenant_id" {
  description = "Microsoft Entra ID tenant ID."
  type        = string
  sensitive   = true
}

variable "entra_client_id" {
  description = "Microsoft Entra ID SPA client ID."
  type        = string
  sensitive   = true
}

variable "entra_api_audience" {
  description = "Optional custom Entra API audience."
  type        = string
  default     = ""
  sensitive   = true
}

variable "aws_access_key_id" {
  description = "Scoped AWS IAM access key ID for S3 presigning (stored in GCP Secret Manager)."
  type        = string
  sensitive   = true
}

variable "aws_secret_access_key" {
  description = "Scoped AWS IAM secret key for S3 presigning (stored in GCP Secret Manager)."
  type        = string
  sensitive   = true
}

variable "webhook_secret" {
  description = "Shared HMAC-SHA256 secret for AWS Lambda -> GCP Cloud Run callback verification."
  type        = string
  sensitive   = true
}

variable "enable_budget_alert" {
  description = "Set true with billing_account_id to provision a $5 GCP billing budget."
  type        = bool
  default     = false
}

variable "billing_account_id" {
  description = "Optional GCP Billing Account ID for budget alerts."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Monthly GCP budget limit in USD."
  type        = string
  default     = "5"
}
