"""Read the workspace's mind map. It is created by POST /api/generate."""

from fastapi import APIRouter, Depends

from quizgecko.api.artifacts import ArtifactResponse, get_or_404
from quizgecko.api.dependencies import get_current_workspace

router = APIRouter(prefix="/api/mind-map", tags=["Mind map"])


@router.get("")
def get_mind_map(workspace: dict = Depends(get_current_workspace)) -> ArtifactResponse:
    return get_or_404(workspace["id"], "mind_map")
