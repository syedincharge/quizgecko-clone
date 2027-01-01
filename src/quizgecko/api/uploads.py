import logging
import tempfile
from collections.abc import Callable
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from langchain_qdrant import QdrantVectorStore

from quizgecko import storage
from quizgecko.db import queries
from quizgecko.ingestion.pipeline import index_content, ingest_file
from quizgecko.multimodal.audio import AUDIO_EXTENSIONS
from quizgecko.multimodal.document import DOCUMENT_TYPES
from quizgecko.multimodal.image import IMAGE_TYPES
from quizgecko.multimodal.video import VIDEO_TYPES
from quizgecko.rag.vector_store import delete_vectors

from quizgecko.multimodal.structured import ExtractedContent

logger = logging.getLogger(__name__)

# extension -> source type. This is the list the API accepts, and it must
# agree with extractor.read_file(): a type here that read_file rejects fails
# after the upload has been accepted, which is the worst place to find out.
#
# Order matters where sets overlap. AUDIO_EXTENSIONS and VIDEO_TYPES both
# claim ".webm", and audio must win, because read_file() hands a .webm to the
# audio reader: calling it "video" here would record a source type the file
# was never read as.
SOURCE_TYPES = {
    **{suffix: kind for suffix, (kind, _) in DOCUMENT_TYPES.items()},
    **{suffix: "image" for suffix in IMAGE_TYPES},
    **{suffix: "video" for suffix in VIDEO_TYPES},
    **{suffix: "audio" for suffix in AUDIO_EXTENSIONS},
}


def source_type_for(filename: str) -> str:
    """The source type for this file name, or ValueError naming what is allowed.

    The route checks this too, but the check lives here so that every caller
    gets the same answer: looking the suffix up directly raises KeyError,
    which reaches a client as an unexplained 500.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in SOURCE_TYPES:
        allowed = ", ".join(sorted(SOURCE_TYPES))
        raise ValueError(f"Cannot read a {suffix or 'file with no extension'}. Use one of: {allowed}")
    return SOURCE_TYPES[suffix]


def source_id_for(workspace_id: UUID, filename: str) -> UUID:
    """The same file name in the same workspace is the same source."""
    return uuid5(NAMESPACE_URL, f"{workspace_id}/{filename}")


def add_source(workspace_id: UUID, path: Path, store: QdrantVectorStore) -> dict:
    """Index and save the file at `path`. A failed new upload leaves nothing behind."""
    # Raises ValueError before anything is written if the type is not one we
    # can read. main.py turns that into a 400 with this message.
    source_type = source_type_for(path.name)
    source_id = source_id_for(workspace_id, path.name)
    return _save(
        workspace_id,
        source_id,
        name=path.name,
        source_type=source_type,
        path=path,
        # The file's own name plus a few characters of its source ID. They look
        # random but stay the same, so uploading the file again overwrites the
        # stored copy instead of leaving two.
        stored_name=f"{path.stem}-{source_id.hex[:6]}{path.suffix.lower()}",
        index=lambda: ingest_file(path, str(workspace_id), str(source_id), store),
        store=store,
    )


def add_web_source(
    workspace_id: UUID, page: ExtractedContent, store: QdrantVectorStore
) -> dict:
    """Index a web page, and keep the text that was extracted from it.

    Only for a page read as text. A link that points at a file is downloaded
    by the route and goes through add_source, so that a video from the web is
    stored as the video and read by the video reader.
    """
    url = page.metadata["filename"]
    source_id = source_id_for(workspace_id, url)
    # There is no file to keep, so the extracted text is what gets stored: a
    # URL can change or go away, and the material a quiz cites should not.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "page.md"
        path.write_text(page.content, encoding="utf-8")
        return _save(
            workspace_id,
            source_id,
            name=url,
            source_type="web",
            path=path,
            stored_name=f"page-{source_id.hex[:6]}.md",
            index=lambda: index_content(
                page, str(workspace_id), str(source_id), store
            ),
            store=store,
        )


def _save(
    workspace_id: UUID,
    source_id: UUID,
    *,
    name: str,
    source_type: str,
    path: Path,
    stored_name: str,
    index: Callable[[], object],
    store: QdrantVectorStore,
) -> dict:
    """The steps a file and a web page share. A failed new one leaves nothing."""
    prefix = f"{workspace_id}/{source_id}/"
    key = prefix + stored_name
    is_new = queries.find_source(source_id, workspace_id) is None

    try:
        index()
        storage.save_file(key, path)
        logger.info("Original saved to file storage")
        source = queries.save_source(
            source_id,
            workspace_id,
            name,
            source_type,
            key,
        )
    except Exception:
        logger.warning("Adding %s failed", name)
        if is_new:  # a failed re-upload keeps the earlier version
            delete_vectors(store.client, str(workspace_id), str(source_id))
            storage.delete_files(prefix)
        raise

    logger.info("Source recorded in PostgreSQL")
    queries.delete_blueprint(workspace_id)
    logger.info("Old blueprint cleared, because the material changed")
    return source
