"""Read an invoice PDF into typed fields.

    python src/quizgecko/multimodal/examples/01_multimodal/read_invoice.py
    python src/quizgecko/multimodal/examples/01_multimodal/read_invoice.py my_invoice.pdf
"""

import sys
from pathlib import Path

from quizgecko.multimodal.invoice import read_invoice

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_PDF = REPO_ROOT / "sample_data" / "pdfs" / "invoice_test.pdf"


def main() -> int:
    """Print an invoice as a table, then every field."""
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = str(SAMPLE_PDF)
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled sample invoice: {path}\n")

    # A model reads the page, so the logo and the table layout are not lost.
    # Pass engine=None for the free pypdf path, which cannot see the logo.
    invoice = read_invoice(path)

    print(invoice)

    print("\n--- every field ---")
    for name, value in invoice.model_dump().items():
        print(f"{name}: {value}")

    # The invoice should say sub total - discount + tax = grand total.
    if not invoice.totals_add_up:
        print("\nWarning: the totals on this invoice do not add up.")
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
