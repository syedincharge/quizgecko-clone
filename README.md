# quizgecko-clone

Turn a PDF, image, audio file or video into searchable learning material, then
generate an outline, a quiz or a mind map from it.

Everything goes through OpenRouter, so one API key covers text, vision,
transcription and embeddings. Chunks are stored in Qdrant, which runs locally
in Docker.

## How it works

```
file ──► read_file() ──► chunk_content() ──► Qdrant ──► retrieve() ──► answer / quiz / mind map
         extraction      1200-char chunks,   vectors   similarity
         per file type   timestamps kept               search
```

1. **Extraction** picks a reader from the file extension. A document or image
   is one request; audio is one per part; a video is a vision request plus a
   transcription per part.
2. **Chunking** splits the text at paragraph, line and sentence boundaries.
   Audio and video carry a clock, so their chunks keep `start_time` and
   `end_time` and a search hit points at a moment in the recording.
3. **Indexing** writes the chunks under a deterministic ID, so re-indexing the
   same file replaces its chunks instead of duplicating them.
4. **Generation** reads the whole workspace back and asks the model for a
   structured answer, validated against a Pydantic schema.

### Video

`read_video()` samples frames and interleaves them with transcribed speech on
one timeline, so a diagram on screen and the words spoken over it land in the
same chunk. Native mode (`native=True`) hands the whole clip to a model that
accepts video input instead. Both need `ffmpeg` and `ffprobe` on PATH.

## Setup

Requires Python 3.14, [uv](https://docs.astral.sh/uv/), Docker and ffmpeg.

```bash
uv sync
cp .env.example src/.env    # then add your OpenRouter key
docker compose up -d        # Qdrant on 127.0.0.1:6333
```

`.env.example` lists every model the project uses, what each one is for, and
what it costs. The Qdrant settings already match `docker-compose.yaml`, so a
local setup needs no changes there.

## Use it

```bash
# see what a file turns into, without paying: --plan calls no model
uv run python src/quizgecko/multimodal/examples/02_rag/chunck_material.py --plan

# index the sample files
uv run python src/quizgecko/multimodal/examples/02_rag/index_material.py

# ask a question about what is indexed
uv run python src/quizgecko/multimodal/examples/02_rag/ask_question.py "what is a Pod"

# build an outline, a quiz, or a mind map from the whole workspace
uv run python src/quizgecko/multimodal/examples/02_generation/create_blueprint.py
uv run python src/quizgecko/multimodal/examples/02_generation/generate_quiz.py 5
uv run python src/quizgecko/multimodal/examples/02_generation/generate_mind_map.py
```

Most examples take `--plan`, which reports which reader will run and what it
will cost before anything is billed. Every example's docstring lists its own
commands.

## Layout

| Path | What is in it |
| --- | --- |
| `core/` | Settings and the OpenRouter model factories |
| `multimodal/` | One reader per file type, plus `extractor.py` which dispatches on the extension |
| `ingestion/` | Chunking and the index-one-file pipeline |
| `rag/` | Qdrant store, retrieval, and cited answers |
| `generation/` | Blueprint, quiz and mind map, each a validated schema |
| `multimodal/examples/` | Runnable scripts, grouped by what they demonstrate |

## Tests

```bash
uv run pytest tests/ -q
```

The tests cover frame planning, which decides where a video is sampled. They
call no models and cost nothing.

## Notes

- `sample_data/video/` is not in the repository; the clips are gigabytes.
- The API key lives in `src/.env`, which `.gitignore` excludes.
