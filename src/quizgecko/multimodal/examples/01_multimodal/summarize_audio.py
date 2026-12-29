"""Transcribe an audio file, then summarize it with a text model.

    python src/quizgecko/multimodal/examples/01_multimodal/summarize_audio.py
    python src/quizgecko/multimodal/examples/01_multimodal/summarize_audio.py my.mp3
"""

import sys
from pathlib import Path

from quizgecko.multimodal.audio import summarize_audio

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_AUDIO = REPO_ROOT / "sample_data" / "audio" / "kubernetes-intro.mp3"


def main() -> int:
    """Print a short summary of the audio file named on the command line."""
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        path = str(SAMPLE_AUDIO)
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Summarizing bundled sample audio: {path}\n")

    # This transcribes first, so it costs a transcription plus a text model call.
    print(summarize_audio(path))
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
