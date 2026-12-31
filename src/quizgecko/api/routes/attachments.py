"""Files the workspace keeps as they are.

Nothing here reads the file. No model is called, no text is extracted and
nothing reaches Qdrant, so any type is allowed and an upload costs nothing
but the storage it uses. Use /api/sources/upload for learning material, which
is read, chunked and indexed, and so accepts only the types a reader handles.
"""

import logging
import tempfile
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel

from quizgecko import storage
from quizgecko.api.dependencies import get_current_workspace
from quizgecko.core.config import settings
from quizgecko.db import queries

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/attachments", tags=["Attachments"])

# What an upload is called when the client sends no type of its own.
DEFAULT_CONTENT_TYPE = "application/octet-stream"

# The link a download returns is valid for this long.
LINK_SECONDS = 300


class AttachmentResponse(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


class DownloadResponse(BaseModel):
    url: str
    expires_in: int


def attachment_id_for(workspace_id: UUID, filename: str) -> UUID:
    """The same name in the same workspace is the same attachment."""
    return uuid5(NAMESPACE_URL, f"attachment/{workspace_id}/{filename}")


def safe_name(raw: str | None) -> str:
    """Keep only the last part: a client's file name is never a path."""
    name = Path((raw or "").replace("\\", "/")).name
    if not name or name in {".", ".."}:
        raise HTTPException(400, "The file has no usable name")
    if len(name.encode()) > 200:
        raise HTTPException(400, "The file name is too long")
    return name


@router.post("", status_code=201)
def upload_attachment(
    file: UploadFile,
    workspace: dict = Depends(get_current_workspace),
) -> AttachmentResponse:
    """Store one file of any type. Free: nothing is read or indexed.

    Uploading the same file name again replaces the stored copy.
    """
    filename = safe_name(file.filename)

    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is over {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "The file is empty")

    attachment_id = attachment_id_for(workspace["id"], filename)
    is_new = queries.find_attachment(attachment_id, workspace["id"]) is None
    if is_new and queries.count_attachments(workspace["id"]) >= (
        settings.max_attachments_per_workspace
    ):
        raise HTTPException(409, "This workspace has reached its limit of attachments")

    # Same shape as a source's key, under its own prefix so the two cannot
    # collide and a workspace's files can be removed in one sweep.
    key = (
        f"{workspace['id']}/attachments/{attachment_id}/"
        f"{Path(filename).stem}-{attachment_id.hex[:6]}{Path(filename).suffix.lower()}"
    )

    # save_file uploads from a path, so the bytes go to a temporary file that
    # the context manager removes whether the upload works or not.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / filename
        path.write_bytes(data)
        storage.save_file(key, path)
    logger.info("Stored attachment %s (%d bytes)", filename, len(data))

    try:
        return queries.save_attachment(
            attachment_id,
            workspace["id"],
            filename,
            file.content_type or DEFAULT_CONTENT_TYPE,
            len(data),
            key,
        )
    except Exception:
        # The row is what makes the file findable. Without it the object is
        # unreachable, so a failed new upload must not leave one behind.
        if is_new:
            storage.delete_file(key)
        raise


@router.get("")
def list_attachments(
    workspace: dict = Depends(get_current_workspace),
) -> list[AttachmentResponse]:
    return queries.list_attachments(workspace["id"])


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: UUID,
    workspace: dict = Depends(get_current_workspace),
) -> DownloadResponse:
    """A short-lived signed link to the stored file."""
    attachment = queries.find_attachment(attachment_id, workspace["id"])
    if attachment is None:
        raise HTTPException(404, "No such attachment in this workspace")
    return DownloadResponse(
        url=storage.download_url(
            attachment["storage_key"], attachment["filename"], LINK_SECONDS
        ),
        expires_in=LINK_SECONDS,
    )


@router.delete("/{attachment_id}", status_code=204)
def delete_attachment(
    attachment_id: UUID,
    workspace: dict = Depends(get_current_workspace),
) -> None:
    """Remove the file and its record."""
    removed = queries.delete_attachment(attachment_id, workspace["id"])
    if removed is None:
        raise HTTPException(404, "No such attachment in this workspace")
    # The row is gone, so the object is already unreachable; deleting it after
    # means a failure here leaves no dangling record, only a stray object.
    storage.delete_file(removed["storage_key"])
    logger.info("Deleted attachment %s", removed["filename"])
