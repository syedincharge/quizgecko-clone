"""Transcribe a video's speech. Frames are not sent, so there is no vision cost.

    # free: show the clip's length and what transcribing it would involve
    python src/quizgecko/multimodal/examples/01_multimodal/transcribe_video.py --plan

    # paid: pull out the audio track and transcribe it
    python src/quizgecko/multimodal/examples/01_multimodal/transcribe_video.py
    python src/quizgecko/multimodal/examples/01_multimodal/transcribe_video.py my.mp4

A long recording is split into parts and each one is a separate paid request,
so this is billed per minute of audio. --plan says how many parts before you
pay. Use --yes to skip the confirmation on a clip over 10 minutes.
"""

import re
import sys
from pathlib import Path

from quizgecko.multimodal.audio import MAX_AUDIO_BYTES, PART_BYTES
from quizgecko.multimodal.video import (
    AUDIO_SAMPLE_RATE,
    FfmpegMissingError,
    estimate_audio_bytes,
    format_duration,
    probe_video,
    transcribe_video,
)

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_VIDEO = REPO_ROOT / "sample_data" / "video" / "Day_8_part_2.mp4"

# Over this, ask before spending: roughly where a transcription stops being
# small change.
CONFIRM_OVER_SECONDS = 600


def describe(path: Path) -> tuple[float, int]:
    """Print what transcribing this clip involves. Returns (seconds, parts)."""
    info = probe_video(path)
    # Both from video.py, so this estimate tracks how extract_audio() really
    # encodes the sound instead of guessing at it.
    audio_bytes = estimate_audio_bytes(info.duration)
    parts = max(1, -(-audio_bytes // PART_BYTES))  # ceiling division

    print(f"{path.name}")
    print(f"  video file: {path.stat().st_size / (1024**3):.2f} GB")
    print(f"  length:     {format_duration(info.duration)}")
    print(f"  audio:      {'yes' if info.has_audio else 'NO AUDIO TRACK'}")
    print(
        f"  extracted:  ~{audio_bytes / (1024**2):.0f} MB as mono "
        f"{AUDIO_SAMPLE_RATE // 1000} kHz MP3"
    )
    if audio_bytes > MAX_AUDIO_BYTES:
        print(
            f"  sent as ~{parts} parts of {PART_BYTES // (1024**2)} MB, "
            "each a separate paid request"
        )
    else:
        print("  sent as 1 request")
    return info.duration, parts


def main() -> int:
    """Print the transcript of the video named on the command line."""
    args = sys.argv[1:]
    plan_only = "--plan" in args
    assume_yes = "--yes" in args
    positional = [a for a in args if not a.startswith("--")]

    if positional:
        path = Path(positional[0])
    else:
        path = SAMPLE_VIDEO
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Transcribing bundled sample video: {path}\n")

    duration, parts = describe(path)

    if plan_only:
        print("\n--plan only: nothing was sent and nothing was billed.")
        return 0

    if duration > CONFIRM_OVER_SECONDS and not assume_yes:
        print(
            f"\nThat is {format_duration(duration)} of audio in about {parts} paid "
            "request(s). Re-run with --yes to go ahead, or pass a shorter clip."
        )
        return 0

    print("\nExtracting the audio track...", flush=True)
    transcript = transcribe_video(path)

    # With timestamps, every segment starts with its times, like [0s-30s].
    # Show one per line. Without timestamps, the text is printed as it is.
    print("\nTranscript:\n" + re.sub(r" (?=\[\d+s-\d+s\])", "\n", transcript.content))

    print("\n--- how it was read ---")
    for key, value in transcript.metadata.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FfmpegMissingError as error:
        # Its own case: the fix is an install, not a different file.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, FileNotFoundError, RuntimeError) as error:
        # Expected, user-fixable problems: show the message, not a traceback.
        # RuntimeError covers video.py's "could not extract audio" and
        # audio.py's "transcription came back empty"; FfmpegMissingError
        # subclasses it, so it is caught above this.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
