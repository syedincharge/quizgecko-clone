from pathlib import Path

from langchain_core.prompts import ChatPromptTemplate

from quizgecko.core.config import settings
from quizgecko.core.llm import (
    TEXT_OUTPUT,
    get_chat_model,
    get_openrouter_client,
    require_model,
)
from quizgecko.multimodal.structured import ExtractedContent

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".webm", ".aac"}
# OpenRouter documents 25 MB for buffered providers, but groq and deepinfra
# reject at less than that once multipart overhead is added, so stay well under.
MAX_AUDIO_BYTES = 18 * 1024 * 1024 # upload limit of the transcription endpoint

SUMMARY_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Summarize the transcript in a few short bullet points. Use only what it says.",
        ),
        ("human", "{transcript}"),
    ]
)


# MP3 frame tables (layer III only): bitrate in kbit/s, sample rate in Hz.
_BITRATES = {
    1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],  # MPEG 1
    2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160],  # MPEG 2 and 2.5
}
_SAMPLE_RATES = {
    3: [44100, 48000, 32000],
    2: [22050, 24000, 16000],
    0: [11025, 12000, 8000],
}
PART_BYTES = 12 * 1024 * 1024  # each uploaded part stays well under MAX_AUDIO_BYTES


def _split_mp3(path: Path, part_bytes: int = PART_BYTES) -> list[tuple[bytes, float]]:
    """Cut an MP3 into parts at frame boundaries. Returns (bytes, start_seconds) pairs.

    No ffmpeg needed: an MP3 is a stream of independent frames, so cutting between
    two frames gives playable files. Start times come from the frame lengths.
    """
    data = path.read_bytes()
    pos = 0
    if data[:3] == b"ID3":  # skip the tag at the start of the file
        pos = 10 + ((data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9])

    parts: list[tuple[bytes, float]] = []
    part_start, part_start_time, elapsed = pos, 0.0, 0.0
    while pos + 4 <= len(data):
        b1, b2 = data[pos + 1], data[pos + 2]
        version, layer = (b1 >> 3) & 3, (b1 >> 1) & 3
        bitrate_index, rate_index = b2 >> 4, (b2 >> 2) & 3
        valid = (
            data[pos] == 0xFF
            and b1 & 0xE0 == 0xE0
            and version != 1
            and layer == 1
            and 0 < bitrate_index < 15
            and rate_index < 3
        )
        if not valid:
            pos += 1  # not a frame header: look for the next one
            continue
        is_v1 = version == 3
        bitrate = _BITRATES[1 if is_v1 else 2][bitrate_index] * 1000
        sample_rate = _SAMPLE_RATES[version][rate_index]
        samples = 1152 if is_v1 else 576
        length = (samples // 8) * bitrate // sample_rate + ((b2 >> 1) & 1)
        if pos - part_start >= part_bytes:  # cut before this frame
            parts.append((data[part_start:pos], part_start_time))
            part_start, part_start_time = pos, elapsed
        pos += length
        elapsed += samples / sample_rate
    if part_start < len(data):
        parts.append((data[part_start:], part_start_time))
    return parts


def _transcribe_part(
    file, model: str, offset: float = 0.0
) -> tuple[str, list[tuple[float, float, str]]]:
    # "verbose_json" asks for timestamps. Some models reject it.
    response = get_openrouter_client().audio.transcriptions.create(
        model=model,
        file=file,
        response_format="verbose_json",
        timestamp_granularities=["segment"],
        language="en",  # forced: auto-detection guessed Vietnamese on this audio
    )
    segments = [
        (s.start + offset, s.end + offset, s.text.strip())
        for s in getattr(response, "segments", None) or []
    ]
    return (response.text or "").strip(), segments


def read_audio(path: str | Path) -> ExtractedContent:
    """Transcribe an audio file. Paid. Big MP3 files are split and transcribed in parts.

    If the model gives timestamps, each segment starts with its times: [0s-30s] -...
    """
    path = Path(path)
    if path.suffix.lower() not in AUDIO_EXTENSIONS:
        raise ValueError(f"Unsupported audio type: {path.suffix or path.name}")
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")

    model = require_model(settings.openrouter_audio_model, "OPENROUTER_AUDIO_MODEL")

    if path.stat().st_size <= MAX_AUDIO_BYTES:
        texts, segments = [], []
        text, segs = _transcribe_part(path, model)
        texts.append(text)
        segments.extend(segs)
    elif path.suffix.lower() == ".mp3":
        texts, segments = [], []
        parts = _split_mp3(path)
        for number, (audio, offset) in enumerate(parts, start=1):
            print(f"Transcribing part {number} of {len(parts)}...", flush=True)
            text, segs = _transcribe_part(
                (f"{path.stem}-{number}.mp3", audio), model, offset
            )
            texts.append(text)
            segments.extend(segs)
    else:
        raise ValueError(
            f"{path.name} is over {MAX_AUDIO_BYTES // (1024 * 1024)} MB. "
            "Only .mp3 files are split automatically; "
            "compress or split this one first."
        )

    text = " ".join(t for t in texts if t)
    if not text:
        raise RuntimeError(
            "The transcription came back empty. Does the file have speech?"
        )

    if segments:  # no timestamp: keep the plain text, do not invent any
        # Joined with spaces: a segment can end in the middle of a sentence.
        text = " ".join(
            f"[{start:.0f}s-{end:.0f}s] {seg}" for start, end, seg in segments
        )

    return ExtractedContent(
        source_type="audio",
        title=path.stem,
        content=text,
        metadata={"filename": path.name, "extraction_method": "transcription"},
    )


def summarize_audio(path: str | Path) -> str:
    """Transcribe an audio file, then summarize it with a text model."""
    # Checked first, so a missing setting fails before we pay for transcription.
    model = require_model(settings.openrouter_text_model, "OPENROUTER_TEXT_MODEL")
    transcript = read_audio(path).content
    chain = SUMMARY_PROMPT | get_chat_model(model) | TEXT_OUTPUT
    return chain.invoke({"transcript": transcript})
