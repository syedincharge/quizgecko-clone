import logging
from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel

from quizgecko.db import queries
from quizgecko.generation.blueprint import LearningBlueprint, generate_blueprint
from quizgecko.rag.retriever import get_workspace_chunks

logger = logging.getLogger(__name__)


class ArtifactResponse(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    content: dict


def find_blueprint(workspace_id: UUID) -> LearningBlueprint | None:
    saved = queries.find_artifact(workspace_id, "learning_blueprint")
    if saved is None:
        return None
    return LearningBlueprint.model_validate(saved["content"])


def load_material(
    workspace_id: UUID, store: QdrantVectorStore
) -> tuple[list[Document], LearningBlueprint]:
    """The workspace's chunks and its blueprint, built the first time it is needed."""
    chunks = get_workspace_chunks(str(workspace_id), store)
    if not chunks:
        raise HTTPException(400, "This workspace has no material. Upload a file first.")

    logger.info("Loaded %d chunks from Qdrant", len(chunks))

    blueprint = find_blueprint(workspace_id)
    if blueprint is None:
        logger.info("No saved blueprint: asking the model to outline the material")
        blueprint = generate_blueprint(chunks)
        queries.save_artifact(
            workspace_id, "learning_blueprint", blueprint.title, blueprint.model_dump()
        )
    logger.info("Blueprint ready: %d topics", len(blueprint.topics))
    return chunks, blueprint


def get_or_404(workspace_id: UUID, artifact_type: str) -> dict:
    artifact = queries.find_artifact(workspace_id, artifact_type)
    if artifact is None:
        raise HTTPException(404, "Not generated yet: use POST /api/generate")
    return artifact
