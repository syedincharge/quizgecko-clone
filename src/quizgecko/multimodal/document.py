import base64
from pathlib import Path
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from quizgecko.core.config import settings
from quizgecko.core.llm import TEXT_OUTPUT, get_chat_model, require_model
from quizgecko.multimodal.structured import ExtractedContent

# How OpenRouter turns a PDF into text is not perfect. It can miss text, misread
# it, or get the order wrong.
# "mistral-ocr"    reads the pixels, for scanned pages ($2 per 1,000 pages)
# "cloudflare-ai"  converts embedded text to Markdown (free, not for scans)
# "native"         the model reads the file itself (charged as input tokens)
PDFEngine = Literal["mistral-ocr", "cloudflare-ai", "native"]

# . extension. -> (source type, media type)
DOCUMENT_TYPES = {
    ".pdf": ("pdf", "application/pdf"),
    ".docx": (
        "docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".pptx": (
        "pptx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
    ".txt": ("text", "text/plain"),
    ".md": ("text", "text/markdown"),
    ".markdown": ("text", "text/markdown"),
}

READ_PROMPT = (
    "Extract the content of this document as plain study notes.\n"
    "- Write out the text faithfully, keeping its headings and tables.\n"
    "- If it has a diagram or figure, state what it shows as plain facts, "
    "for example 'The Service routes traffic to the Pods.'\n"
    "- Write only the content, with no introduction or commentary. "
    "Never write phrases like 'The image shows', 'This diagram', "
    "'the parts connect' or 'the figure illustrates'. "
    "Do not describe colors, layout or style. "
    "If the document has no pictures, do not mention pictures.\n"
    "- Do not add information that is not in the document."
)

# One human message with two parts: the instruction and the file.
DOCUMENT_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "human",
            [
                {"type": "text", "text": "{prompt}"},
                {
                    "type": "file",
                    "base64": "{file_base64}",
                    "mime_type": "{mime_type}",
                    "filename": "{filename}",
                },
            ],
        )
    ]
)


class PdfPage(BaseModel):
    """One page of a PDF's text layer."""

    page_number: int = Field(description="The page number, counting from 1")
    text: str = Field(description="The text layer of this page")


class PdfDocument(BaseModel):
    """A PDF read locally by pypdf, page by page."""

    pages: list[PdfPage]
    metadata: dict = Field(default_factory=dict)

    @property
    def text(self) -> str:
        """Every page's text, in order, separated by a blank line."""
        return "\n\n".join(page.text for page in self.pages)


def _document_parts(path: Path) -> tuple[str, str, bytes]:
    """Check the file and return its (source type, media type, bytes)."""
    if path.suffix.lower() not in DOCUMENT_TYPES:
        supported = ", ".join(sorted(DOCUMENT_TYPES))
        raise ValueError(
            f"Unsupported document type: {path.suffix or path.name}. "
            f"Supported: {supported}"
        )
    if not path.is_file():
        raise FileNotFoundError(f"No such document: {path}")

    source_type, mime_type = DOCUMENT_TYPES[path.suffix.lower()]
    data = path.read_bytes()
    if not data:
        raise ValueError(f"Document is empty: {path.name}")
    return source_type, mime_type, data


def extract_pdf_text(path: str | Path) -> PdfDocument:
    """Read a PDF's text layer with pypdf. Free, local, no model call.

    It sees only the text layer: a scanned page comes back empty, and logos and
    table columns are lost. Use read_pdf_with_model() when those matter.
    """
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Not a PDF: {path.suffix or path.name}")
    if not path.is_file():
        raise FileNotFoundError(f"No such document: {path}")

    try:
        reader = PdfReader(path)
        pages = [
            PdfPage(page_number=number, text=page.extract_text() or "")
            for number, page in enumerate(reader.pages, start=1)
        ]
    except PyPdfError as error:
        raise ValueError(f"Could not read {path.name}: {error}") from error

    return PdfDocument(
        pages=pages,
        metadata={
            "filename": path.name,
            "extraction_method": "pypdf",
            "page_count": len(pages),
        },
    )


def read_pdf_with_model(
    path: str | Path,
    prompt: str = READ_PROMPT,
    engine: PDFEngine = "native",
) -> str:
    """Read a document with a model, and OCR when the engine does it. Paid.

    Unlike extract_pdf_text() this sees the page, so logos and table layout
    survive. `engine` picks who turns the file into text.
    """
    path = Path(path)
    _, mime_type, data = _document_parts(path)
    model = require_model(settings.openrouter_vision_model, "OPENROUTER_VISION_MODEL")

    llm = get_chat_model(
        model,
        plugins=[{"id": "file-parser", "pdf": {"engine": engine}}],
    )
    reply = (DOCUMENT_PROMPT | llm).invoke(
        {
            "prompt": prompt,
            "file_base64": base64.b64encode(data).decode("ascii"),
            "mime_type": mime_type,
            "filename": path.name,
        }
    )

    # A model's answer has a length limit: never index half a document.
    if reply.response_metadata.get("finish_reason") == "length":
        raise ValueError(
            f"Document is too long for the model to read in one pass: {path.name}. "
            "Split it into pages and index each page separately."
        )

    return TEXT_OUTPUT.invoke(reply)


# def read_document(
#     path: str | Path, engine: PDFEngine = "mistral-ocr"
# ) -> ExtractedContent:
#     """Read a document into study notes with OCR and a model. Paid."""
#     path = Path(path)
#     source_type, _, _ = _document_parts(path)
#     text = read_pdf_with_model(path, prompt=READ_PROMPT, engine=engine)
#     return ExtractedContent(
#         source_type=source_type,
#         title=path.stem,
#         content=text,
#         metadata={"filename": path.name, "extraction_method": f"llm:{engine}"},
#     )


def read_document(path: str | Path) -> ExtractedContent:
    """Read a document with OCR and a model. Paid."""
    path = Path(path)
    if path.suffix.lower() not in DOCUMENT_TYPES:
        raise ValueError(f"Unsupported document type: {path.suffix or path.name}")
    source_type, mime_type = DOCUMENT_TYPES[path.suffix.lower()]
    data = path.read_bytes()
    if not data:
        raise ValueError(f"{path.name} is empty.")
    model = require_model(settings.openrouter_vision_model, "OPENROUTER_VISION_MODEL")

    llm = get_chat_model(
        model, plugins=[{"id": "file-parser", "pdf": {"engine": "mistral-ocr"}}]
    )

    reply = (DOCUMENT_PROMPT | llm).invoke(
        {
            "prompt": READ_PROMPT,
            "file_base64": base64.b64encode(data).decode("ascii"),
            "mime_type": mime_type,
            "filename": path.name,
        }
    )
    # A model's answer has a length limit: never index half a document.
    if reply.response_metadata.get("finish_reason") == "length":
        raise ValueError(f"{path.name} is too long to read at once. Split it.")

    text = TEXT_OUTPUT.invoke(reply)
    return ExtractedContent(
        source_type=source_type,
        title=path.stem,
        content=text,
        metadata={"filename": path.name, "extraction_method": "llm"},
    )
