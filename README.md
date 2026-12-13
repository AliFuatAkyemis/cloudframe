# CloudFrame — Multi-Cloud Serverless Photo Gallery

CloudFrame is a private, serverless multi-cloud photo gallery built across **Amazon Web Services (AWS)** and **Google Cloud / Firebase**, combining **Microsoft Entra ID** authentication with **Google Analytics 4** telemetry.

Users authenticate with Microsoft Entra ID, request short-lived **Amazon S3** presigned upload URLs from **AWS API Gateway + FastAPI Lambda**, and upload JPG, PNG, or WEBP photos directly to a private S3 bucket. Each upload triggers an event-driven **AWS Lambda** image processor (`Pillow`) that validates the file, generates a 480px JPEG thumbnail back to S3, computes its SHA-256 digest, and updates photo metadata directly in **Google Cloud Firestore**. The React + TypeScript single-page application is served globally from **Firebase Hosting**.

---

## Walkthrough

- **Walkthrough Video:** `[Add Walkthrough Video Link]`

---

## Key Features

- **Microsoft Entra ID Authentication:** Browser login via `@azure/msal-react` supporting both organizational Entra tenants and personal Microsoft accounts (`common`), paired with backend RS256 JWKS verification.
- **Direct Presigned S3 Uploads:** Browser uploads files directly to a private S3 bucket over HTTPS with upload progress tracking and automatic 10 MB / format validation.
- **Event-Driven Thumbnail Pipeline:** `s3:ObjectCreated:*` events invoke a dedicated Pillow Lambda that strips unsafe metadata, normalizes EXIF orientation, writes 480px JPEG thumbnails, and updates Firestore via REST v1.
- **Album Organization & Instant Search:** Filter photos by album (`Travel`, `Nature`, `Campus`, `Architecture`, `Other`) or search instantly by title, filename, or album.
- **Studio Lightbox & Integrity Check:** View full-resolution originals via time-limited presigned GET URLs, inspect resolution and copyable SHA-256 digests, download originals, or delete photos cleanly across both S3 and Firestore.
- **Analytics:** Google Analytics 4 (`gtag.js`) tracks `sign_in_microsoft`, `upload_photo`, `view_photo`, `download_photo`, and `delete_photo` events.

---

## Multi-Cloud Architecture

```mermaid
flowchart TB
    subgraph Client["Client"]
        User["Browser (React + TypeScript + MSAL + GA4)"]
    end

    subgraph External["Identity & Analytics"]
        Entra["Microsoft Entra ID (OIDC / RS256 JWKS)"]
        GA4["Google Analytics 4 (Custom Events)"]
    end

    subgraph GCP["Google Cloud / Firebase (Spark Free)"]
        FB["Firebase Hosting (Global HTTPS CDN)"]
        FS["Cloud Firestore Native (photos collection)"]
    end

    subgraph AWS["Amazon Web Services (eu-central-1)"]
        APIGW["API Gateway (HTTP API v2)"]
        APILambda["API Lambda (FastAPI + Mangum)"]
        S3["Private S3 Bucket (originals/ & thumbnails/)"]
        ThumbLambda["Thumbnailer Lambda (Pillow S3 Trigger)"]
        Secrets["AWS Secrets Manager (runtime-secrets)"]
    end

    User -->|"HTTPS SPA"| FB
    User -->|"OIDC Sign-In"| Entra
    User -->|"gtag custom events"| GA4
    User -->|"REST + Bearer JWT"| APIGW
    User -->|"Direct Presigned PUT / GET"| S3

    APIGW -->|"AWS_PROXY"| APILambda
    APILambda -->|"Verify RS256 JWKS"| Entra
    APILambda -->|"GetSecretValue"| Secrets
    APILambda -->|"Sign SigV4 URLs / Delete"| S3
    APILambda -->|"REST v1 CRUD & Query"| FS

    S3 -->|"s3:ObjectCreated:* (originals/)"| ThumbLambda
    ThumbLambda -->|"GetSecretValue"| Secrets
    ThumbLambda -->|"Write 480px JPEG (thumbnails/)"| S3
    ThumbLambda -->|"REST v1 PATCH (READY / REJECTED)"| FS
```

### Upload & Thumbnail Processing Flow

```mermaid
sequenceDiagram
    autonumber
    participant User as Browser
    participant API as AWS API Lambda
    participant FS as GCP Firestore
    participant S3 as AWS Private S3
    participant Thumb as AWS Thumbnailer Lambda

    User->>API: POST /api/photos/presign (Entra Bearer JWT)
    API->>FS: Create photo document (status = PROCESSING)
    API-->>User: Short-lived SigV4 Presigned PUT URL (5 min)
    User->>S3: Direct HTTPS PUT to originals/{id}.{ext}
    S3-->>Thumb: Trigger s3:ObjectCreated:* event
    Thumb->>S3: Read original & write 480px JPEG to thumbnails/{id}.jpg
    Thumb->>FS: REST v1 PATCH (status = READY, dimensions, SHA-256)
    User->>API: GET /api/photos
    API->>FS: Query photos by owner_id
    API-->>User: Photo list with Presigned GET URLs (15 min)
```

### Component Placement

| Component | Provider / Service | Rationale |
| --- | --- | --- |
| **Web Interface** | **Google Cloud / Firebase Hosting** | Global HTTPS CDN hosting for the React + Vite SPA (`10 GB` storage and `360 MB/day` transfer on the Spark Free Plan) with zero-cache `index.html` and immutable hashed asset caching. |
| **Persistent Database** | **Google Cloud Firestore (Native)** | Serverless NoSQL document store (`1 GB`, `50k` reads/day, `20k` writes/day free); accessed cross-cloud from AWS Lambdas over Firestore REST v1 using OAuth2 Service Account JWTs. |
| **Backend API** | **AWS API Gateway (HTTP API v2) + Lambda (`cloudframe-prod-api`)** | Scale-to-zero FastAPI + Mangum runtime packaged as a lightweight ZIP without container registry overhead, staying within AWS Free Tier (`1M` requests/month). |
| **Object Storage** | **Amazon S3 (Private Bucket)** | Fully private bucket (`block_public_acls = true`, AES-256 encryption, strict CORS) storing `originals/` and `thumbnails/`; browsers never touch AWS credentials and only use short-lived SigV4 presigned URLs. |
| **Event-Driven Function** | **AWS Lambda (`cloudframe-prod-thumbnailer`)** | Triggered asynchronously by `s3:ObjectCreated:*` on `originals/`; validates image payloads with Pillow, generates 480px JPEG thumbnails into `thumbnails/`, and patches Firestore status (`READY` or `REJECTED`). |
| **Secrets Management** | **AWS Secrets Manager** | Stores runtime Entra ID configuration and the GCP Service Account JSON key inside `cloudframe/prod/runtime-secrets`; Lambdas receive only `CLOUDFRAME_SECRET_ARN` and least-privilege `secretsmanager:GetSecretValue`. |
| **Authentication** | **Microsoft Entra ID** | OIDC / OAuth 2.0 SPA application (`CloudFrame Web`) supporting multi-tenant and personal Microsoft accounts; every API request is verified via RS256 JWKS signature and issuer/audience checks. |
| **Analytics** | **Google Analytics 4 (`gtag.js`)** | Tracks gallery page views and custom interaction events across sign-in, upload, inspection, download, and deletion. |
| **Infrastructure as Code** | **Terraform (`infra/aws/`, `infra/gcp/`)** | Independent Terraform root modules per cloud sharing encrypted AWS S3 remote state with native lockfile support (`use_lockfile = true`). |
| **CI/CD Pipelines** | **GitHub Actions + OIDC** | Passwordless `id-token: write` federation into AWS IAM and GCP Workload Identity Federation for automated testing, Terraform planning on PRs, and end-to-end deployments on `main`. |

---

## Security & Secrets Management

- **Zero Secrets in Git or Plain Env Vars:** Neither the repository nor commit history contains private keys, cloud credentials, or client secrets. Lambda environment variables contain only non-sensitive configuration and `CLOUDFRAME_SECRET_ARN`.
- **Cross-Cloud Secret Isolation:** Terraform provisions the GCP Firestore Service Account key inside `infra/gcp` and writes it directly into AWS Secrets Manager (`cloudframe/prod/runtime-secrets`) via encrypted S3 remote state—never passing secret values through plain GitHub job outputs.
- **Private Media Access:** S3 public access is completely blocked. Uploads expire in 5 minutes (`presign_upload_expires_seconds = 300`), and view/download presigned GET URLs expire in 15 minutes (`presign_media_expires_seconds = 900`) and are only issued to the verified `owner_id`.
- **Passwordless CI/CD:** GitHub Actions authenticates to AWS (`sts:AssumeRoleWithWebIdentity`) and Google Cloud (Workload Identity Federation) using short-lived OIDC tokens instead of long-lived IAM keys.

---

## Project Structure

```text
cloudframe/
├── .github/workflows/
│   ├── pr-checks.yml            # Pull requests: pytest, Vite build, OIDC terraform plan (GCP + AWS)
│   ├── deploy.yml               # main branch: checks -> GCP IaC -> AWS IaC -> Firebase Hosting -> smoke test
│   └── destroy.yml              # Manual teardown: terraform destroy across AWS and GCP
├── backend/
│   ├── app/
│   │   ├── auth.py              # Microsoft Entra RS256 JWKS verifier (org + personal MSA)
│   │   ├── config.py            # Local vs cloud runtime settings & validation specs
│   │   ├── firestore_rest.py    # Lightweight GCP Firestore v1 REST client (PyJWT + cryptography)
│   │   ├── imaging.py           # Pillow validation, EXIF normalization, SHA-256, JPEG thumbnailer
│   │   ├── lambda_handler.py    # Mangum ASGI adapter for AWS Lambda
│   │   ├── main.py              # FastAPI app factory & CORS middleware
│   │   ├── repository.py        # SQLitePhotoRepository (local) + FirestorePhotoRepository (cloud)
│   │   ├── routes.py            # /api/health, /api/photos, /api/photos/presign, /api/photos/{id}
│   │   ├── schemas.py           # Pydantic v2 request/response models
│   │   ├── secrets.py           # AWS Secrets Manager loader with TTL cache
│   │   ├── service.py           # Shared PhotoService business logic
│   │   └── storage.py           # LocalPhotoStorage + S3PhotoStorage (regional SigV4 presigned URLs)
│   ├── processor/
│   │   └── handler.py           # S3-triggered AWS Lambda thumbnailer & Firestore updater
│   ├── tests/
│   │   └── test_cloudframe.py   # Local, Entra RS256 JWT, Secrets Manager, Firestore REST & S3 Lambda tests
│   ├── requirements.txt
│   ├── requirements-api-lambda.txt
│   ├── requirements-lambda.txt
│   └── requirements-ci.txt
├── frontend/
│   ├── public/favicon.svg       # Custom CloudFrame vector favicon
│   ├── firebase.json            # Firebase Hosting SPA rewrites, security headers & cache policies
│   ├── index.html               # App shell, metadata & typography
│   ├── src/
│   │   ├── auth/msalConfig.ts   # MSAL configuration & token acquisition
│   │   ├── components/          # Header, SignInView, UploadModal, PhotoGrid, LightboxModal, Icons
│   │   ├── services/photoService.ts
│   │   ├── types/photo.ts
│   │   └── utils/               # format.ts + analytics.ts (GA4)
│   └── .env.example
├── infra/
│   ├── aws/                     # API Gateway, Lambdas, S3, Secrets Manager, $5 AWS Budget
│   └── gcp/                     # Firestore Native, Firebase Hosting Site, Cross-cloud Service Account
├── scripts/
│   ├── bootstrap-cloud.sh       # One-time AWS & GCP OIDC bootstrap CLI reference
│   └── package_lambda.sh        # Builds api_lambda.zip & thumbnailer_lambda.zip
├── dev.sh                       # Single-command local dev runner
└── README.md
```

---

## Local Development & Testing

Run CloudFrame locally using SQLite and local filesystem storage under `backend/storage/` and `backend/data/`:

```bash
# 1. Backend virtual environment (optional if packages are installed globally)
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

# 2. Frontend dependencies
cd frontend && npm install && cd ..

# 3. Start FastAPI (:8000) and Vite (:5173)
./dev.sh
```

Run the automated test suite and production frontend build check:

```bash
PYTHONPATH=backend python3 -m unittest discover -s backend/tests -v
npm run build --prefix frontend
```

---

## Infrastructure as Code & CI/CD

### One-Time Bootstrap Prerequisites

The following foundational resources are created once outside Terraform because they either host Terraform's own remote state or provide the identity/auth primitives required before automated deployments can run:

1. **Terraform Remote State S3 Bucket (`cloudframe-tfstate-<account-id>`):** Stores encrypted remote state for both `infra/aws` and `infra/gcp` (`use_lockfile = true`). Cannot be managed by the stacks that store their state inside it.
2. **OIDC Trust Identities (`AWS IAM OIDC Provider + Role` & `GCP Workload Identity Pool/Provider + Deploy Service Account`):** Grants GitHub Actions passwordless deployment access before Terraform runs.
3. **Firebase Project (Spark Free Plan):** Created once in the Firebase Console so Terraform can enable APIs, provision Firestore Native, and attach the Firebase Hosting site without attaching a GCP billing card.
4. **Microsoft Entra ID SPA App Registration (`CloudFrame Web`):** Provides the OAuth 2.0 / OIDC Client ID and authorized SPA redirect URIs (`http://localhost:5173`, `https://<gcp-project-id>-gallery.web.app`, `https://<gcp-project-id>-gallery.firebaseapp.com`).
5. **Google Analytics 4 Web Stream:** Provides the `G-XXXXXXXXXX` Measurement ID injected into the frontend build.

Reference bootstrap commands are documented in [`scripts/bootstrap-cloud.sh`](scripts/bootstrap-cloud.sh).

### GitHub Actions Secrets & Variables

#### Repository Secrets (`Settings -> Secrets and variables -> Actions -> Secrets`)

| Secret | Description |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | AWS IAM Role ARN assumed via GitHub OIDC (`arn:aws:iam::<account-id>:role/cloudframe-github-deploy`) |
| `AWS_TFSTATE_BUCKET` | S3 bucket storing `cloudframe-aws.tfstate` and `cloudframe-gcp.tfstate` |
| `GCP_PROJECT_ID` | Google Cloud / Firebase project ID |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` | Full Workload Identity Provider resource path |
| `GCP_SERVICE_ACCOUNT` | Deployer Service Account email (`cloudframe-github-deploy@<project-id>.iam.gserviceaccount.com`) |
| `ENTRA_TENANT_ID` | Microsoft Entra ID tenant ID, `common` (org + personal MSA), or `consumers` |
| `ENTRA_CLIENT_ID` | Microsoft Entra ID SPA Application (Client) ID |
| `BUDGET_ALERT_EMAIL` | Email address for AWS budget threshold notifications |
| `ENTRA_API_AUDIENCE` | *(Optional)* Custom Entra API audience when using access tokens instead of ID tokens |
| `ENTRA_API_SCOPE` | *(Optional)* Custom Entra API scope matching `ENTRA_API_AUDIENCE` |

#### Repository Variables (`Settings -> Secrets and variables -> Actions -> Variables`)

| Variable | Default / Example |
| --- | --- |
| `AWS_REGION` | `eu-central-1` |
| `GCP_REGION` | `europe-west3` |
| `FIRESTORE_LOCATION` | `eur3` |
| `GA4_MEASUREMENT_ID` | `G-XXXXXXXXXX` |

### Workflows

1. **Pull Requests ([`.github/workflows/pr-checks.yml`](.github/workflows/pr-checks.yml)):** Runs backend unit tests, frontend TypeScript/Vite build verification, `terraform fmt -check`, `terraform validate`, and `terraform plan` across both `infra/gcp` and `infra/aws`.
2. **Production Deployments ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)):** Runs checks, applies `infra/gcp`, packages both AWS Lambda ZIPs, applies `infra/aws` (reading the GCP Service Account key and Firebase origin directly from remote state), builds and deploys the SPA to Firebase Hosting, and verifies live health, CORS headers, and HTTP 200 status.
3. **Teardown ([`.github/workflows/destroy.yml`](.github/workflows/destroy.yml)):** Manual `workflow_dispatch` workflow requiring explicit `DESTROY` confirmation to tear down all Terraform-managed AWS and GCP resources cleanly.

---

## Operational Cost Profile

CloudFrame is engineered to scale to zero across every compute, storage, database, and hosting layer—avoiding NAT gateways, always-on VMs, managed Kubernetes clusters, or provisioned databases:

| Service | Tier / Pricing Model | Estimated Monthly Cost |
| --- | --- | --- |
| **Firebase Hosting** | Spark Free Plan (`10 GB` storage, `360 MB/day` transfer) | **$0.00** |
| **Google Cloud Firestore** | Always Free (`1 GB`, `50k` reads/day, `20k` writes/day) | **$0.00** |
| **AWS API Gateway (HTTP API v2)** | Free Tier (`1M` calls/month for 12 months, then `$1.00/M`) | **$0.00** |
| **AWS Lambda (`api` + `thumbnailer`)** | Always Free (`1M` requests & `400k` GB-seconds/month) | **$0.00** |
| **Amazon S3 (Media + TF State)** | Free Tier (`5 GB`, `20k` GET, `2k` PUT) + lifecycle multipart cleanup | **$0.00 – $0.05** |
| **AWS Secrets Manager** | 1 secret (`$0.40/month`, prorated hourly) | **$0.01 – $0.40** |
| **Microsoft Entra ID & GA4** | Free tier | **$0.00** |
| **Estimated Total** | | **< $0.50 / month** |

> **Budget & Spend Controls:** AWS is guarded by a Terraform-managed `$5.00` monthly cost alert (`aws_budgets_budget.monthly_cost_guard`, alerting at 80% actual spend). The GCP/Firebase project runs on the **Spark Free Plan** with no billing account attached, enforcing a hard `$0.00` spend cap without requiring a separate GCP Billing Budget.

### Observed Usage & Cost

**AWS Monthly Budget & Actual Spend (`$0.00 / $5.00`):**

![AWS Monthly Budget and Spend](docs/images/aws-cost-budget.png)

**Google Cloud / Firebase Spark Free Plan (`No-cost / $0.00`):**

![Firebase Spark Plan Usage and Quotas](docs/images/gcp-firebase-usage.png)

---

## Roadmap & Future Improvements

- **Keyless Cross-Cloud Federation:** Replace the static GCP Service Account JSON stored in AWS Secrets Manager with **AWS IAM → GCP Workload Identity Federation** so AWS Lambdas exchange short-lived AWS STS credentials for Firestore OAuth tokens directly.
- **EXIF Metadata Panel:** Surface camera make, lens, aperture, and capture timestamp extracted during thumbnail generation inside the Lightbox inspector.
- **Shared Albums & Thumbnails CDN:** Add optional read-only album share links and CloudFront caching in front of presigned thumbnail reads.

---

## Author

- **Ali Fuat Akyemiş:** Architecture design, React/TypeScript/MSAL/GA4 frontend, FastAPI AWS Lambda backend, cross-cloud Firestore REST client, Pillow S3-event thumbnailer Lambda, AWS & GCP Terraform stacks, GitHub Actions OIDC pipelines, and automated test suite.
