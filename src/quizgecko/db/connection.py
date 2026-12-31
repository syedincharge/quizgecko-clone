from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from quizgecko.core.config import settings

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def get_connection() -> psycopg.Connection:
    return psycopg.connect(settings.database_url, row_factory=dict_row)


def _where() -> str:
    """Host, port and database from the URL, without the password in it.

    database_url carries the credentials, so it must never reach a log or an
    error message a user might paste somewhere.
    """
    info = conninfo_to_dict(settings.database_url)
    host = info.get("host", "localhost")
    port = info.get("port", "5432")
    return f"{host}:{port}/{info.get('dbname', '?')}"


def create_tables() -> None:
    """Create any missing table. Safe to run on every start.

    Every statement in schema.sql is CREATE ... IF NOT EXISTS, so this is a
    no-op once the database is set up.
    """
    schema = SCHEMA_FILE.read_text(encoding="utf-8")
    try:
        with get_connection() as connection:
            # The whole script goes in one execute(). Psycopg binds parameters
            # on the server, which allows only one statement per call -- but
            # with no parameters there is nothing to bind, and a script of
            # semicolon-separated statements runs as one. Leaving the `with`
            # commits it.
            connection.execute(schema)
    except psycopg.OperationalError as error:
        # Nothing answered, or it refused the connection. Point at the thing
        # that starts it rather than making the reader decode libpq's wording.
        raise RuntimeError(
            f"Cannot reach Postgres at {_where()}. Start it with: "
            "docker compose --env-file src/.env up -d"
        ) from error
