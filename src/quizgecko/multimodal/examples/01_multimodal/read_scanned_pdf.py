"""Read a scanned PDF with OCR and a model.

    python src/quizgecko/multimodal/examples/01_multimodal/read_scanned_pdf.py
    python src/quizgecko/multimodal/examples/01_multimodal/read_scanned_pdf.py my.pdf
    python src/quizgecko/multimodal/examples/01_multimodal/read_scanned_pdf.py my.pdf cloudflare-ai
"""

import sys
from pathlib import Path

from quizgecko.multimodal.document import read_pdf_with_model

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_PDF = REPO_ROOT / "sample_data" / "pdfs" / "kubernetes-scanned.pdf"

ENGINES = ("mistral-ocr", "cloudflare-ai", "native")


def main() -> int:
    """Print the text a model reads out of a scanned PDF."""
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = str(SAMPLE_PDF)
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled scanned sample: {path}\n")

    # How the PDF is turned into text. Type a second argument to change it:
    #   mistral-ocr    reads the pixels, for scans (paid per page)
    #   cloudflare-ai  embedded text to Markdown (free, finds nothing on a scan)
    #   native         the model reads the file itself (charged as input tokens)
    engine = sys.argv[2] if len(sys.argv) > 2 else "mistral-ocr"
    if engine not in ENGINES:
        raise ValueError(f"Unknown engine: {engine}. Choose one of {', '.join(ENGINES)}.")

    # Unlike extract_pdf_text() in read_pdf.py, this calls a paid model.
    # It needs OPENROUTER_VISION_MODEL in your .env.
    print(read_pdf_with_model(path, engine=engine))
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
