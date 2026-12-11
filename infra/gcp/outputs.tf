output "firebase_site_id" {
  description = "Firebase Hosting site ID."
  value       = google_firebase_hosting_site.frontend.site_id
}

output "firebase_hosting_url" {
  description = "Public HTTPS URL of Firebase Hosting frontend."
  value       = google_firebase_hosting_site.frontend.default_url
}

output "firestore_sa_email" {
  description = "Service account email used by AWS Lambdas to access Firestore."
  value       = google_service_account.aws_firestore.email
}

output "firestore_sa_key_b64" {
  description = "Base64-encoded Service Account JSON stored in AWS Secrets Manager."
  value       = google_service_account_key.aws_firestore.private_key
  sensitive   = true
}
