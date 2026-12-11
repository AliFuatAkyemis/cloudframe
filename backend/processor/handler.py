"""AWS Lambda triggered by S3 ObjectCreated events on originals/."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.imaging import InvalidImageError, validate_and_process_image

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
THUMBNAIL_MAX_PX = 480
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _compute_signature(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _default_http_post(url: str, body: bytes, headers: dict[str, str]) -> int:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return int(resp.status)


def _fetch_webhook_secret(secret_arn: str, secrets_client: Any) -> str:
    if not secret_arn:
        return os.getenv("CLOUDFRAME_WEBHOOK_SECRET", "").strip()
    resp = secrets_client.get_secret_value(SecretId=secret_arn)
    raw = resp.get("SecretString") or "{}"
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict) and "webhook_secret" in parsed:
            return str(parsed["webhook_secret"]).strip()
    except json.JSONDecodeError:
        pass
    return raw.strip()


def process_s3_event(
    event: dict[str, Any],
    s3_client: Any | None = None,
    secrets_client: Any | None = None,
    http_poster: Callable[[str, bytes, dict[str, str]], int] | None = None,
    callback_url: str | None = None,
    secret_arn: str | None = None,
    region_name: str | None = None,
) -> list[dict[str, Any]]:
    """Generate a JPEG thumbnail in S3 and send a signed callback to GCP Cloud Run."""
    region = region_name or os.getenv("AWS_REGION", "eu-central-1")
    target_url = (callback_url or os.getenv("CLOUDFRAME_CALLBACK_URL", "")).strip()
    arn = (secret_arn or os.getenv("CLOUDFRAME_WEBHOOK_SECRET_ARN", "")).strip()
    poster = http_poster or _default_http_post

    if s3_client is None or (arn and secrets_client is None):
        import boto3

        if s3_client is None:
            s3_client = boto3.client("s3", region_name=region)
        if arn and secrets_client is None:
            secrets_client = boto3.client("secretsmanager", region_name=region)

    webhook_secret = _fetch_webhook_secret(arn, secrets_client)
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

        callback_payload: dict[str, Any]
        if ext not in SUPPORTED_EXTENSIONS:
            s3_client.delete_object(Bucket=bucket, Key=key)
            callback_payload = {
                "photo_id": photo_id,
                "status": "REJECTED",
                "error_reason": "Unsupported file extension",
                "processed_at": processed_at,
            }
        else:
            obj = s3_client.get_object(Bucket=bucket, Key=key)
            raw_bytes = obj["Body"].read(MAX_FILE_SIZE_BYTES + 1)

            if len(raw_bytes) == 0 or len(raw_bytes) > MAX_FILE_SIZE_BYTES:
                s3_client.delete_object(Bucket=bucket, Key=key)
                reason = (
                    "Empty file"
                    if len(raw_bytes) == 0
                    else "File exceeds 10 MB limit"
                )
                callback_payload = {
                    "photo_id": photo_id,
                    "status": "REJECTED",
                    "error_reason": reason,
                    "processed_at": processed_at,
                }
            else:
                try:
                    processed = validate_and_process_image(
                        raw_bytes, max_thumb_px=THUMBNAIL_MAX_PX
                    )
                except InvalidImageError as exc:
                    s3_client.delete_object(Bucket=bucket, Key=key)
                    callback_payload = {
                        "photo_id": photo_id,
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
                    callback_payload = {
                        "photo_id": photo_id,
                        "status": "READY",
                        "thumbnail_key": thumb_key,
                        "width": processed.width,
                        "height": processed.height,
                        "sha256": processed.sha256,
                        "size_bytes": len(raw_bytes),
                        "processed_at": processed_at,
                    }

        if target_url:
            body_bytes = json.dumps(callback_payload).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "X-CloudFrame-Signature": _compute_signature(body_bytes, webhook_secret),
            }
            poster(target_url, body_bytes, headers)

        results.append(callback_payload)

    return results


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint invoked by S3 ObjectCreated notifications."""
    processed = process_s3_event(event)
    return {"processed": processed, "count": len(processed)}
