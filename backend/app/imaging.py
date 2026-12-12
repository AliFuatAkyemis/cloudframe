"""Shared Pillow image validation and thumbnail generation."""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

SUPPORTED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}


class InvalidImageError(Exception):
    """Raised when uploaded bytes are not a valid supported image."""


@dataclass(frozen=True)
class ProcessedImageResult:
    """Validated image metadata and generated JPEG thumbnail bytes."""

    width: int
    height: int
    sha256: str
    thumbnail_bytes: bytes
    detected_format: str


def validate_and_process_image(
    data: bytes,
    max_thumb_px: int = 480,
) -> ProcessedImageResult:
    """Validate image bytes with Pillow, normalize orientation, and build a JPEG thumbnail."""
    if not data:
        raise InvalidImageError("Uploaded image is empty.")

    from PIL import Image, ImageOps, UnidentifiedImageError

    sha256_hex = hashlib.sha256(data).hexdigest()

    try:
        with Image.open(io.BytesIO(data)) as raw_img:
            fmt = (raw_img.format or "").upper()
            if fmt not in SUPPORTED_PIL_FORMATS:
                raise InvalidImageError(f"Unsupported image format: {fmt or 'unknown'}")

            raw_img.load()
            normalized = ImageOps.exif_transpose(raw_img)
            width, height = normalized.size

            thumb = normalized.copy()
            if thumb.mode in {"RGBA", "LA", "P"}:
                background = Image.new("RGB", thumb.size, (255, 255, 255))
                alpha_source = thumb.convert("RGBA")
                background.paste(alpha_source, mask=alpha_source.split()[-1])
                thumb = background
            elif thumb.mode != "RGB":
                thumb = thumb.convert("RGB")

            thumb.thumbnail((max_thumb_px, max_thumb_px), Image.Resampling.LANCZOS)
            out_buf = io.BytesIO()
            thumb.save(out_buf, format="JPEG", quality=82, optimize=True)

            return ProcessedImageResult(
                width=width,
                height=height,
                sha256=sha256_hex,
                thumbnail_bytes=out_buf.getvalue(),
                detected_format=fmt,
            )
    except InvalidImageError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File contents are not a valid JPG, PNG, or WEBP image.") from exc
