from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from quizgecko.db.connection import get_connection

WORKSPACE_COLUMNS = "id, name, created_at"


def insert_workspace(workspace_id: UUID, name: str, token_hash: str) -> dict:
    with get_connection() as connection:
        return connection.execute(
            "INSERT INTO workspaces (id, name, access_token_hash) "
            f"VALUES (%s, %s, %s) RETURNING {WORKSPACE_COLUMNS}",
            (workspace_id, name, token_hash),
        ).fetchone()


def find_workspace(token_hash: str) -> dict | None:
    """The workspace this token opens, or None. Also records the visit."""
    with get_connection() as connection:
        return connection.execute(
            "UPDATE workspaces SET last_accessed_at = now() "
            f"WHERE access_token_hash = %s RETURNING {WORKSPACE_COLUMNS}",
            (token_hash,),
        ).fetchone()


def rename_workspace(workspace_id: UUID, name: str) -> dict | None:
    with get_connection() as connection:
        return connection.execute(
            f"UPDATE workspaces SET name = %s WHERE id = %s RETURNING {WORKSPACE_COLUMNS}",
            (name, workspace_id),
        ).fetchone()


# --- sources ------------------------------------------------------------------

SOURCE_COLUMNS = "id, filename, source_type, created_at"


def save_source(
    source_id: UUID,
    workspace_id: UUID,
    filename: str,
    source_type: str,
    storage_key: str,
) -> dict:
    """Add a source, or refresh it when the same file is uploaded again."""
    with get_connection() as connection:
        return connection.execute(
            "INSERT INTO sources "
            "(id, workspace_id, filename, source_type, storage_key) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE "
            "SET created_at = now(), storage_key = EXCLUDED.storage_key "
            f"RETURNING {SOURCE_COLUMNS}",
            (source_id, workspace_id, filename, source_type, storage_key),
        ).fetchone()


def find_source(source_id: UUID, workspace_id: UUID) -> dict | None:
    with get_connection() as connection:
        return connection.execute(
            f"SELECT {SOURCE_COLUMNS} FROM sources "
            "WHERE id = %s AND workspace_id = %s",
            (source_id, workspace_id),
        ).fetchone()


def list_sources(workspace_id: UUID) -> list[dict]:
    with get_connection() as connection:
        return connection.execute(
            f"SELECT {SOURCE_COLUMNS} FROM sources "
            "WHERE workspace_id = %s ORDER BY created_at",
            (workspace_id,),
        ).fetchall()


# --- chat ---------------------------------------------------------------------

def save_exchange(
    workspace_id: UUID, question: str, answer: str, sources: list[dict]
) -> None:
    """Save a question and its answer together, or neither."""
    insert = (
        "INSERT INTO chat_messages (id, workspace_id, role, content, sources) "
        "VALUES (%s, %s, %s, %s, %s)"
    )
    with get_connection() as connection:
        connection.execute(insert, (uuid4(), workspace_id, "user", question, Jsonb([])))
        connection.execute(
            insert, (uuid4(), workspace_id, "assistant", answer, Jsonb(sources))
        )

def list_messages(workspace_id: UUID) -> list[dict]:
    """The chat history, oldest first."""
    with get_connection() as connection:
        return connection.execute(
            "SELECT id, role, content, sources, created_at FROM chat_messages "
            "WHERE workspace_id = %s ORDER BY created_at",
            (workspace_id,),
        ).fetchall()


def recent_messages(workspace_id: UUID, limit: int) -> list[tuple[str, str]]:
    """The newest messages, oldest first, as (role, text) for a LangChain prompt."""
    with get_connection() as connection:
        rows = connection.execute(
            # The newest are wanted, but a prompt reads oldest first, so the
            # rows are reversed below. Where a question and its answer share a
            # timestamp, role keeps the answer after the question.
            "SELECT role, content FROM chat_messages WHERE workspace_id = %s "
            "ORDER BY created_at DESC, role LIMIT %s",
            (workspace_id, limit),
        ).fetchall()
    # The table stores "user" and "assistant"; a prompt wants "human" and "ai".
    return [
        ("human" if row["role"] == "user" else "ai", row["content"])
        for row in reversed(rows)
    ]


# --- artifacts: the quiz, the mind map and the blueprint ------------------------

ARTIFACT_COLUMNS = "id, title, content, created_at"

def save_artifact(
    workspace_id: UUID, artifact_type: str, title: str, content: dict
) -> dict:
    """Save it, replacing the workspace's earlier one of this type."""
    with get_connection() as connection:
        return connection.execute(
            "INSERT INTO artifacts (id, workspace_id, artifact_type, title, content) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (workspace_id, artifact_type) DO UPDATE "
            "SET title = EXCLUDED.title, content = EXCLUDED.content, "
            "created_at = now() "
            f"RETURNING {ARTIFACT_COLUMNS}",
            (uuid4(), workspace_id, artifact_type, title, Jsonb(content)),
        ).fetchone()


def find_artifact(workspace_id: UUID, artifact_type: str) -> dict | None:
    with get_connection() as connection:
        return connection.execute(
            f"SELECT {ARTIFACT_COLUMNS} FROM artifacts "
            "WHERE workspace_id = %s AND artifact_type = %s",
            (workspace_id, artifact_type),
        ).fetchone()


def delete_blueprint(workspace_id: UUID) -> None:
    """The material changed, so the outline of it is out of date."""
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM artifacts "
            "WHERE workspace_id = %s AND artifact_type = 'learning_blueprint'",
            (workspace_id,),
        )


# --- attachments: files kept as they are, with nothing extracted ---------------

ATTACHMENT_COLUMNS = "id, filename, content_type, size_bytes, created_at"


def save_attachment(
    attachment_id: UUID,
    workspace_id: UUID,
    filename: str,
    content_type: str,
    size_bytes: int,
    storage_key: str,
) -> dict:
    """Add a file, or refresh it when the same name is uploaded again."""
    with get_connection() as connection:
        return connection.execute(
            "INSERT INTO attachments "
            "(id, workspace_id, filename, content_type, size_bytes, storage_key) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE "
            "SET created_at = now(), storage_key = EXCLUDED.storage_key, "
            "content_type = EXCLUDED.content_type, size_bytes = EXCLUDED.size_bytes "
            f"RETURNING {ATTACHMENT_COLUMNS}",
            (attachment_id, workspace_id, filename, content_type, size_bytes, storage_key),
        ).fetchone()


def find_attachment(attachment_id: UUID, workspace_id: UUID) -> dict | None:
    """The workspace_id is part of the lookup, so no workspace can read another's."""
    with get_connection() as connection:
        return connection.execute(
            f"SELECT {ATTACHMENT_COLUMNS}, storage_key FROM attachments "
            "WHERE id = %s AND workspace_id = %s",
            (attachment_id, workspace_id),
        ).fetchone()


def list_attachments(workspace_id: UUID) -> list[dict]:
    with get_connection() as connection:
        return connection.execute(
            f"SELECT {ATTACHMENT_COLUMNS} FROM attachments "
            "WHERE workspace_id = %s ORDER BY created_at",
            (workspace_id,),
        ).fetchall()


def count_attachments(workspace_id: UUID) -> int:
    with get_connection() as connection:
        return connection.execute(
            "SELECT count(*) AS n FROM attachments WHERE workspace_id = %s",
            (workspace_id,),
        ).fetchone()["n"]


def delete_attachment(attachment_id: UUID, workspace_id: UUID) -> dict | None:
    """Remove the row and return it, so the caller knows which file to delete."""
    with get_connection() as connection:
        return connection.execute(
            "DELETE FROM attachments WHERE id = %s AND workspace_id = %s "
            "RETURNING id, filename, storage_key",
            (attachment_id, workspace_id),
        ).fetchone()
