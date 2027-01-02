import logging
import re
from urllib.parse import urlparse

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models

from quizgecko.core.config import settings
from quizgecko.core.llm import require_model

logger = logging.getLogger(__name__)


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
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
        timeout=settings.qdrant_timeout_seconds,
    )
    embeddings = embeddings or get_embeddings()
    name = _collection_name(embeddings)

    try:
        exists = client.collection_exists(name)
    except Exception as error:
        # "Start the container" is wrong advice for a hosted cluster, where
        # the cause is almost always the key or the address.
        fix = (
            "Check QDRANT_URL and QDRANT_API_KEY."
            if _is_remote(settings.qdrant_url)
            else "Start it with: docker compose up -d"
        )
        raise RuntimeError(f"Cannot reach Qdrant at {settings.qdrant_url}. {fix}") from error

    if not exists:
        # Ask the model for one vector to learn how long its vectors are.
        size = len(embeddings.embed_query("vector size check"))
        client.create_collection(
            name,
            vectors_config=models.VectorParams(
                size=size, distance=models.Distance.COSINE
            ),
        )

    _ensure_indexes(client, name)
    return QdrantVectorStore(client=client, collection_name=name, embedding=embeddings)


# Every filter we build matches on these two keys.
FILTERED_KEYS = ("metadata.workspace_id", "metadata.source_id")


def _ensure_indexes(client: QdrantClient, name: str) -> None:
    """Index the keys our filters match on, which Qdrant requires.

    A filtered delete against an unindexed key is refused outright:
    "Index required but not found". replace_source deletes after it has added,
    so without this an upload into a new collection writes its chunks and then
    fails, leaving points behind that no source row points at.

    Called on every connection, not only when the collection is created: a
    collection made before this existed has no indexes either, and creating
    one that is already there is accepted and does nothing.
    """
    for key in FILTERED_KEYS:
        try:
            client.create_payload_index(
                name, field_name=key, field_schema=models.PayloadSchemaType.KEYWORD
            )
        except Exception as error:  # noqa: BLE001 - see below
            # Qdrant answers 409 when the index is already there, and several
            # versions answer 200. Either is fine. Anything else is worth
            # knowing about, but not worth refusing to serve over: the index
            # may well exist and only the creation call be unhappy.
            logger.debug("Index on %s not created: %s", key, error)


def _is_remote(url: str) -> bool:
    """Whether this address is someone else's machine rather than ours."""
    host = (urlparse(url).hostname or "").lower()
    return host not in ("localhost", "127.0.0.1", "::1", "host.docker.internal")


def _collection_name(embeddings: Embeddings) -> str:
    model = getattr(embeddings, "model", "test")
    return "quizgecko_" + re.sub(r"[^a-zA-Z0-9]+", "_", model)


def workspace_filter(workspace_id: str, source_id: str | None = None) -> models.Filter:
    """Match only one workspace's chunks, optionally only one source in it."""
    conditions = [_equals("metadata.workspace_id", workspace_id)]
    if source_id:
        conditions.append(_equals("metadata.source_id", source_id))
    return models.Filter(must=conditions)


def _equals(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def delete_vectors(client: QdrantClient, workspace_id: str, source_id: str) -> None:
    """Delete one source's chunks from every collection of ours."""
    selector = models.FilterSelector(filter=workspace_filter(workspace_id, source_id))
    for collection in client.get_collections().collections:
        # There is one collection per embedding model that has been used.
        if collection.name.startswith("quizgecko_"):
            client.delete(collection.name, points_selector=selector)


def replace_source(
    store: QdrantVectorStore, chunks: list[Document], workspace_id: str, source_id: str
) -> None:
    """Save a source's chunks and remove any left over from an earlier version."""
    if not chunks:
        # The delete below keeps every id this call added. With no ids to keep,
        # HasIdCondition excludes nothing and the filter matches the source's
        # whole history, so an extraction that returned no text would erase the
        # version that is already indexed. Refuse instead of replacing it.
        raise ValueError(
            f"Source {source_id} produced no chunks, so there is nothing to "
            "index. The existing version has been left alone."
        )

    ids = [chunk.id for chunk in chunks]
    # Add first: if embedding fails, the old version is still there.
    store.add_documents(chunks, ids=ids)

    stale = workspace_filter(workspace_id, source_id)
    stale.must_not = [models.HasIdCondition(has_id=ids)]

    store.client.delete(
        store.collection_name, points_selector=models.FilterSelector(filter=stale)
    )
