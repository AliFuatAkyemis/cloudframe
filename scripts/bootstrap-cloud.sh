#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
===============================================================================
CloudFrame One-Time Bootstrap Reference (AWS + Google Cloud + Entra ID)
===============================================================================
Run AWS commands in AWS CloudShell and GCP commands in Google Cloud Shell.

Repo: AliFuatAkyemis/cloudframe

1. AWS (Terraform S3 remote state + GitHub OIDC IAM role + $5 Budget)
-------------------------------------------------------------------------------
AWS_REGION="eu-central-1"
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
AWS_STATE_BUCKET="cloudframe-tfstate-${AWS_ACCOUNT_ID}"

aws s3api create-bucket \
  --bucket "$AWS_STATE_BUCKET" \
  --region "$AWS_REGION" \
  --create-bucket-configuration LocationConstraint="$AWS_REGION"

aws s3api put-bucket-versioning \
  --bucket "$AWS_STATE_BUCKET" \
  --versioning-configuration Status=Enabled

aws s3api put-public-access-block \
  --bucket "$AWS_STATE_BUCKET" \
  --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# (Create OIDC provider if not already present in account, then create IAM role
#  scoped to repo:AliFuatAkyemis/cloudframe:*)

2. Google Cloud (GCS remote state + Workload Identity Federation OIDC + Deploy SA)
-------------------------------------------------------------------------------
GCP_PROJECT_ID="$(gcloud config get-value project)"
GCP_REGION="europe-west3"
GCP_STATE_BUCKET="cloudframe-tfstate-${GCP_PROJECT_ID}"
GITHUB_REPO="AliFuatAkyemis/cloudframe"

gcloud storage buckets create "gs://${GCP_STATE_BUCKET}" \
  --location="$GCP_REGION" \
  --uniform-bucket-level-access

gcloud iam service-accounts create cloudframe-github-deploy \
  --display-name="CloudFrame GitHub Actions Deployer"

DEPLOY_SA="cloudframe-github-deploy@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
for ROLE in roles/editor roles/resourcemanager.projectIamAdmin roles/secretmanager.admin roles/run.admin roles/firebase.admin roles/firebasehosting.admin roles/serviceusage.serviceUsageAdmin roles/iam.serviceAccountAdmin roles/artifactregistry.admin; do
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${DEPLOY_SA}" \
    --role="$ROLE"
done

gcloud iam workload-identity-pools create github-pool \
  --location="global" \
  --display-name="GitHub Actions Pool"

gcloud iam workload-identity-pools providers create-oidc github-provider \
  --location="global" \
  --workload-identity-pool="github-pool" \
  --display-name="GitHub OIDC" \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository=='${GITHUB_REPO}'"

PROJECT_NUMBER=$(gcloud projects describe "$GCP_PROJECT_ID" --format="value(projectNumber)")
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github-pool/attribute.repository/${GITHUB_REPO}"
EOF
