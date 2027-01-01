from typing import Literal

from langchain_core.exceptions import OutputParserException
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from quizgecko.core.llm import get_structured_model

SourceType = Literal["pdf", "image", "audio", "video", "text", "docx", "pptx", "web"]

EXTRACTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Extract information from the learning material. "
            "Use only what the material says.",
        ),
        ("human", "{text}"),
    ]
)


class ModelExtraction(BaseModel):
    """What we ask the model to fill in."""

    # Strict JSON schemas require that no extra fields are allowed.
    model_config = ConfigDict(extra="forbid")

    title: str = Field(description="A short title for the material")
    content: str = Field(description="The main information, in clear prose")
    key_terms: list[str] = Field(description="Important terms from the material")


class ExtractedContent(BaseModel):
    """The result. Code, not the model, sets source_type and metadata."""

    source_type: SourceType
    title: str
    content: str
    metadata: dict = Field(default_factory=dict)

    def __str__(self) -> str:
        """What print(content) shows."""
        # Every field is optional: metadata is free-form, so never index it blindly.
        filename = self.metadata.get("filename", self.title)
        method = self.metadata.get("extraction_method", "unknown")
        return f"\n--- {filename} ({method}) ---\n{self.content}"


def extract_structured(text: str) -> ModelExtraction:
    """Ask a model for a title, the main points and the key terms of some text."""
    if not text.strip():
        raise ValueError("There is no text to extract from.")

    # The answer comes back as a validated ModelExtraction object, not as text.
    chain = EXTRACTION_PROMPT | get_structured_model(ModelExtraction)
    try:
        return chain.invoke({"text": text})
    except (OutputParserException, ValidationError) as error:
        raise RuntimeError(
            f"The model's answer did not match the schema: {error}"
        ) from error


def to_extracted_content(
    extraction: ModelExtraction,
    source_type: SourceType,
    metadata: dict | None = None,
) -> ExtractedContent:
    """Turn a model's answer into a result, keeping the key terms in metadata."""
    return ExtractedContent(
        source_type=source_type,
        title=extraction.title,
        content=extraction.content,
        metadata={"key_terms": extraction.key_terms, **(metadata or {})},
    )
