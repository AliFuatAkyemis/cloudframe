resource "google_service_account" "cloud_run_api" {
  account_id   = "${var.project_name}-api-sa"
  display_name = "CloudFrame Cloud Run API Runtime"
}

resource "google_secret_manager_secret_iam_member" "api_secret_access" {
  secret_id = google_secret_manager_secret.runtime_config.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.cloud_run_api.email}"
}

resource "google_project_iam_member" "api_firestore_user" {
  project = var.gcp_project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.cloud_run_api.email}"
}

locals {
  hosting_origins = [
    "https://${var.gcp_project_id}.web.app",
    "https://${var.gcp_project_id}.firebaseapp.com",
  ]
  effective_cors_origins = distinct(concat(var.cors_allowed_origins, local.hosting_origins))
}

resource "google_cloud_run_v2_service" "api" {
  name                = "${var.project_name}-${var.environment}-api"
  location            = var.gcp_region
  deletion_protection = false

  template {
    service_account = google_service_account.cloud_run_api.email

    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }

    containers {
      image = var.container_image

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }

      env {
        name  = "CLOUDFRAME_MODE"
        value = "cloud"
      }
      env {
        name  = "CLOUDFRAME_AUTH_ENABLED"
        value = "true"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.gcp_project_id
      }
      env {
        name  = "GCP_SECRET_NAME"
        value = "${google_secret_manager_secret.runtime_config.name}/versions/latest"
      }
      env {
        name  = "FIRESTORE_COLLECTION"
        value = "photos"
      }
      env {
        name  = "AWS_REGION"
        value = var.aws_region
      }
      env {
        name  = "AWS_S3_BUCKET"
        value = var.aws_s3_bucket
      }
      env {
        name  = "CLOUDFRAME_CORS_ORIGINS"
        value = join(",", local.effective_cors_origins)
      }
    }
  }

  depends_on = [
    google_project_service.enabled,
    google_secret_manager_secret_version.runtime_config,
    google_secret_manager_secret_iam_member.api_secret_access,
    google_project_iam_member.api_firestore_user,
    google_firestore_database.default,
  ]
}

resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  project  = var.gcp_project_id
  location = google_cloud_run_v2_service.api.location
  name     = google_cloud_run_v2_service.api.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
