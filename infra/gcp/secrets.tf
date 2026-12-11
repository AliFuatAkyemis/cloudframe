resource "google_secret_manager_secret" "runtime_config" {
  secret_id = "${var.project_name}-${var.environment}-runtime-secrets"

  replication {
    auto {}
  }

  depends_on = [google_project_service.enabled]
}

resource "google_secret_manager_secret_version" "runtime_config" {
  secret = google_secret_manager_secret.runtime_config.id
  secret_data = jsonencode({
    entra_tenant_id       = var.entra_tenant_id
    entra_client_id       = var.entra_client_id
    entra_api_audience    = var.entra_api_audience
    aws_access_key_id     = var.aws_access_key_id
    aws_secret_access_key = var.aws_secret_access_key
    webhook_secret        = var.webhook_secret
  })
}
