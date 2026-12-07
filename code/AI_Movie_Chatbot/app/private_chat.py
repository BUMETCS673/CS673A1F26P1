# AI-USAGE SUMMARY
# Author: Yuchen Xu (task owner); implementation prepared by OpenAI Codex
# Tools: OpenAI Codex, requested by Yuchen Xu
# AI-Assisted Areas: FV-100 parameterized PostgreSQL storage and retry handling
# Human Contributions: Yuchen Xu requested the storage task; task-owner review pending.
# Notes/Verification: tests/live_private_chat_storage.py against PostgreSQL.
# API integration: Ji Wu and OpenAI Codex added actor-scoped listing, the forward
# history cursor, and send status. The existing storage calls retain their contracts.
# Starter Kit alignment: Yuchen Xu/OpenAI Codex added sender-wide deduplication
# and the 2000-character limit; app/private_chat_storage.py exposes the new names.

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
MAX_MESSAGE_LENGTH = 2000


class ConversationNotFoundError(LookupError):
    """Missing conversation or nonparticipant: deliberately the same result."""


class MessageConflictError(ValueError):
    """A retry key was reused with different text. The original is unchanged."""


def _positive_id(value: int, maximum: int = 9_223_372_036_854_775_807) -> None:
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError("Invalid ID.")


def _user_id(value: int) -> None:
    _positive_id(value, 2_147_483_647)


def _conversation(cursor, conversation_id: int, user_id: int, *, lock_for_send: bool = False) -> dict:
    query = (
        "SELECT id, user_low_id, user_high_id, created_at FROM private_conversations "
        "WHERE id = %s AND (user_low_id = %s OR user_high_id = %s)"
    )
    if lock_for_send:
        # Allocate IDs in commit order within this chat so an `after` poll cannot
        # skip a lower ID that commits after a higher ID for the same chat.
        query += " FOR NO KEY UPDATE"
    cursor.execute(
        query,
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
            "SELECT c.id, c.user_low_id, c.user_high_id, c.created_at, "
            "(SELECT m.created_at FROM private_messages AS m WHERE m.conversation_id = c.id "
            " ORDER BY m.id DESC LIMIT 1) AS last_message_at "
            "FROM private_conversations AS c WHERE c.user_low_id = %s AND c.user_high_id = %s",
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


def list_conversations(user_id: int) -> list[dict]:
    """Return only the actor's conversations, most recently messaged first."""
    _user_id(user_id)
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            "SELECT c.id, c.user_low_id, c.user_high_id, c.created_at, "
            "latest.created_at AS last_message_at "
            "FROM private_conversations AS c LEFT JOIN LATERAL ("
            " SELECT m.id, m.created_at FROM private_messages AS m "
            " WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1"
            ") AS latest ON true "
            "WHERE c.user_low_id = %s OR c.user_high_id = %s "
            "ORDER BY latest.id DESC NULLS LAST, c.id DESC",
            (user_id, user_id),
        )
        return cursor.fetchall()


def save_message(
    conversation_id: int, sender_id: int, client_message_id: str | UUID, body: str,
) -> dict:
    """Store a message, or return the original on an identical retry.

    Key scope: (sender_id, client_message_id). A different body or conversation
    for that key raises MessageConflictError. Never replace the first message.
    """
    message, _ = save_message_with_status(conversation_id, sender_id, client_message_id, body)
    return message


def save_message_with_status(
    conversation_id: int, sender_id: int, client_message_id: str | UUID, body: str,
) -> tuple[dict, bool]:
    """Return the message and whether this request created it."""
    _positive_id(conversation_id)
    _user_id(sender_id)
    if not isinstance(body, str) or not body.strip() or len(body) > MAX_MESSAGE_LENGTH:
        raise ValueError("Message must contain 1 to 2000 characters and non-whitespace text.")
    if not isinstance(client_message_id, (str, UUID)):
        raise ValueError("client_message_id must be a UUID.")
    try:
        retry_id = UUID(str(client_message_id))
    except ValueError:
        raise ValueError("client_message_id must be a UUID.") from None

    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        _conversation(cursor, conversation_id, sender_id, lock_for_send=True)
        cursor.execute(
            "INSERT INTO private_messages (conversation_id, sender_id, client_message_id, body) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (sender_id, client_message_id) DO NOTHING "
            "RETURNING id, conversation_id, sender_id, client_message_id, body, created_at",
            (conversation_id, sender_id, retry_id, body),
        )
        row = cursor.fetchone()
        created = row is not None
        if not created:
            cursor.execute(
                "SELECT id, conversation_id, sender_id, client_message_id, body, created_at "
                "FROM private_messages WHERE sender_id = %s AND client_message_id = %s",
                (sender_id, retry_id),
            )
            row = cursor.fetchone()
        if row["conversation_id"] != conversation_id or row["body"] != body:
            raise MessageConflictError("Retry key already used for a different message or conversation.")
        row["client_message_id"] = str(row["client_message_id"])
        return row, created


def list_messages(
    conversation_id: int, user_id: int, limit: int = HISTORY_LIMIT,
    before_id: int | None = None, *, after_id: int | None = None,
) -> list[dict]:
    """Return a history page or the first unread page after a cursor, in ID order.

    Use before_id for older history or after_id for the next page of new messages.
    Missing conversations and outsiders raise the same ConversationNotFoundError.
    """
    _positive_id(conversation_id)
    _user_id(user_id)
    if type(limit) is not int or not 1 <= limit <= MAX_HISTORY_LIMIT:
        raise ValueError("History limit must be between 1 and 100.")
    if before_id is not None:
        _positive_id(before_id)
    if after_id is not None:
        if before_id is not None or type(after_id) is not int or not 0 <= after_id <= 9_223_372_036_854_775_807:
            raise ValueError("Invalid forward history cursor.")
    with get_connection() as connection, connection.cursor(row_factory=dict_row) as cursor:
        _conversation(cursor, conversation_id, user_id)
        query = (
            "SELECT id, conversation_id, sender_id, client_message_id, body, created_at "
            "FROM private_messages WHERE conversation_id = %s "
        )
        if after_id is not None:
            query += "AND id > %s ORDER BY id ASC LIMIT %s"
            params = (conversation_id, after_id, limit)
        else:
            query += "AND (%s::bigint IS NULL OR id < %s) ORDER BY id DESC LIMIT %s"
            params = (conversation_id, before_id, before_id, limit)
        cursor.execute(
            query, params,
        )
        rows = cursor.fetchall()
        for row in rows:
            row["client_message_id"] = str(row["client_message_id"])
        if after_id is None:
            rows.reverse()
        return rows
