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
cp .env.example src/.env                    # then add your OpenRouter key
docker compose --env-file src/.env up -d    # Qdrant, Postgres, MinIO, Redis

# Qdrant and Redis can be hosted instead: put their addresses and keys in
# src/.env and start only what still runs here.
docker compose --env-file src/.env up -d postgres minio
```

`.env.example` lists every model the project uses, what each one is for, and
what it costs. The Qdrant, Postgres and MinIO settings already match
`docker-compose.yaml`, so a local setup needs no changes there.

**Use `--env-file src/.env`.** Compose interpolates `${...}` from a `.env`
beside `docker-compose.yaml`, and this project keeps its env at `src/.env`.
Without the flag the containers start on the fallbacks written into
`docker-compose.yaml` while the app reads `src/.env`; change a credential and
the two no longer agree, so MinIO answers boto3 with `SignatureDoesNotMatch`.

| Service | Port | What it holds |
| --- | --- | --- |
| Qdrant | 6333 | Chunk vectors and their metadata |
| Postgres | 5432 | Application records |
| MinIO | 9000 (API), 9001 (console) | The uploaded files the chunks came from |

All three bind to `127.0.0.1` only, so nothing is exposed to the network.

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

## Bring your own video

`sample_data/video/` is in the repository but empty. The clips it held are
gigabytes, and GitHub blocks a plain file over 100 MiB, caps Git LFS at 2 GB
on Free and Pro, and rejects a push over 2 GB, so no setting makes one
pushable. The folder is tracked so the path exists after a clone.

Drop an `.mp4`, `.mov`, `.mpeg` or `.mpg` in it and point an example at
it. (`.webm` is read as audio, not video: the extension is in both sets
and `extractor.py` gives it to the audio reader, which does not sample
frames a container may not have.)

```bash
uv run python src/quizgecko/multimodal/examples/02_rag/chunck_material.py sample_data/video/your-clip.mp4 --plan
```

A long recording costs real money to read in full, so cut a short test clip
first. This takes 90 seconds starting at 8 minutes, scaled down:

```bash
ffmpeg -ss 480 -t 90 -i your-recording.mp4 -vf scale=854:-2 -crf 28 sample_data/video/clip90.mp4
```

Reading that costs cents instead of dollars, and `--plan` tells you what a
file will cost before anything is billed.

## Notes

- The API key lives in `src/.env`, which `.gitignore` excludes.
- `ffmpeg` and `ffprobe` must be installed for anything that reads a local
  video. `video.py` also checks the usual Windows install locations, so a
  winget or Chocolatey install works without touching PATH.
