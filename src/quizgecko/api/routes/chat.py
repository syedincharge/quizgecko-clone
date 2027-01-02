import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends
from langchain_qdrant import QdrantVectorStore
from pydantic import BaseModel, Field

from quizgecko.api.dependencies import get_current_workspace, get_store
from quizgecko.core.config import settings
from quizgecko.core.tracing import tracing_config
from quizgecko.db import queries
from quizgecko.rag.answer import RAGAnswer, SourceReference, answer_question
from quizgecko.rag.memory import load_history, remember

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
    """A follow-up is read in the light of the recent turns of this chat."""
    workspace_id = str(workspace["id"])
    logger.info("Question received (%d characters)", len(request.question))

    history = load_history(workspace_id)
    if not history:
        # Memory expired or Redis is down: the screen still shows the chat,
        # so "it" must mean what the user can see there.
        history = queries.recent_messages(
            workspace["id"], 2 * settings.chat_memory_turns
        )

    result = answer_question(
        request.question,
        workspace_id,
        store=store,
        history=history,
        config=tracing_config("chat", workspace_id),
    )

    sources = [source.model_dump() for source in result.sources]
    queries.save_exchange(workspace["id"], request.question, result.answer, sources)
    # The citations stay in Postgres; the cache keeps only what the next
    # question needs to be understood.
    remember(workspace_id, request.question, result.answer)
    logger.info("Question and answer saved to the chat history")
    return result


@router.get("/history")
def history(workspace: dict = Depends(get_current_workspace)) -> ChatHistory:
    return {"messages": queries.list_messages(workspace["id"])}
