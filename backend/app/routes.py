"""FastAPI route definitions for CloudFrame."""

from typing import Callable

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from .auth import AuthenticatedUser
from .config import Settings
from .schemas import (
    HealthResponse,
    PhotoItem,
    PhotoListResponse,
    PresignUploadRequest,
    PresignUploadResponse,
)
from .service import PhotoService


def create_router(
    service: PhotoService,
    settings: Settings,
    get_current_user: Callable[..., AuthenticatedUser],
) -> APIRouter:
    """Build the API router bound to PhotoService and Entra JWT authentication."""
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

    return router
