output "api_base_url" {
  description = "Base HTTPS URL of the AWS API Gateway HTTP API."
  value       = aws_apigatewayv2_api.http_api.api_endpoint
}

output "media_bucket_name" {
  description = "Private AWS S3 bucket storing originals and thumbnails."
  value       = aws_s3_bucket.media.id
}

output "api_lambda_name" {
  description = "Name of the FastAPI API Lambda function."
  value       = aws_lambda_function.api.function_name
}

output "thumbnailer_lambda_name" {
  description = "Name of the S3 event-triggered Lambda function."
  value       = aws_lambda_function.thumbnailer.function_name
}

output "runtime_secret_arn" {
  description = "ARN of the AWS Secrets Manager runtime secret."
  value       = aws_secretsmanager_secret.runtime.arn
}
