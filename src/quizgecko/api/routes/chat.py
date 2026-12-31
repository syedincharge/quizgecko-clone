import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, Field

from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.core.config import settings
from quizgecko.db import queries
from quizgecko.rag.answer import RAGAnswer, SourceReference, answer_question

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["Chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=settings.max_question_chars)


class Message(BaseModel):
    id: UUID
    role: str
    content: str
    sources: list[SourceReference]
    created_at: datetime


class ChatHistory(BaseModel):
    messages: list[Message]


@router.post("")
def ask(
    request: ChatRequest,
    workspace: dict = Depends(get_current_workspace),
    store: QdrantVectorStore = Depends(get_store),
) -> RAGAnswer:
    """Each question is answered on its own; the history is only for reading."""
    logger.info("Question received (%d characters)", len(request.question))
    result = answer_question(request.question, str(workspace["id"]), store=store)
    sources = [source.model_dump() for source in result.sources]
    queries.save_exchange(workspace["id"], request.question, result.answer, sources)
    logger.info("Question and answer saved to the chat history")
    return result


@router.get("/history")
def history(workspace: dict = Depends(get_current_workspace)) -> ChatHistory:
    return {"messages": queries.list_messages(workspace["id"])}
