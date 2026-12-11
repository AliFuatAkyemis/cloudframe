# CloudFrame — Multi-Cloud Photo Gallery (AWS + Google Cloud + Entra ID)

CloudFrame is a serverless multi-cloud photo gallery built across **Amazon Web Services (AWS)** and **Google Cloud Platform / Firebase (Spark Free Plan)**, with **Microsoft Entra ID** authentication and **Google Analytics 4** event tracking.

Users sign in with Microsoft Entra ID, request a short-lived **AWS S3** presigned upload URL from **AWS API Gateway + FastAPI Lambda**, upload JPG/PNG/WEBP photos directly to private S3, trigger an event-driven **AWS Lambda** thumbnail generator (Pillow), which writes 480px JPEG thumbnails back to S3 and updates metadata directly in **Google Cloud Firestore**. The React SPA is hosted on **Firebase Hosting**.

---

## Demo Video

- **Demo Video (≤ 10 minutes):** `[Add YouTube Unlisted / OneDrive / Google Drive Link Here]`

<details>
<summary>10-Minute Demo Script Checklist</summary>

1. **0:00 – 1:00 — Idea & Architecture Diagram:** Explain the CloudFrame photo gallery and AWS + GCP + Entra ID cross-cloud flow.
2. **1:00 – 5:00 — Live Running App:**
   - Sign in with **Microsoft Entra ID** on the Firebase Hosting URL.
   - Upload a photo -> show `PROCESSING` in Firestore -> S3 `ObjectCreated:*` triggers AWS Lambda thumbnailer -> card updates to `READY` with thumbnail, dimensions, and SHA-256.
   - Filter by album, open Lightbox, download original, delete photo.
   - Show custom events (`sign_in_microsoft`, `upload_photo`, `view_photo`, `download_photo`) in **GA4 Real-time**.
3. **5:00 – 9:00 — Terraform, CI/CD & Secrets:**
   - Walk through `infra/aws/` and `infra/gcp/` + remote state in AWS S3.
   - Show a Pull Request `terraform plan` run and a `main` merge `deploy` run using OIDC.
   - Show secrets stored in **AWS Secrets Manager** (`cloudframe/prod/runtime-secrets`), never in git or plain app settings.
4. **9:00 – 10:00 — Costs & Future Improvements:** Show AWS Budgets / Cost Explorer ($0–$0.50) and Firebase Spark usage ($0), and improvements (EXIF camera tags, CloudFront caching, shared albums).

</details>

---

## Multi-Cloud Architecture

```mermaid
flowchart LR
    User["Browser (React + MSAL + GA4)"] -->|"HTTPS SPA"| FB["GCP Firebase Hosting (Spark Free)"]
    User -->|"OIDC Sign-In"| Entra["Microsoft Entra ID"]
    User -->|"gtag custom events"| GA4["Google Analytics 4"]

    User -->|"REST + Entra Bearer JWT"| APIGW["AWS API Gateway (HTTP API v2)"]
    APIGW -->|"Invoke"| APILambda["AWS Lambda: cloudframe-prod-api (FastAPI + Mangum)"]

    APILambda -->|"GetSecretValue (Entra + GCP SA Key)"| Secrets["AWS Secrets Manager"]
    APILambda -->|"Verify RS256 JWKS"| Entra
    APILambda -->|"Presigned PUT / GET URLs"| S3["AWS S3 (Private Bucket)"]
    APILambda -->|"REST v1 CRUD / Query"| FS["Google Cloud Firestore (Native)"]

    User -->|"Direct Presigned PUT / GET"| S3
    S3 -->|"s3:ObjectCreated:* (originals/)"| ThumbLambda["AWS Lambda: cloudframe-prod-thumbnailer (Pillow)"]
    ThumbLambda -->|"Write thumbnails/*.jpg"| S3
    ThumbLambda -->|"GetSecretValue (GCP SA Key)"| Secrets
    ThumbLambda -->|"REST v1 PATCH (READY / REJECTED)"| FS
```

### Component Placement (Which Cloud & Why)

| Component | Provider / Service | Justification |
| --- | --- | --- |
| **Web Frontend** | **Google Cloud / Firebase Hosting** | Free global HTTPS CDN hosting for the React + Vite SPA (`10 GB` storage / `360 MB/day` free on Spark plan). |
| **Database** | **Google Cloud Firestore (Native)** | Serverless NoSQL document DB (`1 GB`, `50k` reads/day, `20k` writes/day free on Spark plan); queried/updated cross-cloud from AWS Lambdas via Firestore REST v1. |
| **Backend API** | **AWS API Gateway HTTP API + Lambda (`cloudframe-prod-api`)** | Scales to zero, HTTP API v2 + FastAPI/Mangum avoids container registry billing while staying inside AWS Always Free (`1M` reqs/mo). |
| **Object Storage** | **AWS S3 (Private Bucket)** | Private bucket (`block_public_acls = true`) storing `originals/` and `thumbnails/`; browser uploads/downloads directly via presigned URLs. |
| **Event-Driven Function** | **AWS Lambda (`cloudframe-prod-thumbnailer`)** | Triggered asynchronously by `s3:ObjectCreated:*` on `originals/`; validates image with Pillow, writes 480px JPEG thumbnail to `thumbnails/`, and updates Firestore directly. |
| **Secrets** | **AWS Secrets Manager** | Stores Entra ID config and the GCP Firestore Service Account JSON (`cloudframe/prod/runtime-secrets`); Lambdas only receive `CLOUDFRAME_SECRET_ARN`. |
| **Authentication** | **Microsoft Entra ID** | Free App Registration (no Azure subscription required); browser signs in with `@azure/msal-react`, API Lambda verifies RS256 JWTs against Entra JWKS. |
| **Analytics** | **Google Analytics 4 (`gtag.js`)** | Tracks page views and custom events (`sign_in_microsoft`, `upload_photo`, `view_photo`, `download_photo`, `delete_photo`). |
| **IaC & Remote State** | **Terraform (`infra/aws`, `infra/gcp`)** | Separate Terraform stacks for AWS and GCP; both use encrypted AWS S3 remote state (`use_lockfile = true`). |
| **CI/CD** | **GitHub Actions + OIDC** | Passwordless `id-token: write` to AWS IAM OIDC and GCP Workload Identity Federation; PRs run tests + `terraform plan`, merges to `main` deploy end-to-end. |

---

## Project Structure

```text
cloudframe/
├── .github/workflows/
│   ├── pr-checks.yml            # PR: pytest, Vite build, OIDC terraform plan (GCP + AWS)
│   ├── deploy.yml               # main: checks -> GCP IaC -> AWS IaC -> Firebase Hosting deploy -> smoke test
│   └── destroy.yml              # manual workflow_dispatch: terraform destroy both clouds
├── backend/
│   ├── app/
│   │   ├── auth.py              # Microsoft Entra RS256 JWKS verifier (org + personal MSA)
│   │   ├── config.py            # Local vs cloud settings
│   │   ├── firestore_rest.py    # Lightweight GCP Firestore v1 REST client (PyJWT + cryptography)
│   │   ├── imaging.py           # Pillow validation, EXIF normalization, SHA-256, JPEG thumbnailer
│   │   ├── lambda_handler.py    # Mangum ASGI adapter for AWS Lambda
│   │   ├── main.py              # FastAPI app factory & CORS
│   │   ├── repository.py        # SQLitePhotoRepository (local) + FirestorePhotoRepository (cloud)
│   │   ├── routes.py            # /api/health, /api/photos, /api/photos/presign, /api/photos/{id}
│   │   ├── schemas.py           # Pydantic v2 models
│   │   ├── secrets.py           # AWS Secrets Manager loader with TTL cache
│   │   ├── service.py           # Shared PhotoService business logic
│   │   └── storage.py           # LocalPhotoStorage + S3PhotoStorage (presigned URLs)
│   ├── processor/
│   │   └── handler.py           # S3-triggered AWS Lambda handler (thumbnail + Firestore PATCH)
│   └── tests/
│       └── test_cloudframe.py   # Local, RS256 Entra JWT, Secrets Manager, Firestore REST & S3 Lambda tests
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
│   ├── aws/                     # API Gateway, API Lambda, Thumbnailer Lambda, S3, Secrets Manager, $5 Budget
│   └── gcp/                     # Firestore Native, Firebase Hosting Site, Cross-cloud Service Account
├── scripts/
│   ├── bootstrap-cloud.sh       # One-time AWS & GCP bootstrap CLI reference
│   └── package_lambda.sh        # Packages api_lambda.zip & thumbnailer_lambda.zip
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

1. **Terraform Remote State S3 Bucket** (`cloudframe-tfstate-<account-id>`): Cannot be created inside the same Terraform root modules that store their state in it.
2. **OIDC Trust Identities** (`AWS IAM OIDC Provider + Role` and `GCP Workload Identity Pool/Provider + Deploy Service Account`): Needed before GitHub Actions can authenticate passwordlessly via OIDC to run Terraform.
3. **Firebase Project** (`Spark Free Plan`): Created once in Firebase Console so Terraform can enable APIs, provision Firestore, and attach Firebase Hosting without a GCP billing card.
4. **Microsoft Entra ID SPA App Registration** (`CloudFrame Web`): Free app registration (no Azure subscription required) providing OAuth/OIDC client ID and redirect URIs.
5. **Google Analytics 4 Property**: Web data stream created in GA4 UI to obtain `G-XXXXXXXXXX`.
6. **AWS $5 Monthly Budget Alert**: Created in AWS Budgets before provisioning resources.

Reference CLI commands are in [`scripts/bootstrap-cloud.sh`](scripts/bootstrap-cloud.sh).

### GitHub Repository Secrets & Variables

#### Repository Secrets (`Settings -> Secrets and variables -> Actions -> Secrets`)

| Secret | Value |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | AWS IAM Role ARN (`arn:aws:iam::<acct>:role/cloudframe-github-deploy`) |
| `AWS_TFSTATE_BUCKET` | AWS S3 bucket for Terraform state |
| `GCP_PROJECT_ID` | Firebase / Google Cloud Project ID |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Full resource path `projects/<num>/locations/global/workloadIdentityPools/github-pool/providers/github-provider` |
| `GCP_SERVICE_ACCOUNT` | `cloudframe-github-deploy@<project-id>.iam.gserviceaccount.com` |
| `ENTRA_TENANT_ID` | Microsoft Entra ID Tenant ID (or `consumers` for personal Microsoft accounts) |
| `ENTRA_CLIENT_ID` | Microsoft Entra ID SPA Application (Client) ID |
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

### Deploy & Teardown

1. **PR Check:** Open a PR against `main` -> [`.github/workflows/pr-checks.yml`](.github/workflows/pr-checks.yml) runs `pytest`, `npm run build`, and `terraform plan` on both GCP and AWS.
2. **Deploy:** Merge into `main` -> [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) applies `infra/gcp` (Firestore, Firebase Hosting site, cross-cloud SA key), packages & applies `infra/aws` (API Gateway, Lambdas, S3, Secrets Manager), builds & deploys the SPA to Firebase Hosting, and runs smoke tests.
3. **Teardown:** After demo recording, run **Actions -> Destroy Multi-Cloud Infrastructure** ([`.github/workflows/destroy.yml`](.github/workflows/destroy.yml)) with `DESTROY`.

---

## Cost Estimate & Actual Cost

| Service | Tier | Estimated Cost (Term Project) |
| --- | --- | --- |
| **GCP Firebase Hosting** | Spark Free Plan (`10 GB`, `360 MB/day`) | **$0.00** |
| **GCP Cloud Firestore** | Always Free (`1 GB`, `50k` reads/day, `20k` writes/day) | **$0.00** |
| **AWS API Gateway (HTTP API v2)** | Free Tier (`1M` calls/mo for 12 mo) / `$1.00/M` | **$0.00** |
| **AWS Lambda (`api` + `thumbnailer`)** | Always Free (`1M` reqs & `400k` GB-s/mo) | **$0.00** |
| **Amazon S3 (Media + TF State)** | Free Tier (`5 GB`, `20k GET`, `2k PUT`) | **$0.00 – $0.05** |
| **AWS Secrets Manager** | 1 secret (`$0.40/mo` prorated by hours active) | **$0.01 – $0.40** |
| **Microsoft Entra ID + GA4** | Free | **$0.00** |
| **Estimated Total** | | **< $0.50 / month** |

### Actual Cost Screenshot

> `[Add screenshot of AWS Cost Explorer / Budgets and Firebase Spark Usage showing actual spend before teardown]`

---

## Author & Contribution

- **Solo Project — Ali Fuat Akyemiş:** Implemented the CloudFrame React/MSAL/GA4 frontend, FastAPI AWS Lambda backend, cross-cloud Firestore REST client, Pillow S3-event Lambda thumbnailer, AWS & GCP Terraform stacks, GitHub Actions OIDC CI/CD workflows, and automated test suite.
