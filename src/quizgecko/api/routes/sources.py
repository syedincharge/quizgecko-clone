import logging
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, ConfigDict, HttpUrl

from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.api.uploads import (
    SOURCE_TYPES,
    add_source,
    add_web_source,
    source_id_for,
)
from quizgecko.core.config import settings
from quizgecko.db import queries
from quizgecko.multimodal.web import download_file, file_suffix, read_url

# A rejected key or a spent allowance is this server's problem, not the
# caller's, so they are answered as 503 with the reason named. Without this
# the catch-all turns both into 502 "a service failed", which sends whoever
# set the key looking in the wrong place.
from tavily.errors import (
    InvalidAPIKeyError,
    MissingAPIKeyError,
    UsageLimitExceededError,
)



logger = logging.getLogger(__name__)


router = APIRouter(prefix="/api/sources", tags=["Sources"])


class SourceResponse(BaseModel):
    id: UUID
    filename: str
    source_type: str
    created_at: datetime


class UrlRequest(BaseModel):
    """Swagger fills the box from this example, so give it a working one."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"url": "https://en.wikipedia.org/wiki/Java"}}
    )

    # HttpUrl rejects a scheme we could not fetch before the handler runs.
    url: HttpUrl


def check_source_limit(workspace_id: UUID, name: str) -> None:
    """Adding the same name again replaces it, so only a new one counts."""
    is_new = (
        queries.find_source(source_id_for(workspace_id, name), workspace_id) is None
    )
    count = len(queries.list_sources(workspace_id))
    if is_new and count >= settings.max_sources_per_workspace:
        raise HTTPException(409, "This workspace has reached its limit of sources")


@router.post("/url", status_code=201)
def add_url(
    request: UrlRequest,
    workspace: dict = Depends(get_current_workspace),
    store: QdrantVectorStore = Depends(get_store),
) -> SourceResponse:
    """Index one web address: a page, or the file it points at. Paid.

    A link ending in a type we can read is downloaded and read as that type,
    so a .mp4 becomes video and a .pdf becomes a document, exactly as an
    upload would. Anything else is read as a page, which needs a Tavily key.
    """
    url = str(request.url)
    if len(url) > 500:
        raise HTTPException(400, "The link is too long")

    suffix = file_suffix(url)
    if suffix in SOURCE_TYPES:
        # The readers all work from a path, so the bytes have to land on disk
        # before any of them can be used. download_file enforces the upload cap.
        with tempfile.TemporaryDirectory() as folder:
            path = download_file(url, Path(folder))
            logger.info("Read %s from the web as %s", path.name, SOURCE_TYPES[suffix])
            check_source_limit(workspace["id"], path.name)
            return add_source(workspace["id"], path, store)

    if not settings.tavily_api_key:
        # 503, not 400: the request was fine, this half of the endpoint is off.
        raise HTTPException(503, "Reading web pages is off: TAVILY_API_KEY is not set")
    check_source_limit(workspace["id"], url)
    try:
        # Once only: each call is a paid extraction.
        page = read_url(url)
    except (InvalidAPIKeyError, MissingAPIKeyError) as error:
        raise HTTPException(503, "Tavily rejected TAVILY_API_KEY") from error
    except UsageLimitExceededError as error:
        raise HTTPException(503, "The Tavily allowance is used up") from error
    return add_web_source(workspace["id"], page, store)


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

    check_source_limit(workspace["id"], filename)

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
