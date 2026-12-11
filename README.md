# CloudFrame — Multi-Cloud Photo Gallery (AWS + Google Cloud + Entra ID)

CloudFrame is a serverless multi-cloud photo gallery built across **Google Cloud Platform (GCP)** and **Amazon Web Services (AWS)**, with **Microsoft Entra ID** authentication and **Google Analytics 4** event tracking.

Users sign in with Microsoft Entra ID, upload JPG/PNG/WEBP photos with title and album tags directly to a private **Amazon S3** bucket via short-lived presigned URLs, trigger an event-driven **AWS Lambda** thumbnail generator (Pillow), receive signed cross-cloud callbacks into **GCP Cloud Run** to update **Cloud Firestore**, and view/download photos via presigned URLs.

---

## Demo Video

- **Demo Video (≤ 10 minutes):** `[Add YouTube Unlisted / OneDrive / Google Drive Link Here]`

<details>
<summary>10-Minute Demo Script Checklist</summary>

1. **0:00 – 1:00 — Idea & Architecture Diagram:** Explain the CloudFrame photo gallery and cross-cloud AWS + GCP + Entra ID flow.
2. **1:00 – 5:00 — Live Running App:**
   - Sign in with **Microsoft Entra ID** on the Firebase Hosting URL.
   - Upload a photo -> show `PROCESSING` in Firestore -> S3 `ObjectCreated:*` triggers AWS Lambda thumbnailer -> card updates to `READY` with thumbnail, dimensions, and SHA-256.
   - Filter by album, open Lightbox, download original, delete photo.
   - Show custom events (`sign_in_microsoft`, `upload_photo`, `view_photo`, `download_photo`) in **GA4 Real-time**.
3. **5:00 – 9:00 — Terraform, CI/CD & Secrets:**
   - Walk through `infra/aws/` and `infra/gcp/` + remote state backends.
   - Show a Pull Request `terraform plan` run and a `main` merge `deploy` run using OIDC.
   - Show secrets stored in **GCP Secret Manager** and **AWS Secrets Manager** (never in code/git or plain app settings).
4. **9:00 – 10:00 — Costs & Future Improvements:** Show AWS/GCP billing screens (< $0.50) and improvements (EXIF camera tags, CloudFront/CDN caching, multi-user shared albums).

</details>

---

## Multi-Cloud Architecture

```mermaid
flowchart LR
    User["Browser (React + MSAL + GA4)"] -->|"HTTPS SPA"| FB["GCP Firebase Hosting"]
    User -->|"OIDC Sign-In"| Entra["Microsoft Entra ID"]
    User -->|"gtag custom events"| GA4["Google Analytics 4"]

    User -->|"REST + Entra Bearer JWT"| Run["GCP Cloud Run (FastAPI)"]
    Run -->|"AccessSecretVersion"| GCPSecrets["GCP Secret Manager"]
    Run -->|"Verify RS256 JWKS"| Entra
    Run -->|"Read / Write Metadata"| FS["GCP Cloud Firestore (Native)"]
    Run -->|"Generate Presigned PUT / GET"| S3["AWS S3 (Private Bucket)"]

    User -->|"Direct Presigned PUT / GET"| S3
    S3 -->|"s3:ObjectCreated:* (originals/)"| Lambda["AWS Lambda (Pillow Thumbnailer)"]
    Lambda -->|"Write thumbnails/*.jpg"| S3
    Lambda -->|"GetSecretValue (HMAC Key)"| AWSSecrets["AWS Secrets Manager"]
    Lambda -->|"POST /api/internal/photo-processed (HMAC Signed)"| Run
```

### Component Placement (Which Cloud & Why)

| Component | Provider / Service | Justification |
| --- | --- | --- |
| **Web Frontend** | **GCP Firebase Hosting** | Free global HTTPS CDN hosting for the React + Vite SPA (`10 GB` storage / `360 MB/day` free). |
| **Backend API** | **GCP Cloud Run (`min_instance_count = 0`)** | Serverless container running FastAPI; scales to zero with generous Always Free quota (`2M` reqs/mo). |
| **Database** | **GCP Cloud Firestore (Native)** | Serverless document database storing photo metadata, albums, dimensions, and status (`1 GB`, `50k` reads/day free). |
| **Object Storage** | **AWS S3 (Private Bucket)** | Private bucket (`block_public_acls = true`) storing `originals/` and `thumbnails/`; browser uploads/downloads directly via presigned URLs. |
| **Event-Driven Function** | **AWS Lambda (`cloudframe-prod-thumbnailer`)** | Triggered asynchronously by `s3:ObjectCreated:*` on `originals/`; validates image with Pillow, generates 480px JPEG thumbnail in `thumbnails/`, and sends an HMAC-SHA256 signed webhook back to Cloud Run. |
| **Secrets** | **GCP Secret Manager + AWS Secrets Manager** | GCP Secret Manager holds Entra config, AWS S3 signer keys, and webhook HMAC secret; AWS Secrets Manager holds the webhook HMAC secret for Lambda. Zero secrets in git or plain env vars. |
| **Authentication** | **Microsoft Entra ID** | Free Entra ID App Registration (no Azure subscription required); browser authenticates via `@azure/msal-react`, Cloud Run verifies RS256 JWTs against Entra JWKS. |
| **Analytics** | **Google Analytics 4 (`gtag.js`)** | Tracks page views and custom events (`sign_in_microsoft`, `upload_photo`, `view_photo`, `download_photo`, `delete_photo`). |
| **IaC & Remote State** | **Terraform (`infra/aws`, `infra/gcp`)** | Separate state stacks using AWS S3 (`use_lockfile = true`) and Google Cloud Storage remote backends. |
| **CI/CD** | **GitHub Actions + OIDC** | Passwordless `id-token: write` to AWS IAM OIDC and GCP Workload Identity Federation; PRs run tests + `terraform plan`, merges to `main` deploy end-to-end. |

---

## Project Structure

```text
cloudframe/
├── .github/workflows/
│   ├── pr-checks.yml            # PR: pytest, Vite build, OIDC terraform plan (AWS + GCP)
│   ├── deploy.yml               # main: checks -> AWS IaC -> GCP Docker/IaC -> callback sync -> Firebase deploy
│   └── destroy.yml              # manual workflow_dispatch: terraform destroy both clouds
├── backend/
│   ├── Dockerfile               # Cloud Run container image
│   ├── app/
│   │   ├── auth.py              # Microsoft Entra RS256 JWKS verifier + HMAC webhook verification
│   │   ├── config.py            # Local vs cloud settings
│   │   ├── imaging.py           # Pillow validation, EXIF normalization, SHA-256, JPEG thumbnailer
│   │   ├── main.py              # FastAPI app factory & CORS
│   │   ├── repository.py        # SQLitePhotoRepository (local) + FirestorePhotoRepository (GCP)
│   │   ├── routes.py            # /api/health, /api/photos, /api/photos/presign, /api/internal/photo-processed
│   │   ├── schemas.py           # Pydantic v2 models
│   │   ├── secrets.py           # GCP Secret Manager loader with TTL cache
│   │   ├── service.py           # Shared PhotoService business logic
│   │   └── storage.py           # LocalPhotoStorage + S3PhotoStorage (presigned URLs)
│   ├── processor/
│   │   └── handler.py           # S3-triggered AWS Lambda handler
│   └── tests/
│       └── test_cloudframe.py   # Local, RS256 Entra JWT, Secret Manager, S3 Lambda + HMAC callback tests
├── frontend/
│   ├── firebase.json            # Firebase Hosting SPA rewrites & security headers
│   ├── src/
│   │   ├── auth/msalConfig.ts   # MSAL configuration & token acquisition
│   │   ├── components/          # Header, SignInView, UploadModal, PhotoGrid, LightboxModal
│   │   ├── services/photoService.ts
│   │   ├── types/photo.ts
│   │   └── utils/               # format.ts + analytics.ts (GA4)
│   └── .env.example
├── infra/
│   ├── aws/                     # S3, Secrets Manager, IAM, Thumbnailer Lambda, $5 Budget
│   └── gcp/                     # APIs, Artifact Registry, Firestore, Secret Manager, Cloud Run, Firebase Hosting
├── scripts/
│   ├── bootstrap-cloud.sh       # One-time AWS & GCP bootstrap CLI reference
│   └── package_lambda.sh        # Packages Pillow + processor Lambda ZIP
├── dev.sh                       # Single-command local dev runner
└── README.md
```

---

## Local Development (`./dev.sh`)

```bash
# Backend deps (optional if fastapi, uvicorn, python-multipart, PyJWT, Pillow are already installed)
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

# Frontend deps
cd frontend && npm install && cd ..

# Start local FastAPI (:8000) + Vite (:5173)
./dev.sh
```

Local mode stores originals/thumbnails under `backend/storage/` and metadata in `backend/data/cloudframe.db`.

---

## Cloud Deployment & Manual Bootstrap

### Resources Created Once by Hand (and Justification)

1. **Terraform Remote State Buckets** (`AWS S3` bucket + `GCP GCS` bucket): Cannot be created inside the same Terraform root modules that store state in them.
2. **OIDC Trust Identities** (`AWS IAM OIDC Provider + Role` and `GCP Workload Identity Pool/Provider + Deploy Service Account`): Needed before GitHub Actions can authenticate without static keys to run Terraform.
3. **Microsoft Entra ID SPA App Registration** (`CloudFrame Web`): Free app registration (no Azure subscription required) providing OAuth/OIDC client ID and tenant ID with SPA redirect URIs.
4. **Google Analytics 4 Property**: Web data stream created in GA4 UI to obtain `G-XXXXXXXXXX`.
5. **Initial $5 Billing Budget Alerts**: Configured in AWS Budgets and GCP Billing before provisioning resources.

Reference CLI commands are in [`scripts/bootstrap-cloud.sh`](scripts/bootstrap-cloud.sh).

### GitHub Repository Secrets & Variables

#### Repository Secrets (`Settings -> Secrets and variables -> Actions -> Secrets`)

| Secret | Value |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | AWS IAM Role ARN (`arn:aws:iam::<acct>:role/cloudframe-github-deploy`) |
| `AWS_TFSTATE_BUCKET` | AWS S3 bucket for Terraform state |
| `GCP_PROJECT_ID` | Google Cloud Project ID |
| `GCP_TFSTATE_BUCKET` | GCS bucket for Terraform state |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Full resource path `projects/<num>/locations/global/workloadIdentityPools/github-pool/providers/github-provider` |
| `GCP_SERVICE_ACCOUNT` | `cloudframe-github-deploy@<project-id>.iam.gserviceaccount.com` |
| `ENTRA_TENANT_ID` | Microsoft Entra ID Tenant ID |
| `ENTRA_CLIENT_ID` | Microsoft Entra ID SPA Application (Client) ID |
| `CLOUDFRAME_WEBHOOK_SECRET` | Random 32+ char hex secret (shared via AWS & GCP Secrets Managers) |
| `BUDGET_ALERT_EMAIL` | Email for AWS $5 budget alerts |
| `ENTRA_API_AUDIENCE` | *(Optional)* leave empty when using ID tokens |
| `ENTRA_API_SCOPE` | *(Optional)* leave empty when using ID tokens |

#### Repository Variables (`Settings -> Secrets and variables -> Actions -> Variables`)

| Variable | Default / Example |
| --- | --- |
| `AWS_REGION` | `eu-central-1` |
| `GCP_REGION` | `europe-west3` |
| `FIRESTORE_LOCATION` | `eur3` |
| `GA4_MEASUREMENT_ID` | `G-XXXXXXXXXX` |
| `GCP_ENABLE_BUDGET_ALERT` | `false` *(or `true` with `GCP_BILLING_ACCOUNT_ID`)* |
| `GCP_BILLING_ACCOUNT_ID` | *(Optional)* `XXXXXX-XXXXXX-XXXXXX` |

### Deploy & Teardown

1. **PR Check:** Open a PR against `main` -> [`.github/workflows/pr-checks.yml`](.github/workflows/pr-checks.yml) runs `pytest`, `npm run build`, and `terraform plan` on both AWS and GCP.
2. **Deploy:** Merge into `main` -> [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) deploys AWS, builds & pushes the Cloud Run container, applies GCP Terraform, syncs the Cloud Run callback URL to AWS Lambda, deploys the SPA to Firebase Hosting, and runs smoke tests.
3. **Teardown:** After demo recording, run **Actions -> Destroy Multi-Cloud Infrastructure** ([`.github/workflows/destroy.yml`](.github/workflows/destroy.yml)) with `DESTROY`.

---

## Cost Estimate & Actual Cost

| Service | Tier | Estimated Cost (Term Project) |
| --- | --- | --- |
| **GCP Firebase Hosting** | Spark / Free Tier (`10 GB`, `360 MB/day`) | **$0.00** |
| **GCP Cloud Run** | Always Free (`2M` reqs, `360k` vCPU-s, `min=0`) | **$0.00** |
| **GCP Cloud Firestore** | Always Free (`1 GB`, `50k` reads/day, `20k` writes/day) | **$0.00** |
| **GCP Artifact Registry** | First `0.5 GB` free (cleanup keeps last 3 images) | **$0.00 – $0.05** |
| **GCP Secret Manager** | Always Free (`6` active secret versions, `10k` accesses/mo) | **$0.00** |
| **AWS S3 + Lambda** | Free Tier (`5 GB` S3, `1M` Lambda reqs) | **$0.00 – $0.05** |
| **AWS Secrets Manager** | 1 secret (`$0.40/mo` prorated by hours active) | **$0.01 – $0.40** |
| **Microsoft Entra ID + GA4** | Free | **$0.00** |
| **Estimated Total** | | **< $0.50 / month** |

### Actual Cost Screenshot

> `[Add screenshot of AWS Cost Explorer / Budgets and Google Cloud Billing showing actual spend before teardown]`

---

## Author & Contribution

- **Solo Project — Ali Fuat Akyemiş:** Implemented the CloudFrame React/MSAL/GA4 frontend, FastAPI Cloud Run backend, Pillow S3-event Lambda thumbnailer, AWS & GCP Terraform stacks, GitHub Actions OIDC CI/CD workflows, and automated test suite.
