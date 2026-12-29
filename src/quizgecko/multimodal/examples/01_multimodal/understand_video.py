"""Read a video: sampled frames and timed speech on one timeline.

    # free: show which frames would be sent, and why. No model call.
    python src/quizgecko/multimodal/examples/01_multimodal/understand_video.py clip.mp4 --plan

    # paid: frames + transcript, interleaved by timestamp
    python src/quizgecko/multimodal/examples/01_multimodal/understand_video.py clip.mp4

    # paid: hand the whole clip to a video model and let it pick frames
    python src/quizgecko/multimodal/examples/01_multimodal/understand_video.py clip.mp4 --native

    # ask something specific instead of the default summary
    python .../understand_video.py clip.mp4 --ask "When does the command appear?"

Options: --plan, --native, --no-audio, --frames N, --ask "question"
"""

import sys
from pathlib import Path

from quizgecko.multimodal.video import (
    DEFAULT_FRAME_BUDGET,
    MAX_INLINE_VIDEO_BYTES,
    FfmpegMissingError,
    choose_frame_rate,
    detect_scene_changes,
    format_duration,
    probe_video,
    read_video,
    understand_video_frames,
)

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPO_ROOT = Path(__file__).resolve().parents[5]
SAMPLE_VIDEO = REPO_ROOT / "sample_data" / "video" / "Day_8_part_2.mp4"


def show_plan(path: Path, frame_budget: int) -> int:
    """Print the sampling decision without calling a model. Costs nothing."""
    info = probe_video(path)
    print(f"{path.name}")
    print(f"  length:      {format_duration(info.duration)}")
    print(f"  {info.fps:.2f} fps, {info.width}x{info.height}")
    print(f"  audio track: {'yes' if info.has_audio else 'no'}")
    print(f"  frames in the file: {info.total_frames:,}")

    # Scene detection decodes the whole file, so say so before the wait.
    print("\nLooking for scene changes (this decodes the clip)...", flush=True)
    scenes = detect_scene_changes(path, duration=info.duration)
    if not scenes:
        print("  none found in time: sampling evenly instead.")
    plan = choose_frame_rate(info, scenes, frame_budget)

    saving = (
        100 - (plan.frame_count / info.total_frames * 100) if info.total_frames else 0
    )
    print(f"\nStrategy: {plan.strategy}")
    print(f"  {plan.reason}")
    print(
        f"  Sending {plan.frame_count} frames instead of {info.total_frames:,} "
        f"({saving:.2f}% fewer)."
    )
    stamps = ", ".join(f"{t:.1f}s" for t in plan.timestamps[:12])
    more = f", ... (+{plan.frame_count - 12} more)" if plan.frame_count > 12 else ""
    print(f"  At: {stamps}{more}")
    return 0


def main() -> int:
    """Read a video and print what the model found in it."""
    args = sys.argv[1:]

    plan_only = "--plan" in args
    native = "--native" in args
    with_audio = "--no-audio" not in args

    frame_budget = DEFAULT_FRAME_BUDGET
    if "--frames" in args:
        frame_budget = int(args[args.index("--frames") + 1])

    question = None
    if "--ask" in args:
        question = args[args.index("--ask") + 1]

    # The first argument that is not a flag or a flag's value is the path.
    flag_values = set()
    for flag in ("--frames", "--ask"):
        if flag in args:
            flag_values.add(args[args.index(flag) + 1])
    positional = [a for a in args if not a.startswith("--") and a not in flag_values]

    if positional:
        path = Path(positional[0])
    else:
        path = SAMPLE_VIDEO
        # Informational, not an error: say so on stdout so it is not read as one.
        print(f"Reading bundled sample video: {path}\n")

    if plan_only:
        return show_plan(path, frame_budget)

    if question:
        print(understand_video_frames(
            path, question, frame_budget=frame_budget, with_audio=with_audio
        ))
        return 0

    if native and path.stat().st_size > MAX_INLINE_VIDEO_BYTES:
        print(
            f"Error: --native inlines the whole clip, and {path.name} is "
            f"{path.stat().st_size / (1024**3):.2f} GB (limit "
            f"{MAX_INLINE_VIDEO_BYTES // (1024**2)} MB). Drop --native to send "
            "sampled frames instead.",
            file=sys.stderr,
        )
        return 1

    result = read_video(path, frame_budget=frame_budget, native=native)
    print(result)
    print("\n--- how it was read ---")
    for key, value in result.metadata.items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FfmpegMissingError as error:
        # Its own case: the fix is an install, not a different file.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(2)
    except (ValueError, FileNotFoundError, IndexError, RuntimeError) as error:
        # Expected, user-fixable problems: show the message, not a traceback.
        # RuntimeError covers video.py's "no frames" and "no text" cases;
        # FfmpegMissingError subclasses it, so it is caught above this.
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
