import logging
import re
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, ConfigDict, HttpUrl, field_validator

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


# A path from this computer, which is the commonest thing pasted into a box
# that asks for a link. Windows writes C:\..., and a share is \\server\...
LOCAL_PATH = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")


class UrlRequest(BaseModel):
    """Swagger fills the box from this example, so give it a working one."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"url": "https://en.wikipedia.org/wiki/Java"}}
    )

    # HttpUrl rejects a scheme we could not fetch before the handler runs.
    url: HttpUrl

    @field_validator("url", mode="before")
    @classmethod
    def tidy_link(cls, value: object) -> object:
        """Runs before HttpUrl, so what this returns is what gets validated."""
        if not isinstance(value, str):
            return value  # let HttpUrl report the real problem

        url = value.strip()
        if LOCAL_PATH.match(url) or url.lower().startswith("file://"):
            # Without this, HttpUrl reads C:\clips\talk.mp4 as the scheme "c"
            # and answers "URL scheme should be 'http' or 'https'", which does
            # not hint that the file needs uploading rather than linking.
            raise ValueError(
                "That is a file on your computer, not a link. Upload it with "
                "POST /api/sources/upload instead."
            )
        if url and "://" not in url:
            # example.com/notes.pdf is what a person types, and https is what
            # they mean. Rejecting it teaches nothing worth learning.
            #
            # Only when the host looks like one, though: a bare word is far
            # more likely to be Swagger's "string" placeholder than a machine
            # on the network, and turning that into https://string/ buys a
            # failed lookup in place of a clear answer.
            host = url.split("/", 1)[0]
            if "." in host:
                url = "https://" + url
        return url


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
