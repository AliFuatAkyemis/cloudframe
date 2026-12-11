resource "google_firebase_project" "default" {
  provider = google-beta
  project  = var.gcp_project_id

  depends_on = [google_project_service.enabled]
}

resource "google_firebase_hosting_site" "frontend" {
  provider = google-beta
  project  = var.gcp_project_id
  site_id  = "${var.gcp_project_id}-gallery"

  depends_on = [google_firebase_project.default]
}
