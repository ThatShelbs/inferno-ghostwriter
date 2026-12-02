"""Sources a post is about: check one before writing, and attach a screenshot."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

from inferno_ghostwriter.api.deps import ServicesDep
from inferno_ghostwriter.api.schemas import SourceFileOut, SourceIn, SourcePreviewOut
from inferno_ghostwriter.sources.image import MAX_UPLOAD_BYTES, save_upload
from inferno_ghostwriter.sources.service import preview_source
from inferno_ghostwriter.sources.types import SourceError

router = APIRouter(prefix="/api")


@router.post("/sources/preview", response_model=SourcePreviewOut)
async def preview(body: SourceIn, services: ServicesDep) -> SourcePreviewOut:
    """What reading this source would take in (files read, files skipped and why), with no model call."""
    try:
        return SourcePreviewOut(**await preview_source(body.model_dump(), services.source_context))
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/source-files", response_model=SourceFileOut, status_code=201)
async def upload_screenshot(file: Annotated[UploadFile, File()], services: ServicesDep) -> SourceFileOut:
    """Keep a screenshot until the post that uses it exists; send the returned ``file_id`` as an image source."""
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        file_id, width, height = save_upload(services.storage, data)
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc
    return SourceFileOut(file_id=file_id, width=width, height=height)
