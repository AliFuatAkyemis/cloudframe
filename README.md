# StudyDrop — Multi-Cloud Study Material Workspace

StudyDrop is a serverless, multi-cloud study material management web application built across **Microsoft Azure** and **Amazon Web Services (AWS)**. Users authenticate with **Microsoft Entra ID**, upload PDF/PNG/JPG study files directly to a private **Amazon S3** bucket via short-lived presigned URLs, trigger an event-driven **AWS Lambda** file validator/inspector, query metadata from **Amazon DynamoDB**, and track custom usage events in **Google Analytics 4**.

It also supports a **100% local MVP mode** (`./dev.sh`) backed by SQLite and the local filesystem for rapid development.

---

## Demo Video

- **Demo Video (≤ 10 minutes):** `[Add YouTube Unlisted / OneDrive / Google Drive Link Here]`

<details>
<summary>10-Minute Demo Recording Checklist</summary>

1. **0:00 – 1:00 — Idea & Architecture Diagram:** Walk through the Azure + AWS multi-cloud diagram and cross-cloud flow.
2. **1:00 – 5:00 — Live Running App:**
   - Sign in with Microsoft Entra ID on the Azure Static Web Apps URL.
   - Upload a study PDF/PNG/JPG (showing DynamoDB `PENDING` -> S3 `ObjectCreated` -> Processor Lambda -> `PROCESSED` with SHA-256 + page/dimension summary).
   - Download the file via presigned S3 URL.
   - Show custom events (`sign_in_microsoft`, `upload_study_material`, `download_study_material`) appearing in GA4 Real-time view.
3. **5:00 – 9:00 — Infrastructure, CI/CD & Secrets:**
   - Walk through `infra/azure/` and `infra/aws/` Terraform modules and remote state config.
   - Show GitHub Actions PR `terraform plan` and `main` merge `deploy` runs using OIDC.
   - Show Entra ID configuration stored in AWS Secrets Manager (`studydrop/prod/entra-auth`), never in git or plain Lambda env vars.
4. **9:00 – 10:00 — Cost & Improvements:** Show AWS/Azure billing dashboards ($0–$1) and describe future improvements (virus scanning, thumbnail generation, custom domain).

</details>

---

## Multi-Cloud Architecture

```mermaid
flowchart LR
    User["Student Browser"] -->|"HTTPS SPA"| SWA["Azure Static Web Apps (Free)"]
    User -->|"OIDC Sign-In"| Entra["Microsoft Entra ID"]
    User -->|"gtag events"| GA4["Google Analytics 4"]

    User -->|"REST + Bearer JWT"| APIGW["AWS API Gateway (HTTP API v2)"]
    APIGW -->|"Invoke"| APILambda["AWS Lambda: studydrop-api (FastAPI + Mangum)"]

    APILambda -->|"GetSecretValue (Entra Config)"| Secrets["AWS Secrets Manager"]
    APILambda -->|"Verify RS256 JWKS"| Entra
    APILambda -->|"PutItem / Query / GetItem"| DDB["Amazon DynamoDB (On-Demand)"]
    APILambda -->|"Presigned PUT & GET URLs"| S3["Amazon S3 (Private Bucket)"]

    User -->|"Direct Presigned PUT / GET"| S3
    S3 -->|"s3:ObjectCreated:*"| ProcLambda["AWS Lambda: studydrop-processor"]
    ProcLambda -->|"Read / Reject Invalid"| S3
    ProcLambda -->|"UpdateItem (SHA-256, Summary, Status)"| DDB
```

### Component Breakdown (Which Cloud & Why)

| Component | Cloud / Service | Why This Provider & Service |
| --- | --- | --- |
| **Web Interface** | **Azure Static Web Apps (Free)** | Global static SPA hosting with HTTPS and zero-cost student/free tier. |
| **Authentication** | **Microsoft Entra ID (SPA + JWT)** | Native Microsoft OIDC identity; browser uses `@azure/msal-react`, backend validates RS256 tokens against Entra JWKS. |
| **Backend API** | **AWS API Gateway HTTP API + Lambda (`studydrop-api`)** | Scales to zero, HTTP API v2 is ~70% cheaper than REST API v1, runs FastAPI via Mangum. |
| **Database** | **Amazon DynamoDB (`PAY_PER_REQUEST`)** | Serverless NoSQL with `owner_id-uploaded_at-index` GSI; zero idle cost, well within Always Free 25 GB / 25 WCU/RCU. |
| **Object Storage** | **Amazon S3 (Private Bucket)** | Private object store with public access blocked; browser uploads/downloads via short-lived presigned URLs so binary files never hit Lambda memory limits. |
| **Event-Driven Function** | **AWS Lambda (`studydrop-processor`)** | Triggered asynchronously by `s3:ObjectCreated:*`; inspects magic bytes, computes SHA-256, extracts PDF page count or PNG/JPG dimensions, and deletes/rejects spoofed uploads. |
| **Secrets** | **AWS Secrets Manager** | Stores Entra ID tenant/client config (`studydrop/prod/entra-auth`); `studydrop-api` only receives `STUDYDROP_SECRET_ARN` and fetches at runtime. |
| **Analytics** | **Google Analytics 4 (`gtag.js`)** | Tracks page views and custom events (`sign_in_microsoft`, `upload_study_material`, `download_study_material`). |
| **IaC & Remote State** | **Terraform (`infra/aws`, `infra/azure`)** | Separate state stacks per cloud using S3 native lockfile (`use_lockfile = true`) and Azure Blob Storage backend. |
| **CI/CD** | **GitHub Actions + OIDC** | Passwordless `id-token: write` federation to AWS IAM and Microsoft Entra ID; PRs run tests + `terraform plan`, merges to `main` deploy end-to-end. |

---

## Project Structure

```text
study-drop/
├── .github/workflows/
│   ├── pr-checks.yml            # PR: pytest, Vite build, OIDC terraform plan (AWS + Azure)
│   ├── deploy.yml               # main: checks -> Azure IaC -> AWS IaC -> SWA build & deploy -> smoke test
│   └── destroy.yml              # manual workflow_dispatch: terraform destroy both clouds
├── backend/
│   ├── app/
│   │   ├── auth.py              # Entra ID RS256 JWT verifier + local dev bypass
│   │   ├── config.py            # Environment-driven settings (local vs aws)
│   │   ├── inspector.py         # Pure-Python magic-byte, SHA-256, PDF/PNG/JPG inspector
│   │   ├── lambda_handler.py    # Mangum ASGI adapter for AWS Lambda
│   │   ├── main.py              # FastAPI wiring + CORS + lifespan
│   │   ├── repository.py        # SQLiteFileRepository + DynamoDBFileRepository
│   │   ├── routes.py            # /api/health, /api/files, /api/files/presign, download routes
│   │   ├── schemas.py           # Pydantic request/response models
│   │   ├── secrets.py           # AWS Secrets Manager loader with TTL cache
│   │   ├── service.py           # Shared FileService business logic
│   │   └── storage.py           # LocalFileStorage + S3FileStorage (presigned URLs)
│   ├── processor/
│   │   └── handler.py           # S3 ObjectCreated event-triggered Lambda handler
│   ├── tests/
│   │   └── test_studydrop.py    # Unit & integration tests (local, RS256 JWT, AWS mocks, S3 event)
│   ├── requirements.txt
│   ├── requirements-lambda.txt
│   └── requirements-ci.txt
├── frontend/
│   ├── public/staticwebapp.config.json
│   ├── src/
│   │   ├── auth/msalConfig.ts   # MSAL configuration & silent/popup token acquisition
│   │   ├── components/          # Header, SignInView, UploadZone, FileList
│   │   ├── services/fileService.ts
│   │   ├── types/file.ts
│   │   └── utils/               # format.ts + analytics.ts (GA4)
│   └── .env.example
├── infra/
│   ├── aws/                     # S3, DynamoDB, Secrets Manager, Lambdas, IAM, API GW, Budgets
│   └── azure/                   # Resource Group, Static Web App (Free), optional Budget
├── scripts/
│   ├── bootstrap-state.sh       # One-time CLI bootstrap reference for state buckets & OIDC
│   └── package_lambdas.sh       # Packages api_lambda.zip & processor_lambda.zip
├── dev.sh                       # Single-command local runner
└── README.md
```

---

## Local Development (SQLite + Local Filesystem)

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ and **npm**

### Setup & Run

```bash
# 1. Backend dependencies (optional if fastapi, uvicorn, python-multipart, PyJWT are already in system python3)
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

# 2. Frontend dependencies
cd frontend && npm install && cd ..

# 3. Start both servers (Frontend :5173, Backend :8000)
./dev.sh
```

`dev.sh` uses `backend/.venv/bin/python` when present and falls back to the system `python3` if dependencies are already installed there. Local files are stored in `backend/uploads/` and metadata in `backend/data/studydrop.db` (overridable via `STUDYDROP_UPLOAD_DIR` and `STUDYDROP_DB_PATH`).

---

## Cloud Deployment & CI/CD Setup

### Resources Created Once by Hand (and Justification)

Per course rules, every cloud resource created manually outside Terraform is listed and justified below:

1. **Terraform Remote State Storage** (`AWS S3 state bucket` + `Azure Storage Account & tfstate container`): Cannot be provisioned inside the same Terraform root module that stores its own state in them.
2. **GitHub Actions OIDC Trust** (`AWS IAM OIDC Identity Provider + Deploy Role` and `Microsoft Entra ID Federated App + Contributor/Storage Blob Data Contributor roles`): Required before GitHub Actions can authenticate passwordlessly to run `terraform apply`.
3. **Microsoft Entra ID SPA App Registration** (`StudyDrop Web`): Registered in Azure Portal with SPA redirect URIs (`http://localhost:5173` and the deployed `https://<app>.azurestaticapps.net`) and ID token issuance enabled.
4. **Google Analytics 4 Property**: Web data stream created in GA4 UI to obtain the `G-XXXXXXXXXX` Measurement ID.
5. **Initial Account Billing Alerts**: $5 monthly budget alerts configured on AWS and Azure accounts before provisioning resources.

Helper commands for steps 1–3 are documented in [`scripts/bootstrap-state.sh`](scripts/bootstrap-state.sh).

### Required GitHub Repository Secrets & Variables

#### Secrets (`Settings -> Secrets and variables -> Actions -> Secrets`)

| Secret Name | Purpose |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | IAM Role ARN assumed by GitHub Actions via OIDC |
| `AWS_TFSTATE_BUCKET` | S3 bucket name for AWS Terraform remote state |
| `AZURE_CLIENT_ID` | App ID of the GitHub OIDC deployment Service Principal |
| `AZURE_TENANT_ID` | Azure subscription tenant ID |
| `AZURE_SUBSCRIPTION_ID` | Target Azure subscription ID |
| `AZURE_TFSTATE_RG` | Resource Group containing the Azure `tfstate` storage account |
| `AZURE_TFSTATE_STORAGE` | Storage Account name containing the `tfstate` container |
| `ENTRA_TENANT_ID` | Tenant ID for user sign-in (stored in AWS Secrets Manager & SPA build) |
| `ENTRA_CLIENT_ID` | SPA App Registration Client ID (stored in AWS Secrets Manager & SPA build) |
| `ENTRA_API_AUDIENCE` | Optional custom API audience (leave empty if using ID token / client ID) |
| `ENTRA_API_SCOPE` | Optional custom API scope for MSAL (leave empty for default OIDC scopes) |
| `BUDGET_ALERT_EMAIL` | Email address for AWS/Azure $5 budget alerts |

#### Variables (`Settings -> Secrets and variables -> Actions -> Variables`)

| Variable Name | Default / Example |
| --- | --- |
| `AWS_REGION` | `eu-central-1` |
| `AZURE_LOCATION` | `westeurope` |
| `AZURE_TFSTATE_CONTAINER` | `tfstate` |
| `GA4_MEASUREMENT_ID` | `G-XXXXXXXXXX` |

### CI/CD Workflow Execution

1. **Pull Request -> `main`:** `.github/workflows/pr-checks.yml` runs `pytest`, builds the React SPA, packages the Lambda archives, and executes `terraform plan` against both Azure and AWS using OIDC.
2. **Merge / Push -> `main`:** `.github/workflows/deploy.yml` runs tests, applies `infra/azure`, passes the generated Static Web App URL into `infra/aws` CORS configuration and applies `infra/aws`, builds the SPA with the live AWS API Gateway URL + Entra ID + GA4 Measurement ID, retrieves the SWA deployment token dynamically via `az staticwebapp secrets list` over OIDC, deploys to Azure Static Web Apps, and runs a smoke test.
3. **Teardown:** Run **Actions -> Destroy Multi-Cloud Infrastructure** (`.github/workflows/destroy.yml`) and type `DESTROY` (or run `terraform destroy` locally in `infra/aws` and `infra/azure`) after recording your demo video.

---

## API Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Returns service status, `storage_backend`, and `auth_enabled` |
| `GET` | `/api/files` | Bearer JWT (AWS) | Lists files owned by the authenticated user |
| `POST` | `/api/files` | Bearer JWT / Local | Local-mode direct multipart upload (PDF, PNG, JPG, ≤ 10 MB) |
| `POST` | `/api/files/presign` | Bearer JWT (AWS) | Creates `PENDING` DynamoDB item and returns presigned S3 `PUT` URL |
| `GET` | `/api/files/{id}/download-url` | Bearer JWT (AWS) | Returns short-lived presigned S3 `GET` URL (or local path) |
| `GET` | `/api/files/{id}/download` | Bearer JWT (AWS) | Redirects (`307`) to presigned S3 URL in AWS mode or streams file locally |

---

## Cost Estimate & Actual Cost

All selected services scale to zero or stay inside Free Tiers (well under the **$30** limit and **$5** budget alert):

| Service | Pricing Tier | Expected Cost (Term Project Demo) |
| --- | --- | --- |
| **Azure Static Web Apps** | Free Tier (`100 GB` bandwidth/mo) | **$0.00** |
| **Microsoft Entra ID** | Workforce / Free tier (< 50k MAU) | **$0.00** |
| **AWS API Gateway (HTTP API v2)** | Free Tier (`1M` calls/mo for 12 mo) / `$1.00/M` | **$0.00** |
| **AWS Lambda (`api` + `processor`)** | Always Free (`1M` reqs & `400k` GB-s/mo) | **$0.00** |
| **Amazon S3 (Uploads + TF State)** | Free Tier (`5 GB` / `20k GET` / `2k PUT`) | **$0.00 – $0.05** |
| **Amazon DynamoDB** | Always Free (`25 GB`, `25 WCU/RCU`) | **$0.00** |
| **AWS Secrets Manager** | 1 secret (`$0.40/mo` prorated by hours active) | **$0.01 – $0.40** |
| **Google Analytics 4** | Free | **$0.00** |
| **Estimated Total** | | **< $0.50 / month** |

### Actual Cost Screenshot

> `[Add screenshot of AWS Cost Explorer / Budgets and Azure Cost Management showing actual spend after deployment and before teardown]`

---

## Author & Contribution

- **Solo Project — Ali Fuat:** Designed and implemented the full-stack application (React + TypeScript + MSAL + GA4 frontend, FastAPI + Mangum + Entra JWT backend, S3-triggered file processor Lambda), authored the AWS and Azure Terraform modules, configured GitHub Actions OIDC CI/CD pipelines, and verified end-to-end deployment and teardown.
# study-drop
