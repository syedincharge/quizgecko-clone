"""Explain an image with a vision model.

Run it with a path or URL, or with nothing to use the bundled sample:

    python src/quizgecko/multimodal/examples/01_multimodal/explain_image.py
    python src/quizgecko/multimodal/examples/01_multimodal/explain_image.py my.png
"""

import sys
from pathlib import Path

from quizgecko.multimodal.image import image_file_to_data_url, understand_image

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_IMAGE = REPO_ROOT / "sample_data" / "images" / "intersection-roads.jpg"
SAMPLE_URL = "https://upload.wikimedia.org/wikipedia/commons/b/be/Kubernetes.png"

PROMPT = "Explain this diagram in simple terms. Don't miss out any little detail."


def main() -> int:
    """Print an explanation of the image named on the command line."""
    if len(sys.argv) > 1:
        image = sys.argv[1]
    else:
        # Prefer the bundled diagram; fall back to the web sample if it is gone.
        image = str(SAMPLE_IMAGE) if SAMPLE_IMAGE.is_file() else SAMPLE_URL
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled sample image: {image}\n")

    # Match the full scheme: a local file called "http_notes.png" is not a URL.
    if not image.startswith(("http://", "https://")):
        image = image_file_to_data_url(image)  # a local file is sent as Base64

    print(understand_image(image, PROMPT))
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
