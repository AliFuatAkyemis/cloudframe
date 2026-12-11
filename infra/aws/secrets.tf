resource "aws_secretsmanager_secret" "webhook" {
  name                    = "${var.project_name}/${var.environment}/webhook-hmac"
  description             = "HMAC-SHA256 secret used by AWS S3 thumbnailer Lambda to sign callbacks to GCP Cloud Run"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "webhook" {
  secret_id = aws_secretsmanager_secret.webhook.id
  secret_string = jsonencode({
    webhook_secret = var.webhook_secret
  })
}
