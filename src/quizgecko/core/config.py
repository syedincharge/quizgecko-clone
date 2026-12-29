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
    qdrant_api_key: str = ""


settings = Settings()
