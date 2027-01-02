from langfuse import Langfuse
from langfuse.langchain import CallbackHandler

from quizgecko.core.config import settings


def tracing_config(name: str, session_id: str | None = None) -> dict:
    """The LangChain config that sends a run to Langfuse, if its keys are set.

    Runs with the same session_id are grouped together: we pass the workspace
    ID, so one workspace's chat and generations read as one session.

    With no keys this answers with an empty config, which LangChain and
    LangGraph both accept, so the call runs exactly as it did untraced.
    """
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return {}

    # The handler finds the keys through the client this builds: it registers
    # itself as the default for its public key, and CallbackHandler looks the
    # client up by that key rather than being handed the secret.
    Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
    )

    # langfuse_session_id and langfuse_trace_name are read from metadata by the
    # handler and lifted onto the trace; run_name names the LangChain run
    # itself. Without the metadata name a trace is named after whichever
    # chain happened to start it.
    metadata: dict[str, str] = {"langfuse_trace_name": name}
    if session_id:
        metadata["langfuse_session_id"] = session_id

    return {
        "callbacks": [CallbackHandler(public_key=settings.langfuse_public_key)],
        "run_name": name,
        "metadata": metadata,
    }
