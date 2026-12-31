import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, Field

from quizgecko.agents.graph import ArtifactType, run_workflow
from quizgecko.api.artifacts import load_material
from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.db import queries

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/generate", tags=["Generate (LangGraph)"])


class GenerateRequest(BaseModel):
    artifact_types: list[ArtifactType] = Field(min_length=1)
    # quiz options, ignored by the mind map
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    question_count: int = Field(default=10, ge=1, le=20)


class Outcome(BaseModel):
    """One artifact's ID, or why there is none."""

    artifact_id: UUID | None = None
    error: str | None = None


class GenerateResponse(BaseModel):
    results: dict[str, Outcome]


@router.post("", response_model_exclude_none=True)
def generate(
    request: GenerateRequest,
    workspace: dict = Depends(get_current_workspace),
    store: QdrantVectorStore = Depends(get_store),
) -> GenerateResponse:
    # load_material reads the chunks to build the blueprint and raises 400 if
    # the workspace is empty. Both are handed to the graph so that research
    # repeats neither the Qdrant scroll nor the outlining call.
    chunks, blueprint = load_material(workspace["id"], store)
    logger.info("Starting the graph for: %s", ", ".join(request.artifact_types))
    results = run_workflow(
        str(workspace["id"]),
        request.artifact_types,
        request.model_dump(exclude={"artifact_types"}),
        store=store,
        blueprint=blueprint,
        chunks=chunks,
    )

    outcomes = {}
    for name, result in results.items():
        if result.artifact is None:
            outcomes[name] = Outcome(error=result.error)
            continue
        title = getattr(result.artifact, "title", blueprint.title)
        saved = queries.save_artifact(
            workspace["id"], name, title, result.artifact.model_dump()
        )
        outcomes[name] = Outcome(artifact_id=saved["id"])
        logger.info("Saved the %s to PostgreSQL", name)
    return GenerateResponse(results=outcomes)
