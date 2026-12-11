"""Pydantic request and response schemas for the CloudFrame REST API."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str
    service: str
    mode: str
    auth_enabled: bool


class PhotoItem(BaseModel):
    """Public gallery item returned to the browser."""

    id: str
    title: str
    album: str
    original_name: str
    file_type: str
    mime_type: str
    size_bytes: int
    width: int | None = None
    height: int | None = None
    sha256: str | None = None
    status: str = "READY"
    error_reason: str | None = None
    uploaded_at: str
    processed_at: str | None = None
    thumbnail_url: str | None = None
    original_url: str | None = None
    download_url: str | None = None


class PhotoListResponse(BaseModel):
    """Gallery list response containing photos and total count."""

    photos: list[PhotoItem]
    total: int


class PresignUploadRequest(BaseModel):
    """Metadata sent before obtaining a presigned AWS S3 PUT URL."""

    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(..., min_length=1, max_length=128)
    size_bytes: int = Field(..., ge=1)
    title: str = Field(default="", max_length=120)
    album: str = Field(default="Other", max_length=40)


class PresignUploadResponse(BaseModel):
    """Presigned upload instructions and initial PROCESSING photo record."""

    photo: PhotoItem
    upload_url: str
    upload_headers: dict[str, str]
    expires_in: int


class PhotoProcessedWebhook(BaseModel):
    """Signed internal callback payload sent by AWS Lambda after S3 processing."""

    photo_id: str = Field(..., min_length=1)
    status: str = Field(..., pattern="^(READY|REJECTED)$")
    thumbnail_key: str | None = None
    width: int | None = None
    height: int | None = None
    sha256: str | None = None
    size_bytes: int | None = None
    error_reason: str | None = None
    processed_at: str | None = None
