"""AWS Lambda triggered by S3 ObjectCreated events on originals/."""

from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.firestore_rest import FirestoreRestClient
from app.imaging import InvalidImageError, validate_and_process_image
from app.secrets import AWSSecretsProvider, RuntimeSecrets

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
THUMBNAIL_MAX_PX = 480
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def process_s3_event(
    event: dict[str, Any],
    s3_client: Any | None = None,
    secrets_client: Any | None = None,
    firestore_client: FirestoreRestClient | None = None,
    secret_arn: str | None = None,
    region_name: str | None = None,
    collection_name: str | None = None,
) -> list[dict[str, Any]]:
    """Validate S3 image, generate JPEG thumbnail in S3, and update GCP Firestore."""
    region = region_name or os.getenv("AWS_REGION", "eu-central-1")
    arn = (secret_arn if secret_arn is not None else os.getenv("CLOUDFRAME_SECRET_ARN", "")).strip()
    collection = collection_name or os.getenv("FIRESTORE_COLLECTION", "photos").strip()

    if s3_client is None:
        import boto3

        s3_client = boto3.client("s3", region_name=region)

    if firestore_client is None:
        provider = AWSSecretsProvider(
            secret_arn=arn,
            region_name=region,
            fallback=RuntimeSecrets(
                gcp_project_id=os.getenv("GCP_PROJECT_ID", "").strip(),
                gcp_service_account_json=os.getenv("GCP_SERVICE_ACCOUNT_JSON", "").strip(),
            ),
            client=secrets_client,
        )
        secrets = provider.get_secrets()
        if not secrets.gcp_project_id or not secrets.gcp_service_account_json:
            raise RuntimeError(
                "Missing gcp_project_id or gcp_service_account_json in AWS Secrets Manager."
            )
        firestore_client = FirestoreRestClient(
            project_id=secrets.gcp_project_id,
            service_account_json=secrets.gcp_service_account_json,
            collection_name=collection,
        )

    results: list[dict[str, Any]] = []

    for record in event.get("Records", []):
        s3_info = record.get("s3", {})
        bucket = s3_info.get("bucket", {}).get("name", "")
        raw_key = s3_info.get("object", {}).get("key", "")
        key = urllib.parse.unquote_plus(raw_key)
        if not bucket or not key:
            continue

        file_path = Path(key)
        photo_id = file_path.stem
        ext = file_path.suffix.lower()
        processed_at = _utc_now_iso()

        updates: dict[str, Any]
        if ext not in SUPPORTED_EXTENSIONS:
            s3_client.delete_object(Bucket=bucket, Key=key)
            updates = {
                "status": "REJECTED",
                "error_reason": "Unsupported file extension",
                "processed_at": processed_at,
            }
        else:
            obj = s3_client.get_object(Bucket=bucket, Key=key)
            raw_bytes = obj["Body"].read(MAX_FILE_SIZE_BYTES + 1)

            if len(raw_bytes) == 0 or len(raw_bytes) > MAX_FILE_SIZE_BYTES:
                s3_client.delete_object(Bucket=bucket, Key=key)
                updates = {
                    "status": "REJECTED",
                    "error_reason": (
                        "Empty file"
                        if len(raw_bytes) == 0
                        else "File exceeds 10 MB limit"
                    ),
                    "processed_at": processed_at,
                }
            else:
                try:
                    processed = validate_and_process_image(
                        raw_bytes, max_thumb_px=THUMBNAIL_MAX_PX
                    )
                except InvalidImageError as exc:
                    s3_client.delete_object(Bucket=bucket, Key=key)
                    updates = {
                        "status": "REJECTED",
                        "error_reason": str(exc),
                        "processed_at": processed_at,
                    }
                else:
                    thumb_key = f"thumbnails/{photo_id}.jpg"
                    s3_client.put_object(
                        Bucket=bucket,
                        Key=thumb_key,
                        Body=processed.thumbnail_bytes,
                        ContentType="image/jpeg",
                    )
                    updates = {
                        "status": "READY",
                        "thumbnail_key": thumb_key,
                        "width": processed.width,
                        "height": processed.height,
                        "sha256": processed.sha256,
                        "size_bytes": len(raw_bytes),
                        "error_reason": None,
                        "processed_at": processed_at,
                    }

        firestore_client.patch_document(photo_id, updates)
        results.append({"photo_id": photo_id, **updates})

    return results


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint invoked by S3 ObjectCreated notifications."""
    processed = process_s3_event(event)
    return {"processed": processed, "count": len(processed)}
