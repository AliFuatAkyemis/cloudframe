output "media_bucket_name" {
  description = "Private AWS S3 bucket storing originals and thumbnails."
  value       = aws_s3_bucket.media.id
}

output "thumbnailer_lambda_name" {
  description = "Name of the S3 event-triggered Lambda function."
  value       = aws_lambda_function.thumbnailer.function_name
}

output "webhook_secret_arn" {
  description = "ARN of the AWS Secrets Manager webhook secret."
  value       = aws_secretsmanager_secret.webhook.arn
}

output "gcp_s3_signer_access_key_id" {
  description = "Scoped IAM access key ID stored inside GCP Secret Manager."
  value       = aws_iam_access_key.gcp_s3_signer.id
  sensitive   = true
}

output "gcp_s3_signer_secret_access_key" {
  description = "Scoped IAM secret access key stored inside GCP Secret Manager."
  value       = aws_iam_access_key.gcp_s3_signer.secret
  sensitive   = true
}
