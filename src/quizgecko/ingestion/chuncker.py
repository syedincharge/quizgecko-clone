import re
from uuid import NAMESPACE_URL, uuid5

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from quizgecko.multimodal.structured import ExtractedContent

# read_audio() and transcribe_video() mark each speech segment as "[12s-15s] ".
# These are scaffolding, so they come out of the text once read.
MARKER_TIMES = re.compile(r"\[(\d+)s-(\d+)s\] ?")

# read_video() returns the model's own prose, which stamps moments as 0:03 or
# 1:02:03 - the form _timestamp() writes and timeline_to_content() asks for.
# These are part of the answer ("At 0:04 the command appears"), so they stay.
CLOCK_TIMES = re.compile(r"(?<![\d:])(\d{1,2}:[0-5]\d(?::[0-5]\d)?)(?![\d:])")

# Only these carry a clock. A PDF page number is not a second.
TIMED_TYPES = {"audio", "video"}


def _clock_seconds(stamp: str) -> int:
    """0:03 -> 3, 1:02:03 -> 3723."""
    parts = [int(part) for part in stamp.split(":")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return parts[0] * 60 + parts[1]


def _times_in(text: str) -> tuple[list[int], str]:
    """Every second this chunk mentions, and the text to keep.

    Both stamp styles are handled, because a clip can arrive either way:
    transcribe_video() gives bracket markers, read_video() gives clock
    stamps written by the model.
    """
    markers = MARKER_TIMES.findall(text)  # e.g. [("0", "30"), ("30", "59")]
    if markers:
        seconds = [int(value) for pair in markers for value in pair]
        return seconds, MARKER_TIMES.sub("", text).strip()  # keep only the speech

    return [_clock_seconds(stamp) for stamp in CLOCK_TIMES.findall(text)], text.strip()


def chunk_content(
    item: ExtractedContent, chunk_size: int = 1200, chunk_overlap: int = 300
) -> list[Document]:
    """Split one file's content into LangChain documents, one per chunk."""
    # Tries to cut at paragraphs, then lines, then sentences, then words.
    # A video timeline is one moment per line, so "\n" is the cut that
    # keeps a frame and the words over it in the same chunk.
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        keep_separator="end",  # the full stop stays with its sentence
    )
    # The pipeline sets source_id. The example script has only the filename.
    source = (
        item.metadata.get("source_id") or item.metadata.get("filename") or item.title
    )

    # read_video() and transcribe_video() record this; nothing may point past it.
    duration = item.metadata.get("duration_seconds")
    limit = int(duration) if duration else None
    timed = item.source_type in TIMED_TYPES
    carried = 0  # where the last chunk that had a stamp ended

    chunks = []
    for number, piece in enumerate(splitter.create_documents([item.content])):
        seconds, text = _times_in(piece.page_content)
        if not text:
            continue  # a chunk that was nothing but stamps has nothing to search

        # The same source always gives the same IDs, so re-indexing overwrites.
        chunk_id = str(uuid5(NAMESPACE_URL, f"{source}/{number}"))
        metadata = {
            **item.metadata,
            "source_type": item.source_type,
            "title": item.title,
            "chunk_id": chunk_id,
        }

        # Handle the audio and video timeline.
        if timed:
            if seconds:
                start, end = min(seconds), max(seconds)
                carried = end
            else:
                # Overlap and sentence cuts leave some chunks with no stamp of
                # their own. They carry on from the chunk before, so a hit
                # still points at a moment in the clip instead of nowhere.
                start = end = carried
            if limit is not None:
                start, end = min(start, limit), min(end, limit)
            metadata["start_time"] = start
            metadata["end_time"] = end

        chunks.append(Document(id=chunk_id, page_content=text, metadata=metadata))
    return chunks


# 1 chunk:
# [0:00-0:45] hi hello how are you
# [0:00-0:20] hi [0:22-0:34] hello [0:34-0:45] how are you
