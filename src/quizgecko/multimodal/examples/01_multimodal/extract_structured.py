"""Read a PDF's text locally, then ask a model for a title, notes and key terms.

    python src/quizgecko/multimodal/examples/01_multimodal/extract_structured.py
    python src/quizgecko/multimodal/examples/01_multimodal/extract_structured.py my.pdf
"""

import sys
from pathlib import Path

from quizgecko.multimodal.document import extract_pdf_text
from quizgecko.multimodal.structured import extract_structured, to_extracted_content

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_PDF = REPO_ROOT / "sample_data" / "pdfs" / "kubernetes-basics.pdf"


def main() -> int:
    """Print the structured extraction of the PDF named on the command line."""
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = str(SAMPLE_PDF)
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled sample document: {path}\n")

    # Reading the text layer is free and local; only the extraction costs money.
    document = extract_pdf_text(path)
    if not document.text.strip():
        raise ValueError(
            f"{Path(path).name} has no text layer, so pypdf found nothing. "
            "It is probably a scan: use read_scanned_pdf.py, which runs OCR."
        )

    extraction = extract_structured(document.text)
    # extract_structured returns the model's answer; the bridge adds the facts
    # that code knows, such as the source type and where the text came from.
    result = to_extracted_content(extraction, "pdf", document.metadata)

    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, FileNotFoundError) as error:
        # Expected, user-fixable problems: show the message, not a traceback.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
