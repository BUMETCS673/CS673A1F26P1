# AI-USAGE SUMMARY
# Author: Ji Wu (FV-100 integration)
# Tool: OpenAI Codex
# Overall AI Contribution: Codex drafted the PostgreSQL-backed HTTP regression.
# AI-Assisted Areas: Three-account fixture, history and retry checks, and session enforcement.
# Human Contributions: Ji Wu supplied the integration and three-account acceptance criteria.
# Notes/Verification: Discovered automatically by the Python live database CI job.

"""Verify the real private-chat router, sessions, follows, and PostgreSQL storage."""

import secrets
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from app.database import get_connection
from app.main import create_app

CHATS = "/api/private-chats"
NOT_FOUND = {"detail": "Private chat not found."}


class LivePrivateChatApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.alice, self.alice_id = self.account("alice")
        self.bob, self.bob_id = self.account("bob")
        self.charlie, self.charlie_id = self.account("charlie")

    def account(self, name):
        client = TestClient(self.app)
        self.addCleanup(client.close)
        username = f"chat_api_{name}_{secrets.token_hex(4)}"
        password = "test account password"
        created = client.post("/api/auth/register", json={
            "username": username, "email": f"{username}@example.com", "display_name": name.title(),
            "password": password, "activity_preferences": ["Music"],
        })
        self.assertEqual(created.status_code, 201, created.text)
        user_id = created.json()["id"]
        self.addCleanup(self.delete_account, user_id)
        login = client.post("/api/auth/login", json={"username": username, "password": password})
        self.assertEqual(login.status_code, 200, login.text)
        return client, user_id

    @staticmethod
    def delete_account(user_id):
        with get_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (user_id,))

    def follow(self, client, peer_id):
        result = client.put(f"/api/following/{peer_id}")
        self.assertEqual(result.status_code, 204, result.text)

    @staticmethod
    def open_chat(client, peer_id):
        return client.post(CHATS, json={"friend_id": peer_id})

    def open_pair(self):
        self.follow(self.alice, self.bob_id)
        self.follow(self.bob, self.alice_id)
        created = self.open_chat(self.alice, self.bob_id)
        self.assertEqual(created.status_code, 200, created.text)
        return created.json()

    @staticmethod
    def draft(text="Meet by the entrance?"):
        return {"text": text, "client_message_id": str(uuid4())}

    def sent(self, client, path, text):
        result = client.post(path, json=self.draft(text))
        self.assertEqual(result.status_code, 201, result.text)
        return result.json()

    def assert_not_found(self, result):
        self.assertEqual(result.status_code, 404, result.text)
        self.assertEqual(result.json(), NOT_FOUND)

    def conversation_ids(self, client):
        result = client.get(CHATS)
        self.assertEqual(result.status_code, 200, result.text)
        return [row["id"] for row in result.json()["conversations"]]

    def history(self, client, path, **params):
        result = client.get(path, params=params)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["messages"]

    def test_three_accounts_list_read_and_send_through_real_routes(self):
        self.follow(self.alice, self.bob_id)
        self.assert_not_found(self.open_chat(self.alice, self.bob_id))
        opened = self.open_pair()
        chat_id = opened["id"]
        self.assertEqual(opened["friend"]["id"], self.bob_id)
        self.assertIsNone(opened["last_message_at"])
        reverse = self.open_chat(self.bob, self.alice_id)
        self.assertEqual(reverse.status_code, 200, reverse.text)
        self.assertEqual(reverse.json()["id"], chat_id)
        self.assertEqual(reverse.json()["friend"]["id"], self.alice_id)

        path = f"{CHATS}/{chat_id}/messages"
        first = self.sent(self.alice, path, "Meet by the entrance?")
        second = self.sent(self.bob, path, "Yes, see you there!")
        self.assertEqual([first["sender_id"], second["sender_id"]], [self.alice_id, self.bob_id])
        self.assertEqual(first["text"], "Meet by the entrance?")
        self.assertNotIn("body", first)
        for client in (self.alice, self.bob):
            self.assertEqual(self.history(client, path), [first, second])
            self.assertEqual(self.conversation_ids(client), [chat_id])
        self.assertEqual(self.open_chat(self.alice, self.bob_id).json()["last_message_at"], second["created_at"])
        self.assertEqual(self.conversation_ids(self.charlie), [])

        # Charlie can have a different chat with Alice and still cannot access this one.
        self.follow(self.charlie, self.alice_id)
        self.follow(self.alice, self.charlie_id)
        own = self.open_chat(self.charlie, self.alice_id)
        self.assertEqual(own.status_code, 200, own.text)
        self.assertEqual(self.conversation_ids(self.charlie), [own.json()["id"]])
        self.assert_not_found(self.charlie.get(path))
        self.assert_not_found(self.charlie.post(path, json=self.draft()))
        self.assert_not_found(self.charlie.get(f"{CHATS}/9223372036854775807/messages"))
        self.assertEqual(self.history(self.alice, path), [first, second])

    def test_history_refresh_and_idempotent_retry(self):
        path = f"{CHATS}/{self.open_pair()['id']}/messages"
        draft = self.draft("  Same text on retry  ")
        sent = self.alice.post(path, json=draft)
        self.assertEqual(sent.status_code, 201, sent.text)
        first = sent.json()
        retry = self.alice.post(path, json=draft)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json(), first)
        conflict = self.alice.post(path, json={**draft, "text": "Different text"})
        self.assertEqual(conflict.status_code, 409, conflict.text)
        self.assertEqual(self.history(self.bob, path), [first])
        self.assertEqual(first["text"], draft["text"])

        second = self.sent(self.bob, path, "Second")
        third = self.sent(self.alice, path, "Third")
        self.assertEqual(self.history(self.bob, path, limit=1), [third])
        self.assertEqual(self.history(self.bob, path, after=first["id"], limit=1), [second])
        self.assertEqual(self.history(self.bob, path, after=second["id"]), [third])
        self.assertEqual(self.history(self.bob, path, after=third["id"]), [])
        self.assertEqual(self.history(self.bob, path, after=0), [first, second, third])

        # Read from a new app instance using the same real session and database.
        with TestClient(create_app(), cookies=self.bob.cookies) as reloaded:
            self.assertEqual(self.history(reloaded, path), [first, second, third])

    def test_unfollow_revokes_list_and_message_access_even_on_retry(self):
        opened = self.open_pair()
        path = f"{CHATS}/{opened['id']}/messages"
        draft = self.draft()
        first = self.alice.post(path, json=draft)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(self.bob.delete(f"/api/following/{self.alice_id}").status_code, 204)
        for client, peer_id in ((self.alice, self.bob_id), (self.bob, self.alice_id)):
            with self.subTest(peer_id=peer_id):
                self.assertEqual(self.conversation_ids(client), [])
                self.assert_not_found(self.open_chat(client, peer_id))
                self.assert_not_found(client.get(path))
                self.assert_not_found(client.post(path, json=draft))
        self.follow(self.bob, self.alice_id)
        self.assertEqual(self.open_chat(self.bob, self.alice_id).json()["id"], opened["id"])
        self.assertEqual(self.history(self.bob, path), [first.json()])

    def test_session_and_request_validation(self):
        path = f"{CHATS}/{self.open_pair()['id']}/messages"
        with TestClient(self.app) as guest:
            for reply in (self.open_chat(guest, self.bob_id), guest.get(CHATS), guest.get(path),
                          guest.post(path, json=self.draft())):
                self.assertEqual(reply.status_code, 401, reply.text)
        self.assertEqual(self.open_chat(self.alice, self.alice_id).status_code, 400)
        for draft in (self.draft(" "), self.draft("a" * 2001),
                      {**self.draft(), "client_message_id": "invalid"},
                      {**self.draft(), "sender_id": self.bob_id}):
            invalid = self.alice.post(path, json=draft)
            self.assertEqual(invalid.status_code, 422, invalid.text)
        for params in ({"after": -1}, {"limit": 101}):
            self.assertEqual(self.alice.get(path, params=params).status_code, 422)
        self.assertEqual(self.history(self.alice, path), [])
