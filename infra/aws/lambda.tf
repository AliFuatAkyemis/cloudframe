resource "aws_lambda_function" "api" {
  function_name    = "${var.project_name}-${var.environment}-api"
  role             = aws_iam_role.api.arn
  handler          = "app.lambda_handler.handler"
  runtime          = "python3.12"
  filename         = var.api_package_path
  source_code_hash = filebase64sha256(var.api_package_path)
  timeout          = 15
  memory_size      = 256

  environment {
    variables = {
      CLOUDFRAME_MODE         = "cloud"
      CLOUDFRAME_AUTH_ENABLED = "true"
      AWS_S3_BUCKET           = aws_s3_bucket.media.id
      CLOUDFRAME_SECRET_ARN   = aws_secretsmanager_secret.runtime.arn
      GCP_PROJECT_ID          = var.gcp_project_id
      FIRESTORE_COLLECTION    = "photos"
      CLOUDFRAME_CORS_ORIGINS = join(",", var.cors_allowed_origins)
    }
  }

  depends_on = [aws_cloudwatch_log_group.api]
}

resource "aws_lambda_function" "thumbnailer" {
  function_name    = "${var.project_name}-${var.environment}-thumbnailer"
  role             = aws_iam_role.thumbnailer.arn
  handler          = "processor.handler.handler"
  runtime          = "python3.12"
  filename         = var.thumbnailer_package_path
  source_code_hash = filebase64sha256(var.thumbnailer_package_path)
  timeout          = 30
  memory_size      = 512

  environment {
    variables = {
      CLOUDFRAME_SECRET_ARN = aws_secretsmanager_secret.runtime.arn
      FIRESTORE_COLLECTION  = "photos"
    }
  }

  depends_on = [aws_cloudwatch_log_group.thumbnailer]
}
