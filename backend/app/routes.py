"""FastAPI route definitions for CloudFrame."""

from typing import Callable

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse

from .auth import AuthenticatedUser, verify_webhook_signature
from .config import Settings
from .schemas import (
    HealthResponse,
    PhotoItem,
    PhotoListResponse,
    PhotoProcessedWebhook,
    PresignUploadRequest,
    PresignUploadResponse,
)
from .secrets import SecretManagerProvider
from .service import PhotoService


def create_router(
    service: PhotoService,
    settings: Settings,
    secret_provider: SecretManagerProvider,
    get_current_user: Callable[..., AuthenticatedUser],
) -> APIRouter:
    """Build the API router bound to PhotoService, auth, and webhook verification."""
    router = APIRouter(prefix="/api")

    @router.get("/health", response_model=HealthResponse)
    def health_check() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="cloudframe",
            mode=settings.mode,
            auth_enabled=settings.auth_enabled,
        )

    @router.get("/photos", response_model=PhotoListResponse)
    def list_photos(
        album: str | None = Query(default=None),
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> PhotoListResponse:
        return service.list_photos(user, album=album)

    @router.post(
        "/photos",
        response_model=PhotoItem,
        status_code=status.HTTP_201_CREATED,
    )
    async def upload_photo_local(
        file: UploadFile = File(...),
        title: str = Form(default=""),
        album: str = Form(default="Other"),
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> PhotoItem:
        return await service.upload_photo_local(file, title=title, album=album, user=user)

    @router.post(
        "/photos/presign",
        response_model=PresignUploadResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def presign_photo_upload(
        payload: PresignUploadRequest,
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> PresignUploadResponse:
        return service.create_presigned_upload(payload, user)

    @router.get("/photos/{photo_id}/media/{variant}")
    def get_local_media(
        photo_id: str,
        variant: str,
        download: bool = Query(default=False),
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> FileResponse:
        path, mime_type, original_name = service.get_local_media(
            photo_id, variant, user
        )
        if download:
            return FileResponse(
                path=path,
                media_type=mime_type,
                filename=original_name,
            )
        return FileResponse(path=path, media_type=mime_type)

    @router.delete(
        "/photos/{photo_id}",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    def delete_photo(
        photo_id: str,
        user: AuthenticatedUser = Depends(get_current_user),
    ) -> Response:
        service.delete_photo(photo_id, user)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post("/internal/photo-processed", response_model=PhotoItem)
    async def photo_processed_webhook(
        request: Request,
        x_cloudframe_signature: str | None = Header(default=None),
    ) -> PhotoItem:
        raw_body = await request.body()
        secrets = secret_provider.get_secrets()
        if not verify_webhook_signature(
            raw_body, x_cloudframe_signature, secrets.webhook_secret
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid webhook signature.",
            )

        payload = PhotoProcessedWebhook.model_validate_json(raw_body)
        return service.apply_processed_webhook(payload)

    return router
