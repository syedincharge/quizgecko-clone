import json

import logging

import redis

from quizgecko.core.config import settings

logger = logging.getLogger(__name__)


def get_redis() -> redis.Redis:
    """A client for the chat cache. rediss:// in the URL turns TLS on."""
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        # One second is fine for a container on this machine and far too
        # little for a hosted instance: every slow round trip would look like
        # an outage and quietly cost the chat its memory.
        socket_connect_timeout=settings.redis_timeout_seconds,
        socket_timeout=settings.redis_timeout_seconds,
    )

def _key(workspace_id: str) -> str:
    return f"chat:{workspace_id}" # one chat per workspace

def load_history(workspace_id: str) ->list[tuple[str, str]]:
    """earlier messages, oldest first, as {role, text} for a Langchain prompt."""
    try:
        items = get_redis().lrange(_key(workspace_id), 0, -1)
    except redis.RedisError as error:
        logger.warning("Redis is not available: %s", error)
        return []
    logger.info("Loaded %d earlier messages from Redis", len(items))
    history = []
    for item in items:
        try:
            role, text = json.loads(item)
        except (ValueError, TypeError):
            # Written by an older version, or truncated. One unreadable turn
            # is not worth failing a question over.
            logger.warning("Skipping an unreadable entry in the chat memory")
            continue
        history.append((role, text))
    return history


def remember(workspace_id: str, question: str, answer: str) -> None:
    """Add one exchange to the chat's memory, and forget the oldest.

    Only the words are kept. The citations a chunk carries are written to
    Postgres, which is what /api/chat/history reads: this cache exists to let
    the next question be understood, not to be read back.
    """
    key = _key(workspace_id)
    try:
        with get_redis().pipeline() as pipe:  # sent together
            pipe.rpush(key, json.dumps(["human", question]), json.dumps(["ai", answer]))
            # Two entries per turn, newest last, so the oldest drop off the
            # front once the list is longer than the turns we keep.
            pipe.ltrim(key, -2 * settings.chat_memory_turns, -1)
            # Pushed forward on every turn, so a chat in use is not forgotten.
            pipe.expire(key, settings.chat_memory_minutes * 60)
            pipe.execute()
    except redis.RedisError as error:
        # Never fatal: the exchange is already in Postgres, and chat.py falls
        # back to reading it from there when this cache is empty.
        logger.warning("Redis is not available, so not remembered: %s", error)
        return
    logger.info("Exchange remembered in Redis")


# chat: lasdfh-afsgd
#  [
#    ["human", question],
#    ["ai", answer],
#    ["human", question],
#    ["ai", answer],
#    ["human", question],
#    ["ai", answer],
#    ["human", question],
#    ["ai", answer],
#
#  ]
