import logging
import re

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from quizgecko.core.config import settings
from quizgecko.core.llm import require_model

logger = logging.getLogger(__name__)

# The payload keys the filters match on. Qdrant can filter without an index,
# but then every search scans; these are the two fields every query uses.
WORKSPACE_KEY = "metadata.workspace_id"
SOURCE_KEY = "metadata.source_id"


def get_embeddings() -> OpenAIEmbeddings:
    model = require_model(
        settings.openrouter_embedding_model, "OPENROUTER_EMBEDDING_MODEL"
    )
    return OpenAIEmbeddings(
        model=model,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        check_embedding_ctx_length=False,
    )


def get_vector_store(
    client: QdrantClient | None = None, embeddings: Embeddings | None = None
) -> QdrantVectorStore:
    """Connect to Qdrant and create the collection the first time."""
    client = client or QdrantClient(
        url=settings.qdrant_url, api_key=settings.qdrant_api_key or None
    )
    embeddings = embeddings or get_embeddings()
    name = _collection_name(embeddings)

    try:
        exists = client.collection_exists(name)
    except ResponseHandlingException as error:
        # Nothing answered on the port. This one really is "start the server".
        raise RuntimeError(
            f"Cannot reach Qdrant at {settings.qdrant_url}. "
            "Start it with: docker compose up -d"
        ) from error
    except UnexpectedResponse as error:
        # Qdrant answered and refused. Saying "start it" here would send
        # someone to restart a server that is already running: a wrong API
        # key and a wrong URL path both land in this branch.
        raise RuntimeError(
            f"Qdrant at {settings.qdrant_url} refused the request: {error}. "
            "Check QDRANT_API_KEY and QDRANT_URL."
        ) from error

    if not exists:
        # Ask the model for one vector to learn how long its vectors are.
        size = len(embeddings.embed_query("vector size check"))
        client.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=size, distance=models.Distance.COSINE
            ),
        )
        logger.info("Created collection %s with %d-dimensional vectors", name, size)

    _ensure_indexes(client, name)
    return QdrantVectorStore(client=client, collection_name=name, embedding=embeddings)


def _ensure_indexes(client: QdrantClient, name: str) -> None:
    """Index the fields the filters match on. Safe to call every time."""
    for key in (WORKSPACE_KEY, SOURCE_KEY):
        try:
            client.create_payload_index(
                name, field_name=key, field_schema=models.PayloadSchemaType.KEYWORD
            )
        except UnexpectedResponse:
            # Already indexed. Qdrant has no "create if absent", and an
            # existing index is the normal case after the first run.
            logger.debug("Payload index on %s already exists", key)


def _collection_name(embeddings: Embeddings) -> str:
    model = getattr(embeddings, "model", "test")
    return "quizgecko_" + re.sub(r"[^a-zA-Z0-9]+", "_", model)


def workspace_filter(workspace_id: str, source_id: str | None = None) -> models.Filter:
    """Match only one workspace's chunks, optionally only one source in it."""
    conditions = [_equals(WORKSPACE_KEY, workspace_id)]
    if source_id:
        conditions.append(_equals(SOURCE_KEY, source_id))
    return models.Filter(must=conditions)


def _equals(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def replace_source(
    store: QdrantVectorStore, chunks: list[Document], workspace_id: str, source_id: str
) -> int:
    """Save a source's chunks and remove any left over from an earlier version.

    Returns how many points this source has afterwards, read back from the
    server, so the caller can report what is really stored rather than how
    many chunks it hoped to store.
    """
    if not chunks:
        # Without this the delete below wipes the source. must_not with an
        # empty has_id excludes nothing, so the filter matches every point
        # this source already has: a file that read as empty would silently
        # destroy the good chunks from the run before it.
        raise ValueError(
            f"No chunks to save for {source_id}. Refusing to replace what is "
            "already stored with nothing."
        )

    ids = [chunk.id for chunk in chunks]
    # Add first: if embedding fails, the old version is still there.
    store.add_documents(chunks, ids=ids)

    stale = workspace_filter(workspace_id, source_id)
    stale.must_not = [models.HasIdCondition(has_id=ids)]

    # wait=True so the count below sees the delete, not the state before it.
    store.client.delete(
        store.collection_name,
        points_selector=models.FilterSelector(filter=stale),
        wait=True,
    )

    stored = store.client.count(
        store.collection_name,
        count_filter=workspace_filter(workspace_id, source_id),
        exact=True,
    ).count
    if stored != len(chunks):
        # Not fatal, but never let a mismatch pass unmentioned: this is the
        # difference between "saved" and "thought it saved".
        logger.warning(
            "%s: sent %d chunks but %d are stored", source_id, len(chunks), stored
        )
    return stored
