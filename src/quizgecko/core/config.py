from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The .env lives next to the package root (src/.env), so it is found no matter
# which directory the commands are run from.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Runtime configuration, read from src/.env.

    Every model is an NVIDIA Nemotron served through OpenRouter.
    """

    model_config = SettingsConfigDict(
        # A .env in the current working directory wins over the packaged one.
        env_file=(ENV_FILE, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openrouter_api_key: str

    # Text generation: questions, answers, explanations.
    openrouter_text_model: str | None = None
    # Vision: images, scanned pages, video frames.
    openrouter_vision_model: str | None = None
    # Audio: transcription and spoken-input questions.
    openrouter_audio_model: str | None = None
    # Video: frames and speech on one timeline. Native mode needs a model
    # whose input_modalities include "video".
    openrouter_video_model: str | None = None
    # Embeddings: turns a chunk into the vector Qdrant searches on.
    openrouter_embedding_model: str | None = None

    # Qdrant, the vector store. docker-compose.yaml publishes it here, so this
    # default works with "docker compose up -d" and no .env entry at all.
    qdrant_url: str = "http://localhost:6333"
    # Empty for a local container, which needs no key. Qdrant Cloud needs one.
    # vector_store.py turns "" into None, which is what the client expects.
    qdrant_api_key: str | None = None
    # A local Qdrant answers in milliseconds; a hosted one is a round trip over
    # the internet, and a cold cluster can take seconds just to accept the
    # first connection. The client's own default is 5 seconds, which a bulk
    # upsert of one file's chunks will pass.
    qdrant_timeout_seconds: int = 60

    # Postgres. The defaults match docker-compose.yaml, so "docker compose
    # up -d" works with no .env entry at all.
    database_url: str = "postgresql://quizgecko:quizgecko@localhost:5432/quizgecko"

    # MinIO, the object store the uploaded files themselves live in. Qdrant
    # holds the vectors; this holds the bytes they were extracted from.
    #
    # These defaults must stay equal to the fallbacks in docker-compose.yaml:
    # compose interpolates from a .env beside itself, which this project does
    # not have, so an unqualified "docker compose up -d" gives the container
    # those fallbacks while the app reads src/.env. Start the stack with
    #   docker compose --env-file src/.env up -d
    # to make src/.env the one source of truth for both sides.
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "quizgecko"
    s3_secret_key: str = "quizgecko-secret"
    s3_bucket: str = "quizgecko"
    # Empty for MinIO, which ignores regions. boto3 wants None, not "", so
    # callers pass `settings.s3_region or None`.
    s3_region: str = ""

    # --- uploads ----------------------------------------------------------
    # The size cap the upload endpoint enforces. A long lecture video is far
    # over this; cut a short clip, or ingest it with the example scripts,
    # which read from disk and never go through the API.
    max_upload_mb: int = 35
    # How many sources one workspace may hold. Every artifact is generated
    # from all of them at once, so this also bounds what one request costs.
    max_sources_per_workspace: int = 20
    # Attachments are only stored, never read by a model, so a workspace may
    # hold more of them than it may hold sources.
    max_attachments_per_workspace: int = 50

    # --- chat -------------------------------------------------------------
    # The longest question /api/chat accepts. ChatRequest reads this at import
    # time to build its Field, so a change needs a server restart. It bounds
    # the question only, not the retrieved context: the chunks the retriever
    # adds to the prompt are far larger than the question itself.
    max_question_chars: int = 2000

    # --- web ---------------------------------------------------------------
    # Tavily reads an ordinary page for POST /api/sources/url. Empty turns that
    # half of the endpoint off with a 503; links that point straight at a file
    # are downloaded instead and keep working without a key.
    tavily_api_key: str | None = None

    # --- chat memory -------------------------------------------------------
    # Redis holds the recent turns of each workspace's chat, so a follow-up
    # like "explain that" can be rewritten into a question that stands alone.
    # It is a cache, not the record: the exchange is always written to
    # Postgres as well, and chat still answers when Redis is down.
    redis_url: str = "redis://localhost:6379/0"
    # Chat memory is optional: when Redis does not answer in time the exchange
    # is read from Postgres instead. That makes a short timeout tempting, but
    # too short a one silently drops the memory on every slow round trip, so
    # it is long enough for a hosted Redis and still short enough that a dead
    # one does not hold a request open.
    redis_timeout_seconds: int = 5
    # How many question-and-answer pairs are kept. Each one is sent with the
    # next question, so this is paid for on every turn.
    chat_memory_turns: int = 5
    # How long a quiet chat is remembered for.
    chat_memory_minutes: int = 60

    # --- tracing -----------------------------------------------------------
    # Langfuse records what was sent to a model and what came back. Both keys
    # empty turns it off: tracing_config then answers with an empty config and
    # the call runs untraced, so nothing here is needed to use the app.
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    # The hosted EU region. Point this at a container to keep traces local.
    langfuse_base_url: str = "https://cloud.langfuse.com"
    # How much of one page is kept. A page is not billed per character, but the
    # chunks cut from it are embedded, and a huge page would dominate a
    # workspace's retrieval.
    max_web_chars: int = 200_000


settings = Settings()
