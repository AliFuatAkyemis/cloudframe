"""Business logic for CloudFrame gallery uploads, listing, webhooks, and deletions."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException, UploadFile, status

from .auth import AuthenticatedUser
from .config import AllowedPhotoSpec, Settings
from .imaging import InvalidImageError, validate_and_process_image
from .repository import PhotoRecord
from .schemas import (
    PhotoItem,
    PhotoListResponse,
    PhotoProcessedWebhook,
    PresignUploadRequest,
    PresignUploadResponse,
)
from .storage import LocalPhotoStorage, S3PhotoStorage

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_HTTP_413_TOO_LARGE = getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)


class PhotoRepositoryProtocol(Protocol):
    """Persistence interface shared by SQLite and Cloud Firestore repositories."""

    def init_db(self) -> None: ...
    def create(self, record: PhotoRecord) -> PhotoRecord: ...
    def list_by_owner(self, owner_id: str, album: str | None = None) -> list[PhotoRecord]: ...
    def get_by_id(self, photo_id: str) -> PhotoRecord | None: ...
    def update_processed(
        self,
        photo_id: str,
        status: str,
        thumbnail_key: str | None,
        width: int | None,
        height: int | None,
        sha256: str | None,
        size_bytes: int | None,
        error_reason: str | None,
        processed_at: str | None,
    ) -> PhotoRecord | None: ...
    def delete(self, photo_id: str) -> None: ...


class PhotoService:
    """Coordinates image validation, storage (local or S3), and metadata persistence."""

    def __init__(
        self,
        settings: Settings,
        storage: LocalPhotoStorage | S3PhotoStorage,
        repository: PhotoRepositoryProtocol,
    ) -> None:
        self.settings = settings
        self.storage = storage
        self.repository = repository

    @staticmethod
    def _utc_now_iso() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def sanitize_original_name(raw_name: str | None) -> str:
        """Sanitize an uploaded filename for safe display and headers."""
        if not raw_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required.",
            )
        normalized = raw_name.replace("\\", "/")
        basename = normalized.rsplit("/", 1)[-1]
        cleaned = _CONTROL_CHARS_RE.sub("", basename).strip()
        cleaned = cleaned.replace("/", "").replace("\\", "")
        if not cleaned or cleaned in {".", ".."}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid filename.",
            )
        if len(cleaned) > 200:
            path = Path(cleaned)
            ext = path.suffix
            cleaned = f"{path.stem[: max(1, 200 - len(ext))]}{ext}"
        return cleaned

    def normalize_album(self, raw_album: str | None) -> str:
        """Validate or normalize the requested album name."""
        candidate = (raw_album or "Other").strip()
        for allowed in self.settings.allowed_albums:
            if candidate.lower() == allowed.lower():
                return allowed
        return "Other"

    @staticmethod
    def normalize_title(raw_title: str | None, original_name: str) -> str:
        """Build a clean display title defaulting to the filename stem."""
        cleaned = _CONTROL_CHARS_RE.sub("", (raw_title or "")).strip()
        if cleaned:
            return cleaned[:120]
        return Path(original_name).stem[:120] or "Untitled Photo"

    def _validate_filename_and_mime(
        self,
        raw_name: str | None,
        content_type: str | None,
    ) -> tuple[str, AllowedPhotoSpec]:
        original_name = self.sanitize_original_name(raw_name)
        ext = Path(original_name).suffix.lower()

        spec = self.settings.allowed_specs.get(ext)
        if spec is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported image format. Only JPG, PNG, and WEBP are allowed.",
            )

        raw_mime = (content_type or "").split(";", 1)[0].strip().lower()
        if raw_mime not in spec.accepted_mimes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="MIME type does not match an allowed JPG, PNG, or WEBP image.",
            )
        return original_name, spec

    def _resolve_urls(
        self, record: PhotoRecord
    ) -> tuple[str | None, str | None, str | None]:
        if isinstance(self.storage, S3PhotoStorage):
            expires = self.settings.presign_media_expires_seconds
            thumb_url = (
                self.storage.generate_presigned_get(
                    key=record.thumbnail_key,
                    expires_in=expires,
                    content_type="image/jpeg",
                )
                if record.thumbnail_key and record.status == "READY"
                else None
            )
            orig_url = (
                self.storage.generate_presigned_get(
                    key=record.s3_key,
                    expires_in=expires,
                    content_type=record.mime_type,
                )
                if record.status != "REJECTED"
                else None
            )
            dl_url = (
                self.storage.generate_presigned_get(
                    key=record.s3_key,
                    expires_in=expires,
                    download_filename=record.original_name,
                    content_type=record.mime_type,
                )
                if record.status != "REJECTED"
                else None
            )
            return thumb_url, orig_url, dl_url

        thumb_url = (
            f"/api/photos/{record.id}/media/thumbnail"
            if record.thumbnail_key and record.status == "READY"
            else None
        )
        orig_url = (
            f"/api/photos/{record.id}/media/original"
            if record.status != "REJECTED"
            else None
        )
        dl_url = (
            f"/api/photos/{record.id}/media/original?download=1"
            if record.status != "REJECTED"
            else None
        )
        return thumb_url, orig_url, dl_url

    def _to_schema(self, record: PhotoRecord) -> PhotoItem:
        thumb_url, orig_url, dl_url = self._resolve_urls(record)
        return PhotoItem(
            id=record.id,
            title=record.title,
            album=record.album,
            original_name=record.original_name,
            file_type=record.file_type,
            mime_type=record.mime_type,
            size_bytes=record.size_bytes,
            width=record.width,
            height=record.height,
            sha256=record.sha256,
            status=record.status,
            error_reason=record.error_reason,
            uploaded_at=record.uploaded_at,
            processed_at=record.processed_at,
            thumbnail_url=thumb_url,
            original_url=orig_url,
            download_url=dl_url,
        )

    async def upload_photo_local(
        self,
        upload_file: UploadFile,
        title: str | None,
        album: str | None,
        user: AuthenticatedUser,
    ) -> PhotoItem:
        """Validate image, generate thumbnail, save to disk, and store in SQLite."""
        if not isinstance(self.storage, LocalPhotoStorage):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Direct multipart upload is only enabled in local mode; use POST /api/photos/presign.",
            )

        original_name, spec = self._validate_filename_and_mime(
            upload_file.filename, upload_file.content_type
        )
        raw_bytes = await upload_file.read(self.settings.max_file_size_bytes + 1)
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image is empty.",
            )
        if len(raw_bytes) > self.settings.max_file_size_bytes:
            raise HTTPException(
                status_code=_HTTP_413_TOO_LARGE,
                detail="Image exceeds the 10 MB maximum upload size.",
            )

        try:
            processed = validate_and_process_image(
                raw_bytes, max_thumb_px=self.settings.thumbnail_max_px
            )
        except InvalidImageError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        photo_id = str(uuid.uuid4())
        orig_key = f"originals/{photo_id}{spec.canonical_extension}"
        thumb_key = f"thumbnails/{photo_id}.jpg"
        now_iso = self._utc_now_iso()

        self.storage.save_original(orig_key, raw_bytes)
        self.storage.save_thumbnail(thumb_key, processed.thumbnail_bytes)

        record = PhotoRecord(
            id=photo_id,
            owner_id=user.user_id,
            owner_email=user.email,
            title=self.normalize_title(title, original_name),
            album=self.normalize_album(album),
            original_name=original_name,
            s3_key=orig_key,
            thumbnail_key=thumb_key,
            file_type=spec.file_type,
            mime_type=spec.canonical_mime,
            size_bytes=len(raw_bytes),
            width=processed.width,
            height=processed.height,
            sha256=processed.sha256,
            status="READY",
            error_reason=None,
            uploaded_at=now_iso,
            processed_at=now_iso,
        )

        try:
            self.repository.create(record)
        except Exception:
            self.storage.delete_keys([orig_key, thumb_key])
            raise

        return self._to_schema(record)

    def create_presigned_upload(
        self,
        request: PresignUploadRequest,
        user: AuthenticatedUser,
    ) -> PresignUploadResponse:
        """Create a PROCESSING Firestore record and return a presigned AWS S3 PUT URL."""
        if not isinstance(self.storage, S3PhotoStorage):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Presigned uploads are only available in cloud mode.",
            )

        if request.size_bytes > self.settings.max_file_size_bytes:
            raise HTTPException(
                status_code=_HTTP_413_TOO_LARGE,
                detail="Image exceeds the 10 MB maximum upload size.",
            )

        original_name, spec = self._validate_filename_and_mime(
            request.filename, request.content_type
        )
        photo_id = str(uuid.uuid4())
        s3_key = f"originals/{photo_id}{spec.canonical_extension}"
        expires_in = self.settings.presign_upload_expires_seconds

        upload_url, upload_headers = self.storage.generate_presigned_put(
            key=s3_key,
            content_type=spec.canonical_mime,
            expires_in=expires_in,
        )

        record = PhotoRecord(
            id=photo_id,
            owner_id=user.user_id,
            owner_email=user.email,
            title=self.normalize_title(request.title, original_name),
            album=self.normalize_album(request.album),
            original_name=original_name,
            s3_key=s3_key,
            thumbnail_key=None,
            file_type=spec.file_type,
            mime_type=spec.canonical_mime,
            size_bytes=request.size_bytes,
            width=None,
            height=None,
            sha256=None,
            status="PROCESSING",
            error_reason=None,
            uploaded_at=self._utc_now_iso(),
            processed_at=None,
        )
        self.repository.create(record)

        return PresignUploadResponse(
            photo=self._to_schema(record),
            upload_url=upload_url,
            upload_headers=upload_headers,
            expires_in=expires_in,
        )

    def list_photos(
        self, user: AuthenticatedUser, album: str | None = None
    ) -> PhotoListResponse:
        """List photos belonging to the authenticated user."""
        records = self.repository.list_by_owner(user.user_id, album=album)
        items = [self._to_schema(record) for record in records]
        return PhotoListResponse(photos=items, total=len(items))

    def _get_owned_record(
        self, photo_id: str, user: AuthenticatedUser
    ) -> PhotoRecord:
        record = self.repository.get_by_id(photo_id)
        if record is None or record.owner_id != user.user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Photo not found.",
            )
        return record

    def get_local_media(
        self,
        photo_id: str,
        variant: str,
        user: AuthenticatedUser,
    ) -> tuple[Path, str, str]:
        """Resolve local original or thumbnail file path for serving."""
        if not isinstance(self.storage, LocalPhotoStorage):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Local media streaming is only available in local mode.",
            )
        record = self._get_owned_record(photo_id, user)
        if variant == "thumbnail":
            key = record.thumbnail_key
            mime = "image/jpeg"
        elif variant == "original":
            key = record.s3_key
            mime = record.mime_type
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Unknown media variant.",
            )

        path = self.storage.resolve_path(key or "")
        if path is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Media file not found on disk.",
            )
        return path, mime, record.original_name

    def apply_processed_webhook(self, payload: PhotoProcessedWebhook) -> PhotoItem:
        """Apply thumbnail & inspection metadata reported by the AWS S3 Lambda."""
        updated = self.repository.update_processed(
            photo_id=payload.photo_id,
            status=payload.status,
            thumbnail_key=payload.thumbnail_key,
            width=payload.width,
            height=payload.height,
            sha256=payload.sha256,
            size_bytes=payload.size_bytes,
            error_reason=payload.error_reason,
            processed_at=payload.processed_at or self._utc_now_iso(),
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Photo record not found.",
            )
        return self._to_schema(updated)

    def delete_photo(self, photo_id: str, user: AuthenticatedUser) -> None:
        """Delete a photo's S3/local objects and metadata record."""
        record = self._get_owned_record(photo_id, user)
        keys = [record.s3_key]
        if record.thumbnail_key:
            keys.append(record.thumbnail_key)
        self.storage.delete_keys(keys)
        self.repository.delete(photo_id)
