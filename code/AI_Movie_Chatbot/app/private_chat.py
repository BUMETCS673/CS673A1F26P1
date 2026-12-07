# AI-USAGE SUMMARY
# Author: Yuchen Xu (task owner); implementation prepared by OpenAI Codex
# Tools: OpenAI Codex, requested by Yuchen Xu
# AI-Assisted Areas: FV-100 parameterized PostgreSQL storage and retry handling
# Human Contributions: Yuchen Xu requested the storage task; task-owner review pending.
# Notes/Verification: tests/live_private_chat.py against PostgreSQL.

"""Storage for two-person chat. This module does not register HTTP routes.

The API must obtain actor IDs from require_user and apply Ji's mutual-friend
policy before calling storage. Storage independently rejects nonparticipants.
Database/configuration errors propagate for the API's existing safe 503 handler.
"""

from uuid import UUID

from psycopg.rows import dict_row

from app.database import get_connection

HISTORY_LIMIT = 50
MAX_HISTORY_LIMIT = 100
MAX_MESSAGE_LENGTH = 4000


class ConversationNotFoundError(LookupError):
    """Missing conversation or nonparticipant: deliberately the same result."""


class MessageConflictError(ValueError):
    """A retry key was reused with different text. The original is unchanged."""


def _positive_id(value: int, maximum: int = 9_223_372_036_854_775_807) -> None:
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError("Invalid ID.")


def _user_id(value: int) -> None:
    _positive_id(value, 2_147_483_647)


def _conversation(cursor, conversation_id: int, user_id: int) -> dict:
    cursor.execute(
        "SELECT id, user_low_id, user_high_id, created_at FROM private_conversations "
        "WHERE id = %s AND (user_low_id = %s OR user_high_id = %s)",
        (conversation_id, user_id, user_id),
    )
    row = cursor.fetchone()
    if row is None:
        raise ConversationNotFoundError("Conversation not found.")
    return row


def get_or_create_conversation(user_id: int, friend_id: int) -> dict:
    """Return one persistent conversation for this pair, including concurrent opens.

    The caller must first authorize the pair as mutual friends. Missing users
    raise psycopg.ForeignKeyViolation; no partial conversation is committed.
    """
    _user_id(user_id)
    _user_id(friend_id)
    if user_id == friend_id:
        raise ValueError("A private conversation needs two different users.")
    low, high = sorted((user_id, friend_id))
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "INSERT INTO private_conversations (user_low_id, user_high_id) VALUES (%s, %s) "
            "ON CONFLICT (user_low_id, user_high_id) DO NOTHING",
            (low, high),
        )
        # A separate statement sees the winning transaction under READ COMMITTED.
        cursor.execute(
            "SELECT id, user_low_id, user_high_id, created_at FROM private_conversations "
            "WHERE user_low_id = %s AND user_high_id = %s",
            (low, high),
        )
        row = cursor.fetchone()
        if row is None:
            raise ConversationNotFoundError("Conversation not found.")
        return row


def get_conversation(conversation_id: int, user_id: int) -> dict:
    """Look up a conversation only for one of its participants."""
    _positive_id(conversation_id)
    _user_id(user_id)
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        return _conversation(cursor, conversation_id, user_id)


def save_message(
    conversation_id: int, sender_id: int, client_message_id: str | UUID, body: str,
) -> dict:
    """Store a message, or return the original on an identical retry.

    Key scope: (conversation_id, sender_id, client_message_id). A different body
    for that key raises MessageConflictError. Never replace the first message.
    """
    _positive_id(conversation_id)
    _user_id(sender_id)
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_MESSAGE_LENGTH:
        raise ValueError("Message must contain 1 to 4000 characters and non-whitespace text.")
    if not isinstance(client_message_id, (str, UUID)):
        raise ValueError("client_message_id must be a UUID.")
    try:
        retry_id = UUID(str(client_message_id))
    except ValueError:
        raise ValueError("client_message_id must be a UUID.") from None

    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        _conversation(cursor, conversation_id, sender_id)
        cursor.execute(
            "INSERT INTO private_messages (conversation_id, sender_id, client_message_id, body) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (conversation_id, sender_id, client_message_id) DO NOTHING",
            (conversation_id, sender_id, retry_id, body),
        )
        cursor.execute(
            "SELECT id, conversation_id, sender_id, client_message_id, body, created_at "
            "FROM private_messages "
            "WHERE conversation_id = %s AND sender_id = %s AND client_message_id = %s",
            (conversation_id, sender_id, retry_id),
        )
        row = cursor.fetchone()
        if row["body"] != body:
            raise MessageConflictError("Retry key already used for a different message.")
        row["client_message_id"] = str(row["client_message_id"])
        return row


def list_messages(
    conversation_id: int, user_id: int, limit: int = HISTORY_LIMIT,
    before_id: int | None = None,
) -> list[dict]:
    """Return the newest page in ascending ID order, optionally before an older ID.

    Use the first returned ID as before_id to load the previous page. An empty
    conversation returns []; missing conversations and outsiders raise the same
    ConversationNotFoundError. This is history loading, not a polling interface.
    """
    _positive_id(conversation_id)
    _user_id(user_id)
    if type(limit) is not int or not 1 <= limit <= MAX_HISTORY_LIMIT:
        raise ValueError("History limit must be between 1 and 100.")
    if before_id is not None:
        _positive_id(before_id)
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        _conversation(cursor, conversation_id, user_id)
        cursor.execute(
            "SELECT id, conversation_id, sender_id, client_message_id, body, created_at "
            "FROM private_messages WHERE conversation_id = %s "
            "AND (%s::bigint IS NULL OR id < %s) ORDER BY id DESC LIMIT %s",
            (conversation_id, before_id, before_id, limit),
        )
        rows = cursor.fetchall()
        for row in rows:
            row["client_message_id"] = str(row["client_message_id"])
        return list(reversed(rows))
