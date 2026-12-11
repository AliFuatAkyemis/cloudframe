output "api_base_url" {
  description = "HTTPS URL of the CloudFrame Cloud Run API."
  value       = google_cloud_run_v2_service.api.uri
}

output "callback_url" {
  description = "Internal callback URL invoked by AWS S3 thumbnailer Lambda."
  value       = "${google_cloud_run_v2_service.api.uri}/api/internal/photo-processed"
}

output "artifact_registry_repo_url" {
  description = "Docker repository URL in Google Artifact Registry."
  value       = "${var.gcp_region}-docker.pkg.dev/${var.gcp_project_id}/${google_artifact_registry_repository.backend.repository_id}"
}

output "firebase_hosting_url" {
  description = "Public HTTPS URL of Firebase Hosting frontend."
  value       = google_firebase_hosting_site.frontend.default_url
}

output "firebase_site_id" {
  description = "Firebase Hosting site ID."
  value       = google_firebase_hosting_site.frontend.site_id
}

output "secret_name" {
  description = "GCP Secret Manager resource name."
  value       = google_secret_manager_secret.runtime_config.name
}
