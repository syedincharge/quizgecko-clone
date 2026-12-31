import logging
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel

from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.api.uploads import SOURCE_TYPES, add_source, source_id_for
from quizgecko.core.config import settings
from quizgecko.db import queries

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sources", tags=["Sources"])


class SourceResponse(BaseModel):
    id: UUID
    filename: str
    source_type: str
    created_at: datetime


@router.post("/upload", status_code=201)
def upload_source(
    file: UploadFile,
    workspace: dict = Depends(get_current_workspace),
    store: QdrantVectorStore = Depends(get_store),
) -> SourceResponse:
    """Index one file. Paid. The same file name replaces the earlier file."""
    # Keep only the last part of the name: a client's filename is never a path.
    filename = Path((file.filename or "").replace("\\", "/")).name
    if Path(filename).suffix.lower() not in SOURCE_TYPES:
        allowed = ", ".join(sorted(SOURCE_TYPES))
        # 415, not 400: the request was well formed, the media type is the
        # problem. A UI can show this list straight from the response.
        raise HTTPException(415, f"Unsupported file type. Use one of: {allowed}")
    if len(filename.encode()) > 200:
        raise HTTPException(400, "The file name is too long")

    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is over {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "The file is empty")

    is_new = (
        queries.find_source(source_id_for(workspace["id"], filename), workspace["id"])
        is None
    )
    if (
        is_new
        and len(queries.list_sources(workspace["id"]))
        >= settings.max_sources_per_workspace
    ):
        raise HTTPException(409, "This workspace has reached its limit of sources")

    logger.info("Received %s (%d bytes)", filename, len(data))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / filename
        path.write_bytes(data)
        return add_source(workspace["id"], path, store)


@router.get("")
def list_sources(
    workspace: dict = Depends(get_current_workspace),
) -> list[SourceResponse]:
    return queries.list_sources(workspace["id"])
