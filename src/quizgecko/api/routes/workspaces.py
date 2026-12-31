import logging
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints

from quizgecko.api.artifacts import find_blueprint
from quizgecko.api.dependencies import get_current_workspace
from quizgecko.core.security import hash_token, new_token
from quizgecko.db import queries

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/workspaces", tags=["Workspaces"])

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class WorkspaceRequest(BaseModel):
    name: Name = "My Workspace"


class WorkspaceResponse(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class NewWorkspaceResponse(WorkspaceResponse):
    access_token: str  # shown only now: the server keeps just its hash


class WorkspaceDetails(WorkspaceResponse):
    suggested_questions: list[str]


@router.post("", status_code=201)
def create_workspace(request: WorkspaceRequest) -> NewWorkspaceResponse:
    token = new_token()
    workspace = queries.insert_workspace(uuid4(), request.name, hash_token(token))
    logger.info(
        "Created workspace %s; only the token's hash is stored", workspace["id"]
    )
    return {**workspace, "access_token": token}


@router.get("/current")
def get_workspace(
    workspace: dict = Depends(get_current_workspace),
) -> WorkspaceDetails:
    blueprint = find_blueprint(workspace["id"])
    topics = blueprint.topics[:4] if blueprint else []
    questions = [f"Explain {topic.name}." for topic in topics]
    return {**workspace, "suggested_questions": questions}


@router.patch("/current")
def rename_workspace(
    request: WorkspaceRequest, workspace: dict = Depends(get_current_workspace)
) -> WorkspaceResponse:
    logger.info("Renaming the workspace to %r", request.name)
    return queries.rename_workspace(workspace["id"], request.name)
