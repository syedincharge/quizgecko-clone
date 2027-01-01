import logging
import time
from contextlib import asynccontextmanager

import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from langchain_core.exceptions import OutputParserException

from quizgecko.api.routes import (
    attachments,
    chat,
    generate,
    quizzes,
    mind_maps,
    sources,
    workspaces,
)
from quizgecko.db.connection import create_tables
from quizgecko.generation.quiz import InvalidArtifactError

# Show our own INFO messages; other libraries stay at warnings only.
logging.basicConfig(
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s", datefmt="%H:%M:%S"
)
logging.getLogger("quizgecko").setLevel(logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Runs once when the server starts, before the first request."""
    create_tables()
    logger.info("Database tables are ready")
    yield


app = FastAPI(title="QuizGecko", lifespan=lifespan)


for module in (workspaces, sources, attachments, chat, generate, quizzes, mind_maps):
    app.include_router(module.router)


@app.middleware("http")
async def log_request(request: Request, call_next):
    """Mark where each request starts and ends in the log."""
    start = time.perf_counter()
    logger.info("--> %s %s", request.method, request.url.path)
    response = await call_next(request)
    seconds = time.perf_counter() - start
    logger.info("<-- %s in %.2fs", response.status_code, seconds)
    return response


@app.get("/api/health", tags=["Health"])
def health() -> dict[str, str]:
    """The API is running. This does not check the databases."""
    return {"status": "ok"}

# --- errors: a clear message for the client, the details in the server log ------


def error_response(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message})


@app.exception_handler(RequestValidationError)
def bad_request_body(request: Request, error: RequestValidationError) -> JSONResponse:
    """Say which field was wrong, in the log as well as the answer.

    FastAPI answers 422 on its own and logs nothing, so a rejected body shows
    up in the log as a bare "422" with no reason. The dependencies are solved
    before the body is reported on, so the request can also have spent twenty
    seconds reaching Qdrant first: without this, that looks like the
    generation failing rather than the request never being accepted.
    """
    problems = []
    rejected = []
    for item in error.errors():
        # loc is ("body", "artifact_types", 0); the leading "body" is noise.
        field = ".".join(str(part) for part in item["loc"][1:]) or "body"
        # A validator of ours raises ValueError, and pydantic prefixes the
        # message with "Value error, ". The sentence reads better without it.
        message = item["msg"].removeprefix("Value error, ")
        problems.append(f"{field}: {message}")
        # The message alone says a value was wrong but never which, so a
        # rejected body cannot be reproduced from the log. Keep the value too,
        # shortened: a body can hold a whole document.
        value = repr(item.get("input"))
        rejected.append(f"{field}={value[:120]}")

    logger.warning(
        "Rejected the request body -- %s -- sent: %s",
        "; ".join(problems),
        "; ".join(rejected),
    )
    return error_response(422, "; ".join(problems))


# Both are kinds of ValueError, so they need handlers of their own.
@app.exception_handler(InvalidArtifactError)
@app.exception_handler(OutputParserException)
def bad_model_answer(request: Request, error: Exception) -> JSONResponse:
    logger.warning("Unusable model answer: %s", error)
    return error_response(502, "The model's answer was not usable. Try again.")


@app.exception_handler(ValueError)
def bad_input(request: Request, error: ValueError) -> JSONResponse:
    """The readers and generators raise ValueError with a message for the user."""
    return error_response(400, str(error))


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(BotoCoreError)
@app.exception_handler(ClientError)
def storage_down(request: Request, error: Exception) -> JSONResponse:
    logger.error("Database or storage error: %s", error)
    return error_response(503, "The database or file storage is not available.")


@app.exception_handler(Exception)
def unexpected(request: Request, error: Exception) -> JSONResponse:
    """Model providers and Qdrant fail in many ways. The server logs the trace."""
    return error_response(502, "A service the app depends on failed. Try again.")
