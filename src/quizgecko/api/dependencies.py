import logging

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langchain_qdrant import QdrantVectorStore

from quizgecko.core.security import hash_token
from quizgecko.db import queries
from quizgecko.rag.vector_store import get_vector_store

logger = logging.getLogger(__name__)

bearer = HTTPBearer(auto_error=False)  # adds the Authorize button to /docs


def get_current_workspace(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    """The workspace that the request's token opens. The client sends no ID."""
    if credentials is None:
        logger.info("Refused: no access token")
        raise HTTPException(401, "Missing workspace access token")

    workspace = queries.find_workspace(hash_token(credentials.credentials))
    if workspace is None:
        logger.info("Refused: the token matches no workspace")
        raise HTTPException(401, "Invalid workspace access token")
    logger.info("Token accepted: workspace %s", workspace["id"])
    return workspace


def get_store() -> QdrantVectorStore:
    return get_vector_store()
