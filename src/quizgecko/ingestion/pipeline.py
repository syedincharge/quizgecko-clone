import logging
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel

from quizgecko.ingestion.chunker import chunk_content

from quizgecko.multimodal.extractor import read_file
from quizgecko.rag.vector_store import get_vector_store, replace_source

from quizgecko.multimodal.structured import ExtractedContent

# Scripts use one workspace. The application gives each user their own later
DEFAULT_WORKSPACE = "demo"

logger = logging.getLogger(__name__)

class IngestResult(BaseModel):
    source_id: str
    filename: str
    chunk_count: int


def ingest_file(
    path: str | Path,
    workspace_id: str = DEFAULT_WORKSPACE,
    source_id: str | None = None,
    store: QdrantVectorStore | None = None,
) -> IngestResult:
    """Index one file. Indexing the same file again replaces it."""
    path = Path(path)
    # Connect first: if Qdrant is not running, fail before paying for extraction.
    store = store or get_vector_store()
    source_id = source_id or str(uuid5(NAMESPACE_URL, f"{workspace_id}/{path.name}"))
    
    logger.info("Reading %s", path.name)


    content = read_file(path)
    count = index_content(content, workspace_id, source_id, store)
    
    return IngestResult(
        source_id=source_id, filename=path.name, chunk_count=(count))
    
            
def index_content(
    content: ExtractedContent,
    workspace_id: str,
    source_id: str,
    store: QdrantVectorStore,
) -> int:
    """"Chunk and embed text that has been read, from a file or a web page."""
    logger.info("Read %s characters of %s", len(content.content), content.source_type)
    content.metadata.update(source_id=source_id, workspace_id=workspace_id)
    chunks = chunk_content(content)

    replace_source(store, chunks, workspace_id, source_id)
    return len(chunks)

    
