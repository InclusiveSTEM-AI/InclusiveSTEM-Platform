
"""Mathematical OCR API for uploaded STEM equation images."""
from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..deps import current_user
from ..providers import math_ocr as math_ocr_provider
from ..providers.base import ProviderUnavailable

router = APIRouter(prefix="/api", tags=["mathematical-ocr"])
MAX_IMAGE = 8 * 1024 * 1024


@router.post("/math-ocr/recognize")
async def recognize_math(
    image: UploadFile = File(...),
    user=Depends(current_user),
):
    """Recognize and mathematically analyse an uploaded PNG expression."""
    if image.content_type not in ("image/png", "image/jpeg", "image/jpg", "application/octet-stream"):
        raise HTTPException(415, "Please upload a PNG or JPEG image.")

    data = await image.read(MAX_IMAGE + 1)

    if not data:
        raise HTTPException(422, "The uploaded image is empty.")

    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "Image exceeds the 8 MB upload limit.")

    try:
        with Image.open(BytesIO(data)) as img:
            if img.format not in ("PNG", "JPEG"):
                raise HTTPException(415, "Only PNG and JPEG images are supported.")

            if img.width < 1 or img.height < 1 or img.width * img.height > 20_000_000:
                raise HTTPException(422, "Image dimensions are invalid or too large.")

            img.load()

            if img.format == "JPEG":
                converted = img.convert("RGB")
                output = BytesIO()
                converted.save(output, format="PNG")
                data = output.getvalue()

    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(422, "The uploaded file is not a valid PNG or JPEG image.")

    try:
        return math_ocr_provider.recognize(data)
    except ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

