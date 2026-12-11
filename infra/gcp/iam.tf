# Least-privilege GCP Service Account for AWS Lambdas to read/write Cloud Firestore.
# Its JSON key is exported as a sensitive output and stored in AWS Secrets Manager.
resource "google_service_account" "aws_firestore" {
  account_id   = "${var.project_name}-aws-firestore"
  display_name = "CloudFrame AWS Lambda Firestore Client"

  depends_on = [google_project_service.enabled]
}

resource "google_project_iam_member" "aws_firestore_user" {
  project = var.gcp_project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.aws_firestore.email}"
}

resource "google_service_account_key" "aws_firestore" {
  service_account_id = google_service_account.aws_firestore.name
}
