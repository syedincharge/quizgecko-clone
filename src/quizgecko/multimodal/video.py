"""Understand a video: frames and speech placed on one shared timeline.

Two ways to send a video to a model:

native mode
    Hand the whole file (or a URL) to a model that lists "video" among its
    input modalities. The provider does the sampling, and picture and sound
    arrive already aligned. `processing="agentic"` lets the model seek around
    the clip and choose its own frames; "static" takes a fixed frame rate.

frames mode
    Do the work here: pick frames, transcribe the audio, and interleave them
    in timestamp order so the model reads "what was on screen" and "what was
    said" at the same moment. Needed for models that take images but not
    video, and it is what keeps the frame count small.

Frames mode never sends a fixed, blind frame rate. `choose_frame_rate()`
looks at the clip first and spends a fixed frame budget where the picture
actually changes, so a 10-minute screencast costs tens of frames, not
thousands.

ffmpeg and ffprobe must be on PATH for anything that reads a local file.
"""

import base64
import functools
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from quizgecko.core.config import settings
from quizgecko.core.llm import get_openrouter_client, require_model
from quizgecko.multimodal.audio import read_audio
from quizgecko.multimodal.structured import ExtractedContent

logger = logging.getLogger(__name__)

VIDEO_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/mov",
    ".webm": "video/webm",
    ".mpeg": "video/mpeg",
    ".mpg": "video/mpeg",
}

# How many frames one request may carry. Each frame costs tokens, so this is
# the knob that decides the bill. ~40 frames reads a short talk comfortably.
DEFAULT_FRAME_BUDGET = 40
# Pixel width frames are scaled to. Most vision models tile at ~768px, so
# sending more is paid for and thrown away.
FRAME_WIDTH = 768
# ffmpeg's scene score runs 0-1: the share of the picture that changed.
# 0.3 catches slide flips and cuts while ignoring a presenter's small moves.
SCENE_THRESHOLD = 0.3
# Never sample faster than this. There is no ceiling on the spacing: with a
# fixed budget, capping it would leave the end of a long clip uncovered, and
# covering the whole clip matters more than how close two frames are.
MIN_FRAME_INTERVAL = 0.5
# Scene detection decodes the clip, which is the slowest thing here. The score
# only needs enough pixels to see that the picture changed, so frames are
# shrunk and thinned first: a 1080p60 lecture otherwise takes longer to scan
# than it does to play.
SCENE_DETECT_WIDTH = 320
SCENE_DETECT_FPS = 2
SCENE_DETECT_TIMEOUT = 900
# Past this length, decode only keyframes. Encoders put a keyframe at a hard
# cut, so the cuts are still found, and a multi-hour recording becomes
# scannable in minutes instead of not at all.
KEYFRAME_ONLY_OVER_SECONDS = 900
# How extract_audio() encodes the sound. Named, because the size of the
# extracted audio (and so the number of paid transcription parts) is worked
# out from these: a change here must not silently invalidate that estimate.
AUDIO_CHANNELS = 1
AUDIO_SAMPLE_RATE = 16_000
AUDIO_BITRATE_BPS = 64_000
# Cap for inlining a clip as Base64. Encoding reads the whole file into memory
# and grows it by a third, so a multi-gigabyte lecture must go through frames
# mode or a URL. Providers reject uploads near this size anyway.
MAX_INLINE_VIDEO_BYTES = 64 * 1024 * 1024


class FfmpegMissingError(RuntimeError):
    """ffmpeg or ffprobe is not installed."""


@dataclass
class VideoInfo:
    """What ffprobe reports about a clip."""

    duration: float
    fps: float
    width: int
    height: int
    has_audio: bool

    @property
    def total_frames(self) -> int:
        """Frames in the file: the number we are avoiding sending."""
        return int(self.duration * self.fps)


@dataclass
class FramePlan:
    """The sampling decision, kept so it can be printed and justified."""

    timestamps: list[float]
    strategy: str
    reason: str
    scene_count: int = 0

    @property
    def frame_count(self) -> int:
        return len(self.timestamps)


@dataclass
class Timeline:
    """Frames and speech merged on one clock."""

    frames: list[tuple[float, str]] = field(default_factory=list)
    speech: list[tuple[float, float, str]] = field(default_factory=list)
    plan: FramePlan | None = None
    info: VideoInfo | None = None


# Where Windows installers put ffmpeg. PATH is checked first; these are the
# fallback, because on Windows a fresh install only reaches PATH in terminals
# opened afterwards, and telling someone to reopen their shell is not a fix.
# Set QUIZGECKO_FFMPEG_DIR to override all of it.
_FFMPEG_DIR_GLOBS = (
    r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin",
    r"%LOCALAPPDATA%\Microsoft\WinGet\Links",
    r"%LOCALAPPDATA%\Programs\ffmpeg\bin",
    r"%USERPROFILE%\scoop\shims",
    r"%ProgramData%\chocolatey\bin",
    r"%ProgramFiles%\ffmpeg\bin",
    r"C:\ffmpeg\bin",
)


def _expand(pattern: str) -> list[Path]:
    """Directories matching one pattern, which may hold several wildcards.

    Globbing has to start at the last fixed component: winget's path is
    ...\\Packages\\Gyan.FFmpeg_<hash>\\ffmpeg-<version>-full_build\\bin, so both
    the publisher hash and the version have to be matched.
    """
    expanded = os.path.expandvars(pattern)
    if "%" in expanded:  # a variable this machine does not define
        return []

    parts = Path(expanded).parts
    for index, part in enumerate(parts):
        if "*" in part:
            root = Path(*parts[:index])
            relative = str(Path(*parts[index:]))
            if not root.is_dir():
                return []
            return sorted(match for match in root.glob(relative) if match.is_dir())

    directory = Path(expanded)
    return [directory] if directory.is_dir() else []


def _candidate_dirs() -> list[Path]:
    """Directories to look in after PATH, nearest-first."""
    override = os.environ.get("QUIZGECKO_FFMPEG_DIR")
    found = [Path(override)] if override else []
    for pattern in _FFMPEG_DIR_GLOBS:
        found.extend(_expand(pattern))
    return found


@functools.lru_cache(maxsize=None)
def _tool(name: str) -> str:
    """Absolute path to ffmpeg or ffprobe, searching PATH then the usual dirs.

    Cached: the search touches the disk, and it is asked for once per frame.
    """
    on_path = shutil.which(name)
    if on_path:
        return on_path

    suffixes = (".exe", "") if os.name == "nt" else ("",)
    for directory in _candidate_dirs():
        for suffix in suffixes:
            candidate = directory / f"{name}{suffix}"
            if candidate.is_file():
                logger.info("Found %s outside PATH at %s", name, candidate)
                return str(candidate)

    raise FfmpegMissingError(
        f"{name} not found. Reading a local video needs ffmpeg.\n"
        "  Install it:  winget install Gyan.FFmpeg\n"
        "  Already installed? This shell was opened before the install, so it "
        "has the old PATH. Open a new terminal, or point the code straight at "
        "it:  set QUIZGECKO_FFMPEG_DIR=C:\\path\\to\\ffmpeg\\bin\n"
        "  Or skip local reading and use native mode with a URL."
    )


def _require_ffmpeg() -> None:
    """Fail early, with the install line, if either tool is missing."""
    _tool("ffmpeg")
    _tool("ffprobe")


def _run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    """Run a tool with no shell, so paths with spaces stay one argument."""
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _check_video_file(path: str | Path) -> Path:
    """Return the path, or say what is wrong with it."""
    path = Path(path)
    if path.suffix.lower() not in VIDEO_TYPES:
        supported = ", ".join(sorted(VIDEO_TYPES))
        raise ValueError(
            f"Unsupported video type: {path.suffix or path.name}. "
            f"Supported: {supported}"
        )
    if not path.is_file():
        raise FileNotFoundError(f"No such video: {path}")
    return path


def probe_video(path: str | Path) -> VideoInfo:
    """Read a clip's duration, frame rate, size and whether it has sound."""
    path = _check_video_file(path)
    _require_ffmpeg()

    result = _run(
        [
            _tool("ffprobe"), "-v", "error", "-print_format", "json",
            "-show_streams", "-show_format", str(path),
        ]
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ffprobe could not read {path.name}: {result.stderr.strip()}"
        )

    probe = json.loads(result.stdout)
    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"{path.name} has no video stream.")

    # A frame rate is given as a fraction such as "30000/1001".
    numerator, _, denominator = (video.get("avg_frame_rate") or "0/1").partition("/")
    try:
        fps = float(numerator) / float(denominator or 1)
    except (ValueError, ZeroDivisionError):
        fps = 0.0

    duration = float(probe.get("format", {}).get("duration") or 0.0)
    if duration <= 0:
        raise ValueError(f"{path.name} reports no duration; it may be truncated.")

    return VideoInfo(
        duration=duration,
        fps=fps or 25.0,  # a sane default: only used to report what we skipped
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def detect_scene_changes(
    path: str | Path,
    threshold: float = SCENE_THRESHOLD,
    duration: float | None = None,
    timeout: int = SCENE_DETECT_TIMEOUT,
) -> list[float]:
    """Return the times, in seconds, where the picture changes a lot.

    One decode pass, no files written: ffmpeg's `scene` score is compared
    against `threshold` and the metadata filter prints the ones that pass.

    Frames are shrunk before scoring, and a long clip is scanned by keyframe
    only, because decoding is what costs the time here. Pass `duration` (from
    probe_video) so that choice can be made.

    Returns [] if the scan runs over `timeout`, rather than failing: an empty
    list means "no scene information", and choose_frame_rate() then sweeps the
    clip evenly instead. Sampling degrades; it does not stop.
    """
    path = _check_video_file(path)
    _require_ffmpeg()

    keyframes_only = duration is not None and duration > KEYFRAME_ONLY_OVER_SECONDS

    args = [_tool("ffmpeg"), "-nostdin"]
    if keyframes_only:
        # Before -i, so the decoder itself skips non-keyframes.
        args += ["-skip_frame", "nokey"]
    # No fps filter in keyframe mode: keyframes are usually sparser than
    # SCENE_DETECT_FPS, and the filter would pad with duplicates that score 0.
    thinning = "" if keyframes_only else f"fps={SCENE_DETECT_FPS},"
    args += [
        "-i", str(path),
        "-vf",
        f"{thinning}scale={SCENE_DETECT_WIDTH}:-2,"
        f"select='gt(scene,{threshold})',metadata=print:file=-",
        "-an", "-f", "null", "-",
    ]

    try:
        result = _run(args, timeout=timeout)
    except subprocess.TimeoutExpired:
        logger.warning(
            "Scene detection on %s ran past %ds; falling back to even sampling.",
            path.name, timeout,
        )
        return []

    # ffmpeg writes the metadata to stdout and its banner to stderr.
    times = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", result.stdout)]
    return sorted(set(times))


def _trim(times: list[float], budget: int) -> list[float]:
    """Thin an over-budget list evenly, keeping the spread and the opening."""
    if len(times) <= budget:
        return times
    if budget == 1:
        return times[:1]
    # Spread the kept indices from the first to the last, so the closing
    # moment survives. Stepping by len/budget stops short of the end and
    # silently drops the final frame.
    step = (len(times) - 1) / (budget - 1)
    return sorted({times[round(i * step)] for i in range(budget)})


def _fill_gaps(times: list[float], duration: float, budget: int) -> list[float]:
    """Add points until no two frames are more than duration/budget apart.

    Widest gap first, so a leftover budget buys the coverage that is missing
    most. Scene times are never dropped: this only adds.
    """
    max_gap = max(duration / budget, MIN_FRAME_INTERVAL)
    times = sorted(times)
    # The tail past the last scene change is a gap too, or an hour of a lecture
    # after the final cut would stay unseen.
    while len(times) < budget:
        bounds = [*times, duration]
        gaps = [(bounds[i + 1] - bounds[i], i) for i in range(len(bounds) - 1)]
        widest, index = max(gaps)
        # Splitting puts the new point at the halfway mark, so a gap of twice
        # the minimum is the smallest one worth splitting.
        if widest <= max_gap or widest <= MIN_FRAME_INTERVAL * 2:
            break
        midpoint = bounds[index] + widest / 2
        times = sorted({*times, round(min(midpoint, duration - 0.05), 3)})
    return times


def choose_frame_rate(
    info: VideoInfo,
    scene_times: list[float],
    frame_budget: int = DEFAULT_FRAME_BUDGET,
) -> FramePlan:
    """Decide which moments to send, and say why.

    Three cases, in order:

    1. The picture changes less often than the budget allows. Send one frame
       just after each change and nothing else: every frame is a new picture.
    2. It changes more often than the budget allows. Keep the changes spread
       furthest apart, so a fast-cut clip still reads as a whole.
    3. It barely changes (a static screencast, a talking head). There are no
       cuts to follow, so fall back to an even sweep at budget/duration.
    """
    budget = max(1, frame_budget)

    # Always include the opening frame: it sets the scene for everything after.
    # Anything within MIN_FRAME_INTERVAL of a frame already kept is dropped: a
    # cut at t=0 would otherwise spend two budget slots on the same picture.
    def with_open(times: list[float]) -> list[float]:
        kept: list[float] = []
        for moment in sorted({0.0, *times}):
            if not kept or moment - kept[-1] >= MIN_FRAME_INTERVAL:
                kept.append(moment)
        return kept

    if not scene_times or len(scene_times) < 2:
        interval = max(MIN_FRAME_INTERVAL, info.duration / budget)
        times, moment = [], 0.0
        while moment < info.duration and len(times) < budget:
            times.append(round(moment, 3))
            moment += interval
        return FramePlan(
            timestamps=_trim(with_open(times), budget),
            strategy="uniform",
            reason=(
                f"Only {len(scene_times)} scene change(s) found, so there are no "
                f"cuts to follow. Sweeping every {interval:.1f}s "
                f"({1 / interval:.2f} fps)."
            ),
            scene_count=len(scene_times),
        )

    if len(scene_times) <= budget:
        # +0.15s: land just after the cut, not on the blended frame at it.
        times = with_open([min(t + 0.15, info.duration - 0.05) for t in scene_times])
        # Scene changes are not spread evenly. A lecture can cut a few times in
        # the first minutes and never again, which would leave the rest of the
        # clip with no frame at all. Spend the unused budget closing the gaps,
        # so coverage never depends on how well scene detection worked.
        filled = _fill_gaps(times, info.duration, budget)
        added = len(filled) - len(times)
        reason = (
            f"{len(scene_times)} scene changes fit the {budget}-frame budget, "
            "so every change gets a frame."
        )
        if added:
            gap = info.duration / budget
            reason += (
                f" They cover only part of the clip, so {added} more were added "
                f"to keep any gap under {gap:.0f}s."
            )
        return FramePlan(
            timestamps=_trim(filled, budget),
            strategy="scene" if not added else "scene+coverage",
            reason=reason,
            scene_count=len(scene_times),
        )

    # More cuts than budget: thin them out evenly across the clip rather than
    # taking the first N, which would cover only the opening.
    # Thin by time, not by index: taking every Nth cut only covers the clip
    # when the cuts are evenly spread, and leaves the rest unseen where they
    # cluster. Walk an even grid and take the nearest cut to each point, or
    # the point itself when no cut is close enough to stand in for it.
    spacing = info.duration / budget
    picked: list[float] = []
    for index in range(budget):
        target = index * spacing
        nearest = min(scene_times, key=lambda t: abs(t - target))
        picked.append(nearest if abs(nearest - target) <= spacing / 2 else target)
    picked = sorted(set(picked))
    return FramePlan(
        timestamps=_trim(
            with_open([min(t + 0.15, info.duration - 0.05) for t in picked]), budget
        ),
        strategy="scene-thinned",
        reason=(
            f"{len(scene_times)} scene changes exceed the {budget}-frame budget, "
            f"so {len(picked)} moments were kept, spread evenly across the "
            "clip and snapped to a nearby cut where there was one."
        ),
        scene_count=len(scene_times),
    )


def extract_frames(
    path: str | Path, timestamps: list[float], width: int = FRAME_WIDTH
) -> list[tuple[float, str]]:
    """Pull the given moments out as JPEG data URLs, in timestamp order."""
    path = _check_video_file(path)
    _require_ffmpeg()

    frames: list[tuple[float, str]] = []
    with tempfile.TemporaryDirectory(prefix="quizgecko-frames-") as workdir:
        for index, moment in enumerate(timestamps):
            out = Path(workdir) / f"frame-{index:04d}.jpg"
            # -ss before -i seeks by keyframe first, which is far faster than
            # decoding from the start for every frame.
            result = _run(
                [
                    _tool("ffmpeg"), "-nostdin", "-loglevel", "error",
                    "-ss", f"{moment:.3f}", "-i", str(path),
                    "-frames:v", "1", "-vf", f"scale={width}:-2",
                    "-q:v", "4", "-y", str(out),
                ],
                timeout=120,
            )
            if result.returncode != 0 or not out.is_file():
                # One unreadable moment is not worth losing the whole clip over.
                logger.warning("No frame at %.2fs: %s", moment, result.stderr.strip())
                continue
            encoded = base64.b64encode(out.read_bytes()).decode("ascii")
            frames.append((moment, f"data:image/jpeg;base64,{encoded}"))

    if not frames:
        raise RuntimeError("ffmpeg produced no frames. Is the video readable?")
    return frames


def extract_audio(path: str | Path, workdir: Path) -> Path | None:
    """Write the sound to a mono 16 kHz MP3, the cheapest thing to transcribe.

    Returns None when the clip is silent. MP3 so read_audio() can split it.
    """
    path = _check_video_file(path)
    _require_ffmpeg()

    out = workdir / f"{path.stem}.mp3"
    result = _run(
        [
            _tool("ffmpeg"), "-nostdin", "-loglevel", "error", "-i", str(path),
            "-vn",
            "-ac", str(AUDIO_CHANNELS),
            "-ar", str(AUDIO_SAMPLE_RATE),
            "-b:a", f"{AUDIO_BITRATE_BPS // 1000}k",
            "-y", str(out),
        ]
    )
    if result.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        logger.warning("No audio track extracted: %s", result.stderr.strip())
        return None
    return out


def estimate_audio_bytes(duration: float) -> int:
    """Size the extracted audio will be, from the clip's length.

    Constant bitrate, so this is close enough to say how many paid parts a
    transcription takes before any of it is sent.
    """
    return int(duration * AUDIO_BITRATE_BPS / 8)


def format_duration(seconds: float) -> str:
    """A length: 1h 02m 03s, or 2m 03s under an hour.

    _timestamp() formats a point on the timeline; this formats how long
    something lasts, which is why they read differently.
    """
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}h {minutes:02d}m {secs:02d}s" if hours else f"{minutes}m {secs:02d}s"


def _timestamp(seconds: float) -> str:
    """0:03, or 1:02:03 for anything over an hour."""
    seconds = int(seconds)
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _parse_segments(transcript: str) -> list[tuple[float, float, str]]:
    """Read back the "[12s-15s] text" stamps that read_audio() writes.

    Untimed text becomes one segment covering the clip, so it is still sent,
    just never pinned to a moment it cannot be pinned to.
    """
    found = re.findall(r"\[(\d+)s-(\d+)s\]\s*([^\[]*)", transcript)
    if found:
        return [
            (float(start), float(end), text.strip())
            for start, end, text in found
            if text.strip()
        ]
    return [(0.0, 0.0, transcript.strip())] if transcript.strip() else []


def build_timeline(
    path: str | Path,
    frame_budget: int = DEFAULT_FRAME_BUDGET,
    with_audio: bool = True,
) -> Timeline:
    """Sample the frames and transcribe the speech, on one clock.

    Both come from the same file, so both clocks start at 0 and the times
    line up without any guessing.
    """
    path = _check_video_file(path)
    info = probe_video(path)

    logger.info(
        "%s: %.1fs, %.2f fps, %dx%d, audio=%s (%d frames in the file)",
        path.name, info.duration, info.fps, info.width, info.height,
        info.has_audio, info.total_frames,
    )

    scene_times = detect_scene_changes(path, duration=info.duration)
    plan = choose_frame_rate(info, scene_times, frame_budget)
    logger.info(
        "Sampling %d frames (%s): %s", plan.frame_count, plan.strategy, plan.reason
    )

    frames = extract_frames(path, plan.timestamps)

    speech: list[tuple[float, float, str]] = []
    if with_audio and info.has_audio:
        with tempfile.TemporaryDirectory(prefix="quizgecko-audio-") as workdir:
            audio_path = extract_audio(path, Path(workdir))
            if audio_path is not None:
                speech = _parse_segments(read_audio(audio_path).content)

    return Timeline(frames=frames, speech=speech, plan=plan, info=info)


def transcribe_video(path: str | Path) -> ExtractedContent:
    """Transcribe a video's speech. No frames, so no vision cost.

    The sound is pulled out to a mono 16 kHz MP3 and handed to read_audio(),
    which splits anything long and keeps each part's start time, so the
    timestamps still refer to the original clip.
    """
    path = _check_video_file(path)
    info = probe_video(path)
    if not info.has_audio:
        raise ValueError(
            f"{path.name} has no audio track, so there is nothing to transcribe."
        )

    with tempfile.TemporaryDirectory(prefix="quizgecko-audio-") as workdir:
        audio_path = extract_audio(path, Path(workdir))
        if audio_path is None:
            raise RuntimeError(f"Could not extract audio from {path.name}.")
        audio_size = audio_path.stat().st_size
        logger.info(
            "Extracted %.1f MB of audio from %.1f MB of video",
            audio_size / (1024**2), path.stat().st_size / (1024**2),
        )
        # read_audio() is given the MP3, so its own splitting applies.
        transcript = read_audio(audio_path)

    return ExtractedContent(
        source_type="video",
        title=path.stem,
        content=transcript.content,
        metadata={
            "filename": path.name,
            "extraction_method": "audio-track-transcription",
            "duration_seconds": round(info.duration, 2),
            "audio_bytes": audio_size,
            "speech_segments": len(_parse_segments(transcript.content)),
        },
    )


def timeline_to_content(timeline: Timeline, prompt: str) -> list[dict]:
    """Interleave frames and speech into content parts, in time order.

    The model reads ... [0:03] said: "Look at this" ... <frame at 0:03> ...
    so a picture and the words over it arrive together rather than as a block
    of images followed by a wall of transcript.
    """
    events: list[tuple[float, int, dict]] = []
    # The sort key puts speech (0) before the frame (1, 2) at the same second:
    # the words lead into the picture they describe.
    for start, _, text in timeline.speech:
        events.append(
            (start, 0, {"type": "text", "text": f'[{_timestamp(start)}] said: "{text}"'})
        )
    for moment, data_url in timeline.frames:
        events.append(
            (moment, 1, {"type": "text", "text": f"[{_timestamp(moment)}] on screen:"})
        )
        events.append(
            (moment, 2, {"type": "image_url", "image_url": {"url": data_url}})
        )

    events.sort(key=lambda event: (event[0], event[1]))

    header = (
        f"{prompt}\n\n"
        "Below is a video as a timeline. Each entry is stamped with the time it "
        "happened: 'said:' is the speech at that moment and 'on screen:' is the "
        "frame at it. Entries with the same stamp are the same moment. Use the "
        "stamps when you answer."
    )
    return [{"type": "text", "text": header}, *[event[2] for event in events]]


def understand_video_frames(
    path: str | Path,
    prompt: str,
    frame_budget: int = DEFAULT_FRAME_BUDGET,
    with_audio: bool = True,
) -> str:
    """Ask about a local clip by sending sampled frames and timed speech.

    Works with any model that takes images; no video modality needed.
    """
    model = require_model(settings.openrouter_vision_model, "OPENROUTER_VISION_MODEL")
    timeline = build_timeline(path, frame_budget=frame_budget, with_audio=with_audio)

    logger.info(
        "Sending %d frames and %d speech segments to %s",
        len(timeline.frames), len(timeline.speech), model,
    )
    response = get_openrouter_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": timeline_to_content(timeline, prompt)}],
    )
    answer = response.choices[0].message.content
    if not answer:
        raise RuntimeError("The model returned no text")
    return answer


def understand_video(video_url: str, prompt: str, processing: str = "agentic") -> str:
    """Ask about a video the provider samples itself. Needs a video model.

    `video_url` is a web address or a data URL from video_to_data_url().
    `processing` is "agentic" (the model seeks around the clip and picks its
    own frames) or "static" (one pass at a fixed frame rate).
    """
    if not video_url.startswith(("http://", "https://", "data:video/")):
        raise ValueError("video_url must be an http(s) URL or a video data URL.")
    if processing not in {"agentic", "static"}:
        raise ValueError('processing must be "agentic" or "static".')

    model = require_model(settings.openrouter_video_model, "OPENROUTER_VIDEO_MODEL")
    logger.info("Analyzing video with %s (processing=%s)", model, processing)

    response = get_openrouter_client().chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "video_url",
                        "video_url": {"url": video_url, "processing": processing},
                    },
                ],
            }
        ],
    )
    answer = response.choices[0].message.content
    if not answer:
        raise RuntimeError("The model returned no text")
    return answer


def video_to_data_url(path: str | Path) -> str:
    """Encode a local clip as a Base64 data URL.

    Base64 adds about a third to the size, so a long clip is better served
    from a URL or through frames mode.
    """
    path = _check_video_file(path)
    size = path.stat().st_size
    if size > MAX_INLINE_VIDEO_BYTES:
        raise ValueError(
            f"{path.name} is {size / (1024**3):.2f} GB, over the "
            f"{MAX_INLINE_VIDEO_BYTES // (1024**2)} MB inline limit. Encoding it "
            "would load the whole file into memory and grow it by a third. "
            "Use frames mode (the default), or host the clip and pass its URL "
            "to understand_video()."
        )
    media_type = VIDEO_TYPES[path.suffix.lower()]
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


READ_PROMPT = (
    "This video is learning material. Write down what is shown and what is "
    "said, in order, and give the time each point happens. Say when something "
    "on screen and something spoken belong to the same moment. "
    "Use only what is in the video."
)


def read_video(
    path: str | Path,
    prompt: str = READ_PROMPT,
    frame_budget: int = DEFAULT_FRAME_BUDGET,
    native: bool = False,
) -> ExtractedContent:
    """A video file as searchable text, with the sampling recorded.

    `native=True` uploads the clip and lets the provider sample it; otherwise
    frames are chosen here. The metadata says which frames were sent and why,
    so a thin answer can be traced to the sampling rather than the model.
    """
    path = _check_video_file(path)

    if native:
        text = understand_video(video_to_data_url(path), prompt)
        return ExtractedContent(
            source_type="video",
            title=path.stem,
            content=text,
            metadata={
                "filename": path.name,
                "extraction_method": "native-video",
                "frame_selection": "provider (agentic)",
            },
        )

    timeline = build_timeline(path, frame_budget=frame_budget)
    model = require_model(settings.openrouter_vision_model, "OPENROUTER_VISION_MODEL")
    response = get_openrouter_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": timeline_to_content(timeline, prompt)}],
    )
    text = response.choices[0].message.content
    if not text:
        raise RuntimeError("The model returned no text")

    plan, info = timeline.plan, timeline.info
    return ExtractedContent(
        source_type="video",
        title=path.stem,
        content=text,
        metadata={
            "filename": path.name,
            "extraction_method": "frames+transcript",
            "duration_seconds": round(info.duration, 2) if info else None,
            "frames_in_file": info.total_frames if info else None,
            "frames_sent": plan.frame_count if plan else 0,
            "frame_strategy": plan.strategy if plan else None,
            "frame_reason": plan.reason if plan else None,
            "scene_changes": plan.scene_count if plan else 0,
            "speech_segments": len(timeline.speech),
        },
    )
