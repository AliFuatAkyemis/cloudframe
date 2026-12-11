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
  description = "Google Cloud / Firebase Project ID."
  type        = string
}

variable "gcp_region" {
  description = "Default Google Cloud region."
  type        = string
  default     = "europe-west3"
}

variable "firestore_location" {
  description = "Firestore Native database location."
  type        = string
  default     = "eur3"
}
