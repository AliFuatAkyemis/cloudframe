resource "google_artifact_registry_repository" "backend" {
  location      = var.gcp_region
  repository_id = "${var.project_name}-${var.environment}"
  description   = "Container images for CloudFrame FastAPI backend on Cloud Run"
  format        = "DOCKER"

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 3
    }
  }

  depends_on = [google_project_service.enabled]
}
