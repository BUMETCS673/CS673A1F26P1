# AI-USAGE SUMMARY
# Author: Yuchen Xu (task owner); implementation prepared by OpenAI Codex
# Tools: OpenAI Codex, requested by Yuchen Xu
# AI-Assisted Areas: Starter Kit storage interface, text responses and polling
# Human Contributions: Yuchen Xu requested alignment with the Starter Kit.
# Notes/Verification: tests/live_private_chat_storage.py; legacy API remains usable.

"""Daniel's Starter Kit interface, backed by PostgreSQL.

These are trusted server operations: the API must authenticate the actor and
check membership and current mutual follows before reading. The existing
private_chat module keeps actor-scoped calls used by the integrated PR #51.
"""

from uuid import UUID

from psycopg.rows import dict_row

from app import private_chat as _storage
from app.database import get_connection

HISTORY_LIMIT = _storage.HISTORY_LIMIT
MAX_HISTORY_LIMIT = _storage.MAX_HISTORY_LIMIT
MAX_MESSAGE_LENGTH = _storage.MAX_MESSAGE_LENGTH
ConversationNotFoundError = _storage.ConversationNotFoundError
MessageConflictError = _storage.MessageConflictError


def get_or_create_conversation(user_a: int, user_b: int) -> dict:
    """One conversation per sorted pair, including simultaneous opens."""
    return _storage.get_or_create_conversation(user_a, user_b)


def get_conversation(conversation_id: int) -> dict | None:
    """Load both participant IDs for the API permission check; missing means None."""
    _storage._positive_id(conversation_id)
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT c.id, c.user_low_id, c.user_high_id, c.created_at, "
            "(SELECT m.created_at FROM private_messages AS m WHERE m.conversation_id = c.id "
            " ORDER BY m.id DESC LIMIT 1) AS last_message_at "
            "FROM private_conversations AS c WHERE c.id = %s", (conversation_id,),
        )
        return cursor.fetchone()


def list_conversations(user_id: int) -> list[dict]:
    """Only this user's candidate rows, newest message first; API filters mutual follows."""
    return _storage.list_conversations(user_id)


def list_messages(
    conversation_id: int, after_id: int | None = None, limit: int = HISTORY_LIMIT,
) -> list[dict]:
    """Latest page without a cursor; earliest newer page with after_id, oldest first.

    Call only after the API has authorized access to this conversation. A page
    capped by limit must advance to the last returned ID, not the newest DB ID.
    """
    _storage._positive_id(conversation_id)
    if type(limit) is not int or not 1 <= limit <= MAX_HISTORY_LIMIT:
        raise ValueError("History limit must be between 1 and 100.")
    if after_id is not None and (type(after_id) is not int or not 0 <= after_id <= 9_223_372_036_854_775_807):
        raise ValueError("Invalid forward history cursor.")
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        query = (
            "SELECT id, conversation_id, sender_id, client_message_id, body AS text, created_at "
            "FROM private_messages WHERE conversation_id = %s "
        )
        if after_id is None:
            query += "ORDER BY id DESC LIMIT %s"
            params = (conversation_id, limit)
        else:
            query += "AND id > %s ORDER BY id ASC LIMIT %s"
            params = (conversation_id, after_id, limit)
        cursor.execute(query, params)
        rows = cursor.fetchall()
        for row in rows:
            row["client_message_id"] = str(row["client_message_id"])
        if after_id is None:
            rows.reverse()
        return rows


def add_message(
    conversation_id: int, sender_id: int, client_message_id: str | UUID, text: str,
) -> tuple[dict, bool]:
    """Return (Message with text, created); UUID scope is sender-wide."""
    row, created = _storage.save_message_with_status(conversation_id, sender_id, client_message_id, text)
    row["text"] = row.pop("body")
    return row, created
