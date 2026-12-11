resource "aws_secretsmanager_secret" "runtime" {
  name                    = "${var.project_name}/${var.environment}/runtime-secrets"
  description             = "Entra ID auth config and GCP Firestore Service Account credentials for CloudFrame Lambdas"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "runtime" {
  secret_id = aws_secretsmanager_secret.runtime.id
  secret_string = jsonencode({
    entra_tenant_id          = var.entra_tenant_id
    entra_client_id          = var.entra_client_id
    entra_api_audience       = var.entra_api_audience
    gcp_project_id           = var.gcp_project_id
    gcp_service_account_json = base64decode(var.gcp_service_account_json_b64)
  })
}
