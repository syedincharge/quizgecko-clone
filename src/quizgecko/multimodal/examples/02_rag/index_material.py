"""Read files, chunk them, and index the chunks in Qdrant.

    # free: list what would be indexed and what it would cost
    python src/quizgecko/multimodal/examples/02_rag/index_material.py --plan

    # paid: index the bundled sample pack
    python src/quizgecko/multimodal/examples/02_rag/index_material.py

    # paid: index your own files
    python src/quizgecko/multimodal/examples/02_rag/index_material.py a.pdf b.png

Qdrant has to be running first:

    docker compose up -d

Reading is what costs - a document or image is one request, audio is one per
part, and a video is a vision request plus a transcription per part. Indexing
the same file again replaces its chunks instead of duplicating them, because
the IDs are derived from the source. Use --yes for a clip over 10 minutes.
"""

import sys
from pathlib import Path

from quizgecko.ingestion.pipeline import DEFAULT_WORKSPACE, ingest_file
from quizgecko.multimodal.video import (
    VIDEO_TYPES,
    FfmpegMissingError,
    format_duration,
    probe_video,
)
from quizgecko.rag.vector_store import get_vector_store

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]

# Anchored to the repo, not the working directory, so the pack is found
# wherever the command is run from. Every one of these is a file that exists;
# the hour-long sample video is left out because reading it in full is the
# most expensive thing in the project. Pass it by name if you want it.
SAMPLE_PACK = [
    REPO_ROOT / "sample_data" / "pdfs" / "kubernetes-basics.pdf",
    REPO_ROOT / "sample_data" / "images" / "kubernetes-deployment.png",
    REPO_ROOT / "sample_data" / "audio" / "kubernetes-intro.mp3",
    REPO_ROOT / "sample_data" / "video" / "Day_8_part_2.mp4",
]

# Over this, ask before spending. Matches the other examples.
CONFIRM_OVER_SECONDS = 600


def human_bytes(size: int) -> str:
    """A video is often gigabytes and a PDF a few kilobytes; one unit fits neither."""
    for limit, unit in ((1024**3, "GB"), (1024**2, "MB")):
        if size >= limit:
            return f"{size / limit:.2f} {unit}"
    return f"{size / 1024:.0f} KB"


def describe(path: Path) -> float:
    """Print what reading this file involves. Returns its length in seconds."""
    line = f"  {path.name} ({human_bytes(path.stat().st_size)})"
    if path.suffix.lower() not in VIDEO_TYPES:
        print(line)
        return 0.0
    # probe_video() needs ffmpeg and a video stream, so nothing else is asked.
    info = probe_video(path)
    print(f"{line}, {format_duration(info.duration)}, frames + speech")
    return info.duration


def main() -> int:
    """Index every file named on the command line, or the bundled sample pack."""
    args = sys.argv[1:]
    plan_only = "--plan" in args
    assume_yes = "--yes" in args
    positional = [argument for argument in args if not argument.startswith("--")]

    paths = [Path(argument) for argument in positional] or SAMPLE_PACK
    if not positional:
        print("Indexing the bundled sample pack.\n")

    # Checked before anything is read, so a typo costs nothing. A directory is
    # rejected here too: read_file() takes one file, not a folder.
    for path in paths:
        if path.is_dir():
            raise IsADirectoryError(f"{path} is a folder. Name the files inside it.")
        if not path.exists():
            raise FileNotFoundError(f"No such file: {path}")

    print(f"To index into workspace {DEFAULT_WORKSPACE!r}:")
    longest = max((describe(path) for path in paths), default=0.0)

    if plan_only:
        print("\n--plan only: nothing was read, nothing was indexed, nothing billed.")
        return 0

    if longest > CONFIRM_OVER_SECONDS and not assume_yes:
        print(
            f"\nThe longest clip is {format_duration(longest)} to read before it can "
            "be indexed. Re-run with --yes to go ahead, or pass shorter files."
        )
        return 0

    # Connect once and hand the store to every call, so the collection is
    # checked a single time instead of once per file.
    print("\nConnecting to Qdrant...", flush=True)
    store = get_vector_store()

    indexed, failed = 0, 0
    for path in paths:
        print(f"\nReading {path.name}...", flush=True)
        try:
            result = ingest_file(path, store=store)
        except (ValueError, RuntimeError, FfmpegMissingError) as error:
            # One unreadable file must not throw away the files after it.
            print(f"  skipped: {error}", file=sys.stderr)
            failed += 1
            continue
        # stored_count is read back from Qdrant, so this line is evidence the
        # points are really there, not a restatement of what was sent.
        verified = "" if result.stored_count == result.chunk_count else (
            f"  WARNING: only {result.stored_count} stored"
        )
        print(
            f"  {result.filename}: {result.chunk_count} chunks, "
            f"{result.stored_count} stored ({result.source_id}){verified}"
        )
        indexed += 1

    total = store.client.count(store.collection_name).count
    print(f"\n--- {indexed} indexed, {failed} skipped ---")
    print(f"  collection: {store.collection_name}")
    print(f"  points now: {total}")
    # Non-zero when something was skipped, so a script around this can tell.
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FfmpegMissingError as error:
        # Its own case: the fix is an install, not a different file.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, FileNotFoundError, IsADirectoryError, RuntimeError) as error:
        # Expected, user-fixable problems: show the message, not a traceback.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
