# AI-USAGE SUMMARY
# Author: Yuchen Xu (task owner); tests prepared by OpenAI Codex
# Tools: OpenAI Codex, requested by Yuchen Xu
# AI-Assisted Areas: PostgreSQL migration, concurrency, retry and isolation tests
# Human Contributions: Yuchen Xu requested implementation; task-owner review pending.
# Notes/Verification: run with all migrations applied; CI discovers live_*.py.

"""FV-100 storage acceptance checks against real PostgreSQL, without HTTP routes.

From AI_Movie_Chatbot, with DB_* set:
python -m unittest discover -s tests -p live_private_chat.py -v
Only generated fixture accounts and an isolated migration-test schema are removed.
Mutual-friend policy and API authentication require separate integration tests.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
from threading import Barrier
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from app import private_chat as storage
from app.database import get_connection

DATABASE = Path(__file__).resolve().parents[2] / "User_Database"


class LivePrivateChatTests(unittest.TestCase):
    def setUp(self):
        self.users = []
        self.addCleanup(self.delete_accounts)
        with get_connection() as connection:
            for label in ("alice", "bob", "charlie"):
                username = f"private_{label}_{secrets.token_hex(6)}"
                row = connection.execute(
                    "INSERT INTO users (username, email) VALUES (%s, %s) RETURNING id",
                    (username, f"{username}@example.com"),
                ).fetchone()
                self.users.append(row[0])
        self.alice, self.bob, self.charlie = self.users

    def delete_accounts(self):
        with get_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = ANY(%s)", (self.users,))

    def conversation(self):
        return storage.get_or_create_conversation(self.alice, self.bob)["id"]

    def test_reverse_open_reuses_one_conversation(self):
        first = storage.get_or_create_conversation(self.alice, self.bob)
        self.assertEqual(first, storage.get_or_create_conversation(self.bob, self.alice))
        self.assertEqual(first["user_low_id"], min(self.alice, self.bob))
        with get_connection() as connection:
            count = connection.execute(
                "SELECT count(*) FROM private_conversations WHERE user_low_id = %s AND user_high_id = %s",
                (min(self.alice, self.bob), max(self.alice, self.bob)),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_simultaneous_opens_reuse_one_conversation(self):
        barrier = Barrier(4)

        def open_pair(index):
            barrier.wait(timeout=10)
            pair = (self.alice, self.bob) if index % 2 else (self.bob, self.alice)
            return storage.get_or_create_conversation(*pair)["id"]

        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(open_pair, range(4)))
        self.assertEqual(len(set(ids)), 1)

    def test_both_senders_and_history_persist_across_connections(self):
        conversation_id = self.conversation()
        self.assertEqual(storage.list_messages(conversation_id, self.alice), [])
        text = "一起去吗？ <script>alert('x')</script> '); DROP TABLE users; --"
        first = storage.save_message(conversation_id, self.alice, uuid4(), text)
        second = storage.save_message(conversation_id, self.bob, str(uuid4()), "Yes!")
        expected = [first, second]
        for user in (self.alice, self.bob):
            self.assertEqual(storage.list_messages(conversation_id, user), expected)
            self.assertEqual(storage.get_conversation(conversation_id, user)["id"], conversation_id)
        self.assertIsInstance(first["client_message_id"], str)
        self.assertIsNotNone(first["created_at"].tzinfo)

    def test_retry_returns_original_id_and_timestamp(self):
        conversation_id, key = self.conversation(), uuid4()
        first = storage.save_message(conversation_id, self.alice, key, "Meet at six")
        self.assertEqual(first, storage.save_message(conversation_id, self.alice, str(key), "Meet at six"))
        self.assertEqual(storage.list_messages(conversation_id, self.bob), [first])

    def test_simultaneous_retries_store_one_message(self):
        conversation_id, key = self.conversation(), uuid4()
        barrier = Barrier(4)

        def send(_):
            barrier.wait(timeout=10)
            return storage.save_message(conversation_id, self.alice, key, "One message")

        with ThreadPoolExecutor(max_workers=4) as pool:
            messages = list(pool.map(send, range(4)))
        self.assertTrue(all(message == messages[0] for message in messages))
        self.assertEqual(storage.list_messages(conversation_id, self.bob), [messages[0]])

    def test_changed_body_on_retry_does_not_overwrite(self):
        conversation_id, key = self.conversation(), uuid4()
        original = storage.save_message(conversation_id, self.alice, key, "Original")
        with self.assertRaises(storage.MessageConflictError):
            storage.save_message(conversation_id, self.alice, key, "Changed")
        self.assertEqual(storage.list_messages(conversation_id, self.alice), [original])

    def test_retry_keys_are_scoped_to_sender_and_conversation(self):
        conversation_id, key = self.conversation(), uuid4()
        another = storage.get_or_create_conversation(self.alice, self.charlie)["id"]
        messages = [
            storage.save_message(conversation_id, self.alice, key, "A"),
            storage.save_message(conversation_id, self.bob, key, "B"),
            storage.save_message(another, self.alice, key, "C"),
        ]
        self.assertEqual(len({message["id"] for message in messages}), 3)

    def test_third_account_cannot_lookup_read_or_send(self):
        conversation_id = self.conversation()
        original = storage.save_message(conversation_id, self.alice, uuid4(), "Private")
        operations = (
            lambda cid: storage.get_conversation(cid, self.charlie),
            lambda cid: storage.list_messages(cid, self.charlie),
            lambda cid: storage.save_message(cid, self.charlie, uuid4(), "Intrusion"),
        )
        for operation in operations:
            errors = []
            for cid in (conversation_id, 9_223_372_036_854_775_807):
                with self.assertRaises(storage.ConversationNotFoundError) as caught:
                    operation(cid)
                errors.append(str(caught.exception))
            self.assertEqual(errors[0], errors[1])
        self.assertEqual(storage.list_messages(conversation_id, self.bob), [original])

    def test_history_pages_are_oldest_first_without_overlap(self):
        conversation_id = self.conversation()
        messages = [storage.save_message(conversation_id, self.alice, uuid4(), str(i)) for i in range(7)]
        newest = storage.list_messages(conversation_id, self.bob, limit=3)
        older = storage.list_messages(conversation_id, self.bob, limit=3, before_id=newest[0]["id"])
        oldest = storage.list_messages(conversation_id, self.bob, limit=3, before_id=older[0]["id"])
        self.assertEqual(oldest + older + newest, messages)

    def test_default_history_limit(self):
        conversation_id = self.conversation()
        with get_connection() as connection:
            for number in range(storage.HISTORY_LIMIT + 2):
                connection.execute(
                    "INSERT INTO private_messages (conversation_id, sender_id, client_message_id, body) "
                    "VALUES (%s, %s, %s, %s)",
                    (conversation_id, self.alice, uuid4(), str(number)),
                )
        messages = storage.list_messages(conversation_id, self.alice)
        self.assertEqual(len(messages), storage.HISTORY_LIMIT)
        self.assertEqual(messages[0]["body"], "2")

    def test_invalid_inputs_leave_empty_history(self):
        conversation_id = self.conversation()
        for text in ("", " \n\t", "x" * 4001, None):
            with self.subTest(text_type=type(text).__name__), self.assertRaises(ValueError):
                storage.save_message(conversation_id, self.alice, uuid4(), text)
        for key in ("not-a-uuid", None, 123):
            with self.subTest(key=key), self.assertRaises(ValueError):
                storage.save_message(conversation_id, self.alice, key, "Hi")
        for limit in (0, 101, True, "10"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                storage.list_messages(conversation_id, self.alice, limit=limit)
        with self.assertRaises(ValueError):
            storage.get_or_create_conversation(self.alice, self.alice)
        for user_id in (0, -1, True, "1", 2_147_483_648):
            with self.subTest(user_id=user_id), self.assertRaises(ValueError):
                storage.get_or_create_conversation(user_id, self.bob)
        self.assertEqual(storage.list_messages(conversation_id, self.alice), [])
        maximum = "好" * 4000
        self.assertEqual(storage.save_message(conversation_id, self.alice, uuid4(), maximum)["body"], maximum)

    def test_database_constraints_reject_invalid_pairs_and_missing_users(self):
        self.conversation()
        for pair in ((self.alice, self.alice), (max(self.alice, self.bob), min(self.alice, self.bob))):
            with self.subTest(pair=pair), self.assertRaises(psycopg.errors.CheckViolation):
                with get_connection() as connection:
                    connection.execute(
                        "INSERT INTO private_conversations (user_low_id, user_high_id) VALUES (%s, %s)", pair,
                    )
        with self.assertRaises(psycopg.errors.ForeignKeyViolation):
            storage.get_or_create_conversation(self.alice, 2_147_483_647)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            with get_connection() as connection:
                connection.execute(
                    "INSERT INTO private_conversations (user_low_id, user_high_id) VALUES (%s, %s)",
                    (min(self.alice, self.bob), max(self.alice, self.bob)),
                )

    def test_account_deletion_cascades_without_touching_other_pairs(self):
        conversation_id = self.conversation()
        other_id = storage.get_or_create_conversation(self.bob, self.charlie)["id"]
        storage.save_message(conversation_id, self.bob, uuid4(), "With Alice")
        other_message = storage.save_message(other_id, self.bob, uuid4(), "With Charlie")
        with get_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (self.alice,))
        with self.assertRaises(storage.ConversationNotFoundError):
            storage.get_conversation(conversation_id, self.bob)
        with get_connection() as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM private_messages WHERE conversation_id = %s", (conversation_id,),
            ).fetchone()[0], 0)
        self.assertEqual(storage.list_messages(other_id, self.charlie), [other_message])


class PrivateChatUpgradeTests(unittest.TestCase):
    def test_repeatable_upgrade_preserves_existing_and_new_data(self):
        # Build an actual pre-006 schema without modifying the developer's tables.
        schema = "private_upgrade_" + secrets.token_hex(8)
        with get_connection() as connection:
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        self.addCleanup(self.drop_schema, schema)
        with get_connection() as connection:
            connection.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(schema)))
            connection.execute((DATABASE / "init.sql").read_text())
            for migration in sorted((DATABASE / "migrations").glob("*.sql")):
                if migration.name < "006_private_chat.sql":
                    connection.execute(migration.read_text())
            connection.execute("UPDATE users SET display_name = 'Existing name', "
                               "password_hash = 'existing hash', activity_preferences = ARRAY['Music'] WHERE id = 1")
            connection.execute("INSERT INTO user_follows (follower_id, followed_id) VALUES (1, 2), (2, 1)")
            connection.execute("INSERT INTO user_sessions (token_hash, user_id, expires_at) "
                               "VALUES (%s, 1, now() + interval '1 day')", ("a" * 64,))
            connection.execute("INSERT INTO chat_messages (user_id, request_text, reply) VALUES (1, 'music', '{}'::jsonb)")
            connection.execute("INSERT INTO user_plans (user_id, event_id) VALUES (1, 'old-plan')")
            tables = ("users", "user_sessions", "user_follows", "chat_messages", "user_plans")

            def snapshot():
                return {table: connection.execute(
                    sql.SQL("SELECT * FROM {} ORDER BY 1, 2").format(sql.Identifier(table)),
                ).fetchall() for table in tables}

            before = snapshot()
            migration = (DATABASE / "migrations" / "006_private_chat.sql").read_text()
            connection.execute(migration)
            cid = connection.execute(
                "INSERT INTO private_conversations (user_low_id, user_high_id) VALUES (1, 2) RETURNING id",
            ).fetchone()[0]
            message = connection.execute(
                "INSERT INTO private_messages (conversation_id, sender_id, client_message_id, body) "
                "VALUES (%s, 1, %s, 'Keep this too') RETURNING *", (cid, uuid4()),
            ).fetchone()
            connection.execute(migration)
            self.assertEqual(snapshot(), before)
            self.assertEqual(connection.execute("SELECT * FROM private_messages").fetchall(), [message])
            self.assertEqual(connection.execute("SELECT count(*) FROM private_conversations").fetchone()[0], 1)

    def drop_schema(self, schema):
        with get_connection() as connection:
            connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


if __name__ == "__main__":
    unittest.main()
