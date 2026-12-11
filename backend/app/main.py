"""FastAPI application entrypoint and multi-cloud dependency wiring."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import EntraJWTVerifier, build_auth_dependency
from .config import Settings
from .repository import FirestorePhotoRepository, SQLitePhotoRepository
from .routes import create_router
from .secrets import AWSSecretsProvider, RuntimeSecrets
from .service import PhotoService
from .storage import LocalPhotoStorage, S3PhotoStorage


def create_app(
    settings: Settings | None = None,
    storage: LocalPhotoStorage | S3PhotoStorage | None = None,
    repository: SQLitePhotoRepository | FirestorePhotoRepository | None = None,
    secret_provider: AWSSecretsProvider | None = None,
    verifier: EntraJWTVerifier | None = None,
) -> FastAPI:
    """Create and configure the CloudFrame FastAPI application."""
    cfg = settings or Settings()

    if secret_provider is None:
        secret_provider = AWSSecretsProvider(
            secret_arn=cfg.aws_secret_arn,
            region_name=cfg.aws_region,
            fallback=RuntimeSecrets(
                entra_tenant_id=cfg.entra_tenant_id,
                entra_client_id=cfg.entra_client_id,
                entra_api_audience=cfg.entra_api_audience,
                gcp_project_id=cfg.gcp_project_id,
                gcp_service_account_json=cfg.gcp_service_account_json,
            ),
        )

    if storage is None:
        if cfg.mode == "cloud":
            storage = S3PhotoStorage(
                bucket_name=cfg.aws_s3_bucket,
                region_name=cfg.aws_region,
            )
        else:
            storage = LocalPhotoStorage(storage_dir=cfg.storage_dir)

    if repository is None:
        if cfg.mode == "cloud":
            repository = FirestorePhotoRepository(
                secret_provider=secret_provider,
                collection_name=cfg.firestore_collection,
            )
        else:
            repository = SQLitePhotoRepository(database_path=cfg.database_path)

    if verifier is None and cfg.auth_enabled:
        verifier = EntraJWTVerifier(secret_provider=secret_provider)

    get_current_user = build_auth_dependency(
        auth_enabled=cfg.auth_enabled,
        verifier=verifier,
    )
    service = PhotoService(
        settings=cfg,
        storage=storage,
        repository=repository,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        storage.ensure_directories()
        repository.init_db()
        yield

    application = FastAPI(
        title="CloudFrame API",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(create_router(service, cfg, get_current_user))
    return application


app = create_app()
