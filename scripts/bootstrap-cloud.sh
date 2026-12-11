#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
===============================================================================
CloudFrame Zero-Card Bootstrap Reference (AWS + Spark GCP/Firebase + Entra ID)
===============================================================================
Repo: AliFuatAkyemis/cloudframe

1. AWS CloudShell (Terraform S3 remote state + GitHub OIDC IAM role + $5 Budget)
-------------------------------------------------------------------------------
AWS_REGION="eu-central-1"
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text --no-cli-pager)
AWS_STATE_BUCKET="cloudframe-tfstate-${AWS_ACCOUNT_ID}"
GITHUB_REPO="AliFuatAkyemis/cloudframe"

aws s3api create-bucket \
  --bucket "$AWS_STATE_BUCKET" \
  --region "$AWS_REGION" \
  --create-bucket-configuration LocationConstraint="$AWS_REGION" \
  --no-cli-pager

aws s3api put-bucket-versioning \
  --bucket "$AWS_STATE_BUCKET" \
  --versioning-configuration Status=Enabled \
  --no-cli-pager

aws s3api put-public-access-block \
  --bucket "$AWS_STATE_BUCKET" \
  --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true \
  --no-cli-pager

# Create GitHub OIDC role scoped strictly to AliFuatAkyemis/cloudframe

2. Google Cloud Shell (Zero Credit Card — Workload Identity Federation OIDC)
-------------------------------------------------------------------------------
GCP_PROJECT_ID="your-firebase-project-id"
gcloud config set project "$GCP_PROJECT_ID"
GITHUB_REPO="AliFuatAkyemis/cloudframe"

gcloud services enable iam.googleapis.com iamcredentials.googleapis.com \
  cloudresourcemanager.googleapis.com sts.googleapis.com

gcloud iam service-accounts create cloudframe-github-deploy \
  --display-name="CloudFrame GitHub Actions Deployer"

DEPLOY_SA="cloudframe-github-deploy@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
for ROLE in roles/datastore.owner roles/firebase.admin roles/firebasehosting.admin roles/serviceusage.serviceUsageAdmin roles/iam.serviceAccountAdmin roles/iam.serviceAccountKeyAdmin roles/resourcemanager.projectIamAdmin; do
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
