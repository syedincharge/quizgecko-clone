"""Outline everything indexed in a workspace as topics and subtopics.

    # free: say what material the outline would be built from, call no model
    python src/quizgecko/multimodal/examples/02_generation/create_blueprint.py --plan

    # paid: one text request, whatever the workspace holds
    python src/quizgecko/multimodal/examples/02_generation/create_blueprint.py
    python src/quizgecko/multimodal/examples/02_generation/create_blueprint.py --json

    # another workspace
    python src/quizgecko/multimodal/examples/02_generation/create_blueprint.py --workspace demo

Index something first, or there is nothing to outline:

    python src/quizgecko/multimodal/examples/02_rag/index_material.py

The blueprint is the first generation step: generate_quiz.py and
generate_mind_map.py both build one before they do their own work. The cost
is one request however large the workspace is, because limit_chunks() samples
the material down to MAX_MATERIAL_CHARS before it is sent.
"""

import sys

from quizgecko.generation.blueprint import generate_blueprint
from quizgecko.generation.material import MAX_MATERIAL_CHARS
from quizgecko.ingestion.pipeline import DEFAULT_WORKSPACE
from quizgecko.rag.retriever import get_workspace_chunks

# Model replies contain curly quotes and dashes; Windows consoles default to
# cp1252 and would turn them into "?" or raise UnicodeEncodeError.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def parse_args(argv: list[str]) -> tuple[str, bool, bool]:
    """Return (workspace_id, plan_only, as_json), or explain what is wrong."""
    workspace = DEFAULT_WORKSPACE
    plan_only = "--plan" in argv
    as_json = "--json" in argv

    if "--workspace" in argv:
        position = argv.index("--workspace")
        if position + 1 >= len(argv):
            raise ValueError("--workspace needs a workspace id after it.")
        workspace = argv[position + 1]

    known = {"--plan", "--json", "--workspace", workspace}
    unknown = [word for word in argv if word not in known]
    if unknown:
        raise ValueError(f"Unknown option: {unknown[0]}")
    return workspace, plan_only, as_json


def describe_material(chunks: list) -> None:
    """What the model would be shown, grouped by the file it came from."""
    by_file: dict[str, list[int]] = {}
    for chunk in chunks:
        filename = chunk.metadata.get("filename", chunk.metadata.get("source_id", "?"))
        by_file.setdefault(filename, []).append(len(chunk.page_content))

    total = sum(sum(sizes) for sizes in by_file.values())
    print(f"{len(chunks)} chunks from {len(by_file)} sources, {total:,} characters")
    for filename, sizes in sorted(by_file.items()):
        print(f"  {filename}: {len(sizes)} chunks, {sum(sizes):,} characters")

    if total > MAX_MATERIAL_CHARS:
        # limit_chunks() keeps every Nth chunk rather than truncating, so the
        # outline still covers the end of the material, not only the start.
        print(
            f"\nOver the {MAX_MATERIAL_CHARS:,} character limit: "
            "the material will be sampled, not sent whole."
        )


def print_blueprint(blueprint) -> None:
    print(f"\n{blueprint.title}")
    for number, topic in enumerate(blueprint.topics, start=1):
        print(f"\n{number}. {topic.name}")
        print(f"   {topic.summary}")
        for letter, subtopic in zip("abcdefgh", topic.subtopics):
            print(f"   {letter}. {subtopic.name} - {subtopic.summary}")


def main() -> int:
    try:
        workspace, plan_only, as_json = parse_args(sys.argv[1:])
    except ValueError as error:
        print(error)
        print(__doc__)
        return 2

    try:
        # Reading the workspace is free: no model is called until the outline is.
        chunks = get_workspace_chunks(workspace)
    except RuntimeError as error:  # Qdrant unreachable or refusing
        print(error)
        return 1

    if not chunks:
        print(
            f"Workspace '{workspace}' has no material. Index some files first:\n"
            "  python src/quizgecko/multimodal/examples/02_rag/index_material.py"
        )
        return 1

    print(f"Workspace: {workspace}")
    describe_material(chunks)

    if plan_only:
        print("\n--plan: one text request would be sent. Nothing was billed.")
        return 0

    try:
        blueprint = generate_blueprint(chunks)
    except ValueError as error:  # no model configured, or no material left
        print(error)
        return 1

    if as_json:
        print(blueprint.model_dump_json(indent=2))
    else:
        print_blueprint(blueprint)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(130)
