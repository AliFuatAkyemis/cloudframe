"""Application configuration and photo validation constants for CloudFrame."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

ALLOWED_ALBUMS: tuple[str, ...] = (
    "Travel",
    "Nature",
    "Campus",
    "Architecture",
    "Other",
)


@dataclass(frozen=True)
class AllowedPhotoSpec:
    """Validation specification for an allowed photo upload extension."""

    file_type: str
    canonical_extension: str
    canonical_mime: str
    accepted_mimes: frozenset[str]


ALLOWED_PHOTO_SPECS: dict[str, AllowedPhotoSpec] = {
    ".jpg": AllowedPhotoSpec(
        file_type="JPG",
        canonical_extension=".jpg",
        canonical_mime="image/jpeg",
        accepted_mimes=frozenset({"image/jpeg", "image/jpg"}),
    ),
    ".jpeg": AllowedPhotoSpec(
        file_type="JPG",
        canonical_extension=".jpg",
        canonical_mime="image/jpeg",
        accepted_mimes=frozenset({"image/jpeg", "image/jpg"}),
    ),
    ".png": AllowedPhotoSpec(
        file_type="PNG",
        canonical_extension=".png",
        canonical_mime="image/png",
        accepted_mimes=frozenset({"image/png"}),
    ),
    ".webp": AllowedPhotoSpec(
        file_type="WEBP",
        canonical_extension=".webp",
        canonical_mime="image/webp",
        accepted_mimes=frozenset({"image/webp"}),
    ),
}


def _parse_bool(raw: str | None, default: bool) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_origins(raw: str | None) -> tuple[str, ...]:
    if not raw or not raw.strip():
        return ("http://localhost:5173",)
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


@dataclass(frozen=True)
class Settings:
    """Runtime settings supporting local dev mode and GCP+AWS cloud mode."""

    mode: str = field(
        default_factory=lambda: os.getenv("CLOUDFRAME_MODE", "local").strip().lower()
    )
    auth_enabled: bool = field(init=False)
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: _parse_origins(os.getenv("CLOUDFRAME_CORS_ORIGINS"))
    )
    storage_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("CLOUDFRAME_STORAGE_DIR", str(BASE_DIR / "storage"))
        )
    )
    database_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("CLOUDFRAME_DB_PATH", str(BASE_DIR / "data" / "cloudframe.db"))
        )
    )
    gcp_project_id: str = field(
        default_factory=lambda: os.getenv("GCP_PROJECT_ID", "").strip()
    )
    gcp_secret_name: str = field(
        default_factory=lambda: os.getenv("GCP_SECRET_NAME", "").strip()
    )
    firestore_collection: str = field(
        default_factory=lambda: os.getenv("FIRESTORE_COLLECTION", "photos").strip()
    )
    aws_region: str = field(
        default_factory=lambda: os.getenv("AWS_REGION", "eu-central-1").strip()
    )
    aws_s3_bucket: str = field(
        default_factory=lambda: os.getenv("AWS_S3_BUCKET", "").strip()
    )
    # Local fallback env vars used only when GCP_SECRET_NAME is unset.
    entra_tenant_id: str = field(
        default_factory=lambda: os.getenv("ENTRA_TENANT_ID", "").strip()
    )
    entra_client_id: str = field(
        default_factory=lambda: os.getenv("ENTRA_CLIENT_ID", "").strip()
    )
    entra_api_audience: str = field(
        default_factory=lambda: os.getenv("ENTRA_API_AUDIENCE", "").strip()
    )
    aws_access_key_id: str = field(
        default_factory=lambda: os.getenv("AWS_ACCESS_KEY_ID", "").strip()
    )
    aws_secret_access_key: str = field(
        default_factory=lambda: os.getenv("AWS_SECRET_ACCESS_KEY", "").strip()
    )
    webhook_secret: str = field(
        default_factory=lambda: os.getenv("CLOUDFRAME_WEBHOOK_SECRET", "").strip()
    )
    max_file_size_bytes: int = 10 * 1024 * 1024  # 10 MB
    thumbnail_max_px: int = 480
    presign_upload_expires_seconds: int = 300
    presign_media_expires_seconds: int = 900
    allowed_specs: dict[str, AllowedPhotoSpec] = field(
        default_factory=lambda: dict(ALLOWED_PHOTO_SPECS)
    )
    allowed_albums: tuple[str, ...] = ALLOWED_ALBUMS

    def __post_init__(self) -> None:
        default_auth = self.mode == "cloud"
        object.__setattr__(
            self,
            "auth_enabled",
            _parse_bool(os.getenv("CLOUDFRAME_AUTH_ENABLED"), default_auth),
        )
