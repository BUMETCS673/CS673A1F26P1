# Authors: Jibek Kelgenbaeva
# Tools and AI Contribution: ChatGPT 90%
# AI-Assisted Areas: Private messaging logic, authorization,
# PostgreSQL queries, and duplicate message prevention (FV-100).
# Human Contributions: Jibek Kelgenbaeva: feature requirements,
# acceptance criteria, and implementation scope.
# Notes/Verification: All four original Chat unit tests passed.
# PostgreSQL integration verified through three-account localhost
# testing, including message persistence, authorization,
# duplicate prevention, and conversation listing.

from datetime import datetime, timezone


# Original Lab 3 implementation for unit testing.
class Chat:

    def __init__(self, sender, receiver):
        self.participants = {sender, receiver}
        self.messages = []

    def authorize(self, user):
        if user not in self.participants:
            raise PermissionError('Access denied')

    def send(self, user, text):
        self.authorize(user)

        if not text.strip():
            raise ValueError('Message cannot be blank')

        message = {
            'sender': user,
            'text': text,
            'timestamp': datetime.now(timezone.utc)
        }

        self.messages.append(message)
        return message.copy()

    def history(self, user):
        self.authorize(user)
        return [message.copy() for message in self.messages]


# FV-100: Open or retrieve a conversation between mutual followers.
def open_conversation(user_id, friend_id):
    from app.database import get_connection
    from psycopg.rows import dict_row

    if user_id == friend_id:
        raise ValueError('Cannot message yourself')

    # Store participant IDs in a consistent order.
    user_one = min(user_id, friend_id)
    user_two = max(user_id, friend_id)

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:

            # Both users must follow each other.
            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM user_follows
                WHERE (follower_id = %s AND followed_id = %s)
                   OR (follower_id = %s AND followed_id = %s)
                """,
                (user_id, friend_id, friend_id, user_id)
            )

            if cursor.fetchone()['total'] != 2:
                raise PermissionError('Users must follow each other')

            # Create a conversation if one does not already exist.
            cursor.execute(
                """
                INSERT INTO friend_conversations
                    (user_one_id, user_two_id)
                VALUES (%s, %s)
                ON CONFLICT (user_one_id, user_two_id)
                DO NOTHING
                """,
                (user_one, user_two)
            )

            # Retrieve the existing or newly created conversation.
            cursor.execute(
                """
                SELECT *
                FROM friend_conversations
                WHERE user_one_id = %s
                  AND user_two_id = %s
                """,
                (user_one, user_two)
            )

            return cursor.fetchone()


# Verify that the signed-in user belongs to the conversation.
def authorize_conversation(cursor, conversation_id, user_id):

    cursor.execute(
        """
        SELECT id
        FROM friend_conversations
        WHERE id = %s
          AND (user_one_id = %s OR user_two_id = %s)
        """,
        (conversation_id, user_id, user_id)
    )

    if cursor.fetchone() is None:
        raise PermissionError('Access denied')


# Save a private message in PostgreSQL.
def send_message(conversation_id, user_id, text, client_message_id):
    from app.database import get_connection
    from psycopg.rows import dict_row

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:

            authorize_conversation(
                cursor, conversation_id, user_id
            )

            # Reject blank messages and messages exceeding the limit.
            if not text.strip():
                raise ValueError('Message cannot be blank')

            if len(text) > 2000:
                raise ValueError('Message is too long')

            # Repeated requests with the same client message ID
            # must not create duplicate messages.
            cursor.execute(
                """
                INSERT INTO friend_messages
                    (conversation_id, sender_id,
                     message_text, client_message_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT
                    (conversation_id, sender_id, client_message_id)
                DO NOTHING
                """,
                (conversation_id, user_id, text, client_message_id)
            )

            # Return the stored message, including its timestamp.
            cursor.execute(
                """
                SELECT *
                FROM friend_messages
                WHERE conversation_id = %s
                  AND sender_id = %s
                  AND client_message_id = %s
                """,
                (conversation_id, user_id, client_message_id)
            )

            return cursor.fetchone()


# Retrieve private message history in chronological order.
def get_messages(conversation_id, user_id):
    from app.database import get_connection
    from psycopg.rows import dict_row

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:

            authorize_conversation(
                cursor, conversation_id, user_id
            )

            cursor.execute(
                """
                SELECT
                    m.id,
                    m.conversation_id,
                    m.sender_id,
                    u.username AS sender,
                    m.message_text,
                    m.created_at
                FROM friend_messages AS m
                JOIN users AS u ON m.sender_id = u.id
                WHERE m.conversation_id = %s
                ORDER BY m.created_at, m.id
                """,
                (conversation_id,)
            )

            return cursor.fetchall()

# FV-100: Retrieve only conversations belonging to the signed-in user.
def list_conversations(user_id):
    from app.database import get_connection
    from psycopg.rows import dict_row

    with get_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cursor:

            # Retrieve conversations where the user is a participant.
            cursor.execute(
                """
                SELECT
                    c.id,
                    c.created_at,
                    u.id AS friend_id,
                    u.username,
                    u.display_name
                FROM friend_conversations AS c
                JOIN users AS u
                    ON u.id = CASE
                        WHEN c.user_one_id = %s
                        THEN c.user_two_id
                        ELSE c.user_one_id
                    END
                WHERE c.user_one_id = %s
                   OR c.user_two_id = %s
                ORDER BY c.created_at DESC, c.id DESC
                """,
                (user_id, user_id, user_id)
            )

            return cursor.fetchall()