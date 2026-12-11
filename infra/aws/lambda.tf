resource "aws_lambda_function" "thumbnailer" {
  function_name    = "${var.project_name}-${var.environment}-thumbnailer"
  role             = aws_iam_role.thumbnailer.arn
  handler          = "processor.handler.handler"
  runtime          = "python3.12"
  filename         = var.lambda_package_path
  source_code_hash = filebase64sha256(var.lambda_package_path)
  timeout          = 30
  memory_size      = 512

  environment {
    variables = {
      CLOUDFRAME_CALLBACK_URL       = var.callback_url
      CLOUDFRAME_WEBHOOK_SECRET_ARN = aws_secretsmanager_secret.webhook.arn
    }
  }

  depends_on = [aws_cloudwatch_log_group.thumbnailer]
}
