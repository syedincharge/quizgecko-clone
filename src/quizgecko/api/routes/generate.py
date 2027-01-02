import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, ConfigDict, Field, field_validator

from quizgecko.agents.graph import ArtifactType, run_workflow
from quizgecko.api.artifacts import load_material
from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.db import queries
from quizgecko.core.tracing import tracing_config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/generate", tags=["Generate (LangGraph)"])


# The artifact is read back from /api/mind-map but is stored as "mind_map",
# so both spellings reach this endpoint. The hyphen is not a mistake worth a
# 422: accept what the URL taught the caller to write, and store one spelling.
TYPE_ALIASES = {
    "mind-map": "mind_map",
    "mindmap": "mind_map",
    "mind map": "mind_map",
    "quizzes": "quiz",
}


class GenerateRequest(BaseModel):
    # Swagger fills an example from the schema, and for a plain typed string
    # it writes the word "string" instead of picking an enum value. Pressing
    # Execute on that body then fails on artifact_types.0, which looks like
    # the endpoint refusing a correct request. A body-level example is what
    # the Try-it-out box pre-fills, so it pre-fills something that works.
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "artifact_types": ["quiz", "mind_map"],
                "difficulty": "intermediate",
                "question_count": 10,
            }
        }
    )

    artifact_types: list[ArtifactType] = Field(
        min_length=1, examples=[["quiz", "mind_map"]]
    )
    # quiz options, ignored by the mind map
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    question_count: int = Field(default=10, ge=1, le=20)

    @field_validator("artifact_types", mode="before")
    @classmethod
    def accept_both_spellings(cls, value: object) -> object:
        """Runs before the Literal check, so the alias is what gets validated."""
        if not isinstance(value, list):
            return value  # let the Literal check report the real problem
        names = []
        for name in value:
            if isinstance(name, str):
                tidy = name.strip().lower()
                name = TYPE_ALIASES.get(tidy, tidy)
            names.append(name)
        return names


class Outcome(BaseModel):
    """One artifact's ID, or why there is none."""

    artifact_id: UUID | None = None
    error: str | None = None


class GenerateResponse(BaseModel):
    results: dict[str, Outcome]


class RejectedBody(BaseModel):
    """What a 422 really looks like, so /docs stops promising FastAPI's shape.

    FastAPI documents 422 as a list of error objects, which is what it would
    answer on its own. main.py handles RequestValidationError and answers one
    sentence naming the fields instead, so the documented schema was wrong.
    """

    detail: str = Field(examples=["artifact_types.0: Input should be 'quiz' or 'mind_map'"])


@router.post(
    "",
    response_model_exclude_none=True,
    responses={422: {"model": RejectedBody, "description": "The body was rejected"}},
)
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
        config=tracing_config("generate", str(workspace["id"]))
        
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
