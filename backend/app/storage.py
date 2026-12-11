"""Local filesystem and private AWS S3 photo storage implementations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .secrets import SecretManagerProvider


class LocalPhotoStorage:
    """Stores original photos and generated thumbnails under local directories."""

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = storage_dir
        self.originals_dir = storage_dir / "originals"
        self.thumbnails_dir = storage_dir / "thumbnails"

    def ensure_directories(self) -> None:
        """Create local storage directories if they do not exist."""
        self.originals_dir.mkdir(parents=True, exist_ok=True)
        self.thumbnails_dir.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, relative_key: str) -> Path:
        root = self.storage_dir.resolve()
        candidate = (root / relative_key).resolve()
        if not candidate.is_relative_to(root):
            raise ValueError("Resolved storage path escapes storage directory.")
        return candidate

    def save_original(self, relative_key: str, data: bytes) -> None:
        """Write original photo bytes to disk."""
        self.ensure_directories()
        target = self._safe_path(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def save_thumbnail(self, relative_key: str, data: bytes) -> None:
        """Write generated JPEG thumbnail bytes to disk."""
        self.ensure_directories()
        target = self._safe_path(relative_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def resolve_path(self, relative_key: str) -> Path | None:
        """Return verified path if file exists inside local storage."""
        if not relative_key:
            return None
        try:
            candidate = self._safe_path(relative_key)
        except ValueError:
            return None
        return candidate if candidate.is_file() else None

    def delete_keys(self, keys: list[str]) -> None:
        """Delete one or more local files if present."""
        for key in keys:
            if not key:
                continue
            try:
                candidate = self._safe_path(key)
            except ValueError:
                continue
            candidate.unlink(missing_ok=True)


class S3PhotoStorage:
    """Generates short-lived AWS S3 presigned URLs from GCP Cloud Run."""

    def __init__(
        self,
        bucket_name: str,
        region_name: str,
        secret_provider: SecretManagerProvider,
        client: Any | None = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.region_name = region_name
        self.secret_provider = secret_provider
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            import boto3  # Lazy import so local mode needs no boto3.

            secrets = self.secret_provider.get_secrets()
            kwargs: dict[str, Any] = {"region_name": self.region_name}
            if secrets.aws_access_key_id and secrets.aws_secret_access_key:
                kwargs["aws_access_key_id"] = secrets.aws_access_key_id
                kwargs["aws_secret_access_key"] = secrets.aws_secret_access_key
            self._client = boto3.client("s3", **kwargs)
        return self._client

    def ensure_directories(self) -> None:
        """No-op in cloud mode because Terraform provisions the S3 bucket."""

    def generate_presigned_put(
        self,
        key: str,
        content_type: str,
        expires_in: int,
    ) -> tuple[str, dict[str, str]]:
        """Generate a presigned PUT URL for direct browser-to-S3 upload."""
        url = self._get_client().generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )
        return url, {"Content-Type": content_type}

    def generate_presigned_get(
        self,
        key: str,
        expires_in: int,
        download_filename: str | None = None,
        content_type: str | None = None,
    ) -> str:
        """Generate a presigned GET URL for viewing or downloading an S3 object."""
        params: dict[str, Any] = {
            "Bucket": self.bucket_name,
            "Key": key,
        }
        if content_type:
            params["ResponseContentType"] = content_type
        if download_filename:
            safe_name = download_filename.replace('"', "")
            params["ResponseContentDisposition"] = (
                f'attachment; filename="{safe_name}"'
            )
        return self._get_client().generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expires_in,
        )

    def delete_keys(self, keys: list[str]) -> None:
        """Delete S3 objects for a removed photo."""
        valid = [k for k in keys if k]
        if not valid:
            return
        client = self._get_client()
        for key in valid:
            client.delete_object(Bucket=self.bucket_name, Key=key)
