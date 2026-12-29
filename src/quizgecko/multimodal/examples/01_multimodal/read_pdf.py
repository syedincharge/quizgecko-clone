"""Read a PDF (or docx, pptx, txt, md) into study notes with OCR and a model.

    python src/quizgecko/multimodal/examples/01_multimodal/read_pdf.py
    python src/quizgecko/multimodal/examples/01_multimodal/read_pdf.py my.pdf
"""

import sys
from pathlib import Path

from quizgecko.multimodal.document import read_document

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_PDF = REPO_ROOT / "sample_data" / "pdfs" / "kubernetes-basics.pdf"


def main() -> int:
    """Print the notes read out of the document named on the command line."""
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = str(SAMPLE_PDF)
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled sample document: {path}\n")

    document = read_document(path)
    print(document)  # ExtractedContent.__str__ shows the filename and the text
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
