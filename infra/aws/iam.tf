data "aws_iam_policy_document" "lambda_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_cloudwatch_log_group" "thumbnailer" {
  name              = "/aws/lambda/${var.project_name}-${var.environment}-thumbnailer"
  retention_in_days = 7
}

resource "aws_iam_role" "thumbnailer" {
  name               = "${var.project_name}-${var.environment}-thumbnailer-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json
}

data "aws_iam_policy_document" "thumbnailer_policy" {
  statement {
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.thumbnailer.arn}:*"]
  }

  statement {
    effect = "Allow"
    actions = [
      "s3:GetObject",
      "s3:DeleteObject",
    ]
    resources = ["${aws_s3_bucket.media.arn}/originals/*"]
  }

  statement {
    effect    = "Allow"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.media.arn}/thumbnails/*"]
  }

  statement {
    effect    = "Allow"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.webhook.arn]
  }
}

resource "aws_iam_role_policy" "thumbnailer" {
  name   = "${var.project_name}-${var.environment}-thumbnailer-policy"
  role   = aws_iam_role.thumbnailer.id
  policy = data.aws_iam_policy_document.thumbnailer_policy.json
}

# Scoped cross-cloud IAM identity used by GCP Cloud Run (stored inside GCP Secret Manager)
# solely to generate presigned S3 URLs and delete objects in this bucket.
resource "aws_iam_user" "gcp_s3_signer" {
  name = "${var.project_name}-${var.environment}-gcp-s3-signer"
}

data "aws_iam_policy_document" "gcp_s3_signer_policy" {
  statement {
    effect = "Allow"
    actions = [
      "s3:PutObject",
      "s3:GetObject",
      "s3:DeleteObject",
    ]
    resources = [
      "${aws_s3_bucket.media.arn}/originals/*",
      "${aws_s3_bucket.media.arn}/thumbnails/*",
    ]
  }
}

resource "aws_iam_user_policy" "gcp_s3_signer" {
  name   = "${var.project_name}-${var.environment}-gcp-s3-signer-policy"
  user   = aws_iam_user.gcp_s3_signer.name
  policy = data.aws_iam_policy_document.gcp_s3_signer_policy.json
}

resource "aws_iam_access_key" "gcp_s3_signer" {
  user = aws_iam_user.gcp_s3_signer.name
}
