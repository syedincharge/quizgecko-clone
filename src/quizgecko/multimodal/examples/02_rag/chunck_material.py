"""Split one file into the chunks that get indexed, and show their timestamps.

    # free: say which reader will run and what it will cost, chunk nothing
    python src/quizgecko/multimodal/examples/02_rag/chunck_material.py --plan

    # paid: read the file, then chunk it
    python src/quizgecko/multimodal/examples/02_rag/chunck_material.py
    python src/quizgecko/multimodal/examples/02_rag/chunck_material.py my.pdf

    # a video, speech only: no frames are sent, so no vision cost
    python src/quizgecko/multimodal/examples/02_rag/chunck_material.py clip.mp4 --speech

Reading is what costs; chunking is free and local. A document or an image is
one request, audio is one per part, and a video read in full is a vision
request plus a transcription per part. --plan says which before you pay.

Audio and video are the types that carry a clock, and they stamp it two
different ways, so this prints the times to show both land as metadata:

    transcribe_video()  "[12s-15s] text"   -> markers, stripped from the text
    read_video()        "At 0:04 ..."      -> the model's prose, left in place
"""

import sys
from pathlib import Path

from quizgecko.ingestion.chuncker import TIMED_TYPES, chunk_content
from quizgecko.multimodal.extractor import read_file
from quizgecko.multimodal.structured import ExtractedContent
from quizgecko.multimodal.video import (
    VIDEO_TYPES,
    FfmpegMissingError,
    format_duration,
    probe_video,
    transcribe_video,
)

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_AUDIO = REPO_ROOT / "sample_data" / "audio" / "kubernetes-intro.mp3"

# What ingestion uses. Passing them explicitly keeps this example honest: if
# the defaults move, the chunks printed here move with them.
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 300

# Over this, ask before spending. Matches transcribe_video.py.
CONFIRM_OVER_SECONDS = 600


def human_bytes(size: int) -> str:
    """A video is often gigabytes and a PDF a few kilobytes; one unit fits neither."""
    for limit, unit in ((1024**3, "GB"), (1024**2, "MB")):
        if size >= limit:
            return f"{size / limit:.2f} {unit}"
    return f"{size / 1024:.0f} KB"


def clock(seconds: int) -> str:
    """3 -> 0:03, 3723 -> 1:02:03. Reads better than a raw second count."""
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def describe(path: Path, speech_only: bool) -> float:
    """Print what reading this file involves. Returns its length in seconds."""
    print(f"{path.name}")
    print(f"  file:   {human_bytes(path.stat().st_size)}")

    if path.suffix.lower() not in VIDEO_TYPES:
        # probe_video() needs ffmpeg and a video stream, so it is not asked
        # about anything else. Documents and images have no clock to report.
        print("  reader: read_file() picks it by extension")
        return 0.0

    info = probe_video(path)
    print(f"  length: {format_duration(info.duration)}")
    print(f"  audio:  {'yes' if info.has_audio else 'NO AUDIO TRACK'}")
    if speech_only:
        print("  reader: transcribe_video() - speech only, no frames, no vision cost")
        print("  stamps: [12s-15s] markers, stripped out of the chunk text")
    else:
        print("  reader: read_video() - frames and speech on one timeline")
        print("  stamps: 0:04-style clock, kept in the chunk text")
    return info.duration


def read(path: Path, speech_only: bool) -> ExtractedContent:
    """Read the file the way the flags asked for."""
    if speech_only:
        return transcribe_video(path)
    return read_file(path)


def main() -> int:
    """Chunk the file named on the command line and print every chunk."""
    args = sys.argv[1:]
    plan_only = "--plan" in args
    assume_yes = "--yes" in args
    speech_only = "--speech" in args
    positional = [argument for argument in args if not argument.startswith("--")]

    if positional:
        path = Path(positional[0])
    else:
        path = SAMPLE_AUDIO
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Chunking bundled sample: {path}\n")

    if not path.exists():
        raise FileNotFoundError(f"No such file: {path}")
    # Checked before anything is read, so a wrong flag costs nothing.
    if speech_only and path.suffix.lower() not in VIDEO_TYPES:
        raise ValueError(f"--speech is for video files, not {path.suffix or path.name}")

    duration = describe(path, speech_only)

    if plan_only:
        print("\n--plan only: nothing was read, nothing was billed.")
        return 0

    if duration > CONFIRM_OVER_SECONDS and not assume_yes:
        print(
            f"\nThat is {format_duration(duration)} to read before anything can be "
            "chunked. Re-run with --yes to go ahead, or pass a shorter clip."
        )
        return 0

    print("\nReading the file...", flush=True)
    item = read(path, speech_only)

    chunks = chunk_content(item, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    if not chunks:
        raise RuntimeError(f"{path.name} produced no text, so there is nothing to chunk.")

    filename = item.metadata.get("filename", item.title)
    for number, chunk in enumerate(chunks, start=1):
        start, end = chunk.metadata.get("start_time"), chunk.metadata.get("end_time")
        # Only audio and video carry a clock; a PDF has no second to point at.
        times = f", {clock(start)}-{clock(end)}" if start is not None else ""
        print(f"\n--- chunk {number} of {len(chunks)}, {filename}{times} ---")
        print(chunk.page_content)

    print("\n--- how it was chunked ---")
    print(f"  chunks:      {len(chunks)} of up to {CHUNK_SIZE} chars, {CHUNK_OVERLAP} overlap")
    print(f"  source_type: {item.source_type}")
    if item.source_type in TIMED_TYPES:
        # max(), not the last chunk: the model writes its stamps in the order
        # it describes things, which is not always the order they happen.
        covered = max(chunk.metadata["end_time"] for chunk in chunks)
        print(f"  timestamps:  every chunk, up to {clock(covered)}")
    else:
        print("  timestamps:  none - this type has no clock")
    print(f"  chunk_id:    {chunks[0].metadata['chunk_id']} (first; stable per source)")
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
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
