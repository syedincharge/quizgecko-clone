import logging
import operator
from typing import Annotated, Literal, TypedDict

from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_qdrant import QdrantVectorStore
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict

from quizgecko.core.llm import get_structured_model
from quizgecko.generation.blueprint import LearningBlueprint, generate_blueprint
from quizgecko.generation.material import format_material, limit_chunks
from quizgecko.generation.mind_map import MindMap, generate_mind_map
from quizgecko.generation.quiz import InvalidArtifactError, Quiz, generate_quiz
from quizgecko.rag.retriever import get_workspace_chunks

logger = logging.getLogger(__name__)

ArtifactType = Literal["quiz", "mind_map"]
ARTIFACT_TYPES = ["quiz", "mind_map"]
MAX_ATTEMPTS = 2  # the first try plus one regeneration

REVIEW_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Review a generated quiz against the material it came from. Approve it "
            "unless it states something the material does not support or that is "
            "wrong. It is short, so it need not cover everything. List each real "
            "error briefly.",
        ),
        ("human", "Material:\n{material}\n\nGenerated:\n{artifact}"),
    ]
)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approved: bool
    errors: list[str]


class ArtifactResult(BaseModel):
    """One artifact, or why there is none."""

    artifact: Quiz | MindMap | None = None
    error: str | None = None


class WorkflowState(TypedDict, total=False):
    workspace_id: str
    artifact_types: list[ArtifactType]
    options: dict  # quiz options: question_count, difficulty
    store: QdrantVectorStore | None  # None means the real Qdrant
    blueprint: LearningBlueprint
    chunks: list[Document]
    quiz: Quiz | None
    mind_map: MindMap | None
    quiz_attempts: int
    # {"quiz": "why it failed"}. The quiz and mind map run in parallel and both
    # write here, so their updates are merged with `|`. "" means no error.
    errors: Annotated[dict[str, str], operator.or_]

# Nodes and Edges

def research(state: WorkflowState) -> WorkflowState:
    """Gather the material and outline it. The quiz and mind map share it."""
    # The API has already read the chunks to find the blueprint, so it passes
    # them in. Reading them again here would scroll the whole workspace twice
    # for one request. A caller with nothing to pass gets them fetched.
    chunks = state.get("chunks") or get_workspace_chunks(
        state["workspace_id"], state.get("store")
    )
    if not chunks:
        # Every generator calls limit_chunks, which raises on an empty list
        # from deep inside the prompt building. Say it here instead.
        raise ValueError(
            f"Workspace {state['workspace_id']} has no indexed material. "
            "Upload a file first."
        )
    logger.info("[research] %d chunks", len(chunks))
    # The API passes in a saved blueprint; otherwise make one now.
    blueprint = state.get("blueprint") or generate_blueprint(chunks)
    return {"chunks": chunks, "blueprint": blueprint}


def create_quiz(state: WorkflowState) -> WorkflowState:
    """Generate the quiz, telling the model what was wrong last time."""
    guidance = ""
    last_error = state.get("errors", {}).get("quiz")
    if last_error:
        guidance = f"Fix these errors from the last attempt:\n{last_error}"
    attempts = state.get("quiz_attempts", 0) + 1
    logger.info("[create_quiz] attempt %d of %d", attempts, MAX_ATTEMPTS)

    try:
        # ** passes the options, such as question_count, as named arguments.
        quiz = generate_quiz(
            state["blueprint"], state["chunks"], guidance=guidance, **state["options"]
        )
    except InvalidArtifactError as error:  # bad output: worth another try
        logger.info("[create_quiz] the output was not valid")
        return {"quiz": None, "errors": {"quiz": str(error)}, "quiz_attempts": attempts}
    except Exception as error:  # for example, the provider is down: do not retry
        return failed("quiz", error)
    return {"quiz": quiz, "errors": {"quiz": ""}, "quiz_attempts": attempts}


def review_quiz(state: WorkflowState) -> WorkflowState:
    """Ask a model whether the material supports the quiz."""
    if state["quiz"] is None:  # nothing was generated
        return {}
    logger.info("[review_quiz] checking the quiz against the material")
    try:
        chain = REVIEW_PROMPT | get_structured_model(Review)
        review = chain.invoke(
            {
                "material": format_material(limit_chunks(state["chunks"])),
                "artifact": state["quiz"].model_dump_json(),
            }
        )
    except Exception as error:
        return failed("quiz", error)
    if review.approved:
        logger.info("[review_quiz] approved")
        return {}
    errors = "\n".join(review.errors) or "The reviewer rejected it."
    logger.info("[review_quiz] rejected: %s", errors)
    return {"errors": {"quiz": errors}}


def create_mind_map(state: WorkflowState) -> WorkflowState:
    logger.info("[create_mind_map] drawing from the blueprint")
    try:
        mind_map = generate_mind_map(state["blueprint"])
        logger.info("[create_mind_map] done")
        return {"mind_map": mind_map}
    except Exception as error:
        return failed("mind_map", error)


def failed(name: ArtifactType, error: Exception) -> WorkflowState:
    """Record an error that another attempt would not fix."""
    logger.error("The %s failed: %s", name, error)
    update = {name: None, "errors": {name: f"{type(error).__name__}: {error}"}}
    if name == "quiz":
        update["quiz_attempts"] = MAX_ATTEMPTS
    return update


def choose_artifacts(state: WorkflowState) -> list[str]:
    """Returning several node names runs them in parallel."""
    return [f"create_{name}" for name in state["artifact_types"]]


def retry_or_end(state: WorkflowState) -> str:
    if state["errors"]["quiz"] and state["quiz_attempts"] < MAX_ATTEMPTS:
        logger.info("[retry] sending the errors back to create_quiz")
        return "create_quiz"
    return END


def build_graph():
    graph = StateGraph(WorkflowState)
    graph.add_node("research", research)
    graph.add_node("create_quiz", create_quiz)
    graph.add_node("review_quiz", review_quiz)
    graph.add_node("create_mind_map", create_mind_map)

    graph.add_edge(START, "research")
    graph.add_conditional_edges(
        "research", choose_artifacts, ["create_quiz", "create_mind_map"]
    )
    graph.add_edge("create_quiz", "review_quiz")
    graph.add_conditional_edges("review_quiz", retry_or_end, ["create_quiz", END])
    graph.add_edge("create_mind_map", END)
    return graph.compile()


def run_workflow(
    workspace_id: str,
    artifact_types: list[ArtifactType],
    options: dict | None = None,
    store: QdrantVectorStore | None = None,
    blueprint: LearningBlueprint | None = None,
    config: dict | None = None,
    chunks: list[Document] | None = None,
) -> dict[str, ArtifactResult]:
    """Generate the requested artifacts. Saving them is up to the caller.
    Pass `chunks` and `blueprint` when the caller already has them, as the
    API does: the graph then makes no call it does not need.
    """
    requested = list(dict.fromkeys(artifact_types))  # asking twice makes it once
    if not requested or not set(requested) <= set(ARTIFACT_TYPES):
        raise ValueError(f"Choose from {ARTIFACT_TYPES}, not {artifact_types}.")

    final = build_graph().invoke(
        {
            "workspace_id": workspace_id,
            "artifact_types": requested,
            "options": options or {},
            "store": store,
            "blueprint": blueprint,
            "chunks": chunks,
        },
        config=config
    )

    results = {}
    for name in requested:
        error = final.get("errors", {}).get(name)
        if error:
            results[name] = ArtifactResult(error=error)
        else:
            results[name] = ArtifactResult(artifact=final[name])
    return results
