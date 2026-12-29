from pathlib import Path

from quizgecko.multimodal.audio import AUDIO_EXTENSIONS, read_audio
from quizgecko.multimodal.document import DOCUMENT_TYPES, read_document
from quizgecko.multimodal.image import IMAGE_TYPES, read_image
from quizgecko.multimodal.structured import ExtractedContent
from quizgecko.multimodal.video import VIDEO_TYPES, read_video


def read_file(path: str | Path) -> ExtractedContent:
    """Read a file of any supported type (document, image, audio, or video)."""
    suffix = Path(path).suffix.lower()
    if suffix in DOCUMENT_TYPES:
        return read_document(path)
    if suffix in IMAGE_TYPES:
        return read_image(path)
    # .webm is in both sets. Audio keeps it, as it did before video was
    # supported: a .webm here has always been read as sound, and reading one
    # as video instead would start sampling frames it may not have.
    if suffix in AUDIO_EXTENSIONS:
        return read_audio(path)
    if suffix in VIDEO_TYPES:
        # Frames and speech on one timeline. Costs more than the others: it is
        # a vision request plus a transcription per part of the sound.
        return read_video(path)
    raise ValueError(f"Unsupported file type: {suffix or path}")
