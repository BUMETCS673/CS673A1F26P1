# AI-USAGE SUMMARY
# Author: Ji Wu (FV-100 permissions owner)
# Tools: OpenAI Codex
# Overall AI Contribution: Codex drafted the regression cases and fixture routes.
# AI-Assisted Areas: Three cookie sessions, directed follow fixtures, and allow/deny assertions.
# Human Contributions: Ji Wu supplied the acceptance criteria.
# Notes/Verification: Run with unittest discovery. No database or running server required.

"""Three-account HTTP regression for the permission contract using stub storage."""

import unittest
from typing import Annotated
from unittest.mock import patch
from uuid import UUID

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app import users
from app.database import DatabaseConfigurationError
from app.private_chat_permissions import require_chat_access, require_chat_friend, visible_chats
from app.routes.auth import require_user

CHATS = "/api/private-chats"
ALICE, BOB, CHARLIE = 1, 2, 3
NOT_FOUND = {"detail": "Private chat not found."}
CurrentUser = Annotated[dict, Depends(require_user)]


class OpenChat(BaseModel):
    friend_id: int


class SendMessage(BaseModel):
    text: str
    client_message_id: UUID


class ChatFixture:
    def __init__(self):
        self.profiles = {
            ALICE: {"id": ALICE, "username": "alice", "display_name": "Alice"},
            BOB: {"id": BOB, "username": "bob", "display_name": "Bob"},
            CHARLIE: {"id": CHARLIE, "username": "charlie", "display_name": "Charlie"},
        }
        self.follows = {(ALICE, BOB), (BOB, ALICE)}
        self.conversations = {}
        self.messages = {}
        self.history_reads = []
        self.lookup_failure = False

    def mutual_friend(self, actor_id, friend_id):
        if self.lookup_failure:
            raise DatabaseConfigurationError("fixture private database detail")
        if {(actor_id, friend_id), (friend_id, actor_id)} <= self.follows:
            return self.profiles[friend_id]
        return None

    def open(self, actor_id, friend_id):
        pair = tuple(sorted((actor_id, friend_id)))
        if pair not in self.conversations:
            self.conversations[pair] = {
                "id": len(self.conversations) + 1,
                "user_low_id": pair[0],
                "user_high_id": pair[1],
            }
        return self.conversations[pair]

    def find(self, conversation_id):
        # Deliberately unscoped stub so the permission guard must test membership.
        return next((row for row in self.conversations.values() if row["id"] == conversation_id), None)


def create_fixture_app(store: ChatFixture) -> FastAPI:
    app = FastAPI()

    @app.post(CHATS)
    def open_chat(request: OpenChat, user: CurrentUser):
        actor_id = user["id"]
        friend = require_chat_friend(actor_id, request.friend_id, lookup=store.mutual_friend)
        row = store.open(actor_id, request.friend_id)
        return {"id": row["id"], "friend": friend}

    @app.get(CHATS)
    def list_chats(user: CurrentUser):
        visible = visible_chats(user["id"], store.conversations.values(), lookup=store.mutual_friend)
        return {"conversations": [{"id": row["id"], "friend": peer} for row, peer in visible]}

    @app.get(CHATS + "/{conversation_id}/messages")
    def history(conversation_id: int, user: CurrentUser):
        require_chat_access(user["id"], store.find(conversation_id), lookup=store.mutual_friend)
        store.history_reads.append(conversation_id)
        return {"messages": store.messages.get(conversation_id, [])}

    @app.post(CHATS + "/{conversation_id}/messages", status_code=201)
    def send(conversation_id: int, request: SendMessage, user: CurrentUser):
        actor_id = user["id"]
        require_chat_access(actor_id, store.find(conversation_id), lookup=store.mutual_friend)
        message = {"sender_id": actor_id, **request.model_dump(mode="json")}
        store.messages.setdefault(conversation_id, []).append(message)
        return message

    return app


class PrivateChatPermissionTests(unittest.TestCase):
    def setUp(self):
        self.store = ChatFixture()
        self.app = create_fixture_app(self.store)
        sessions = {f"session-{actor_id}": profile for actor_id, profile in self.store.profiles.items()}
        patcher = patch.object(users, "get_session_user", side_effect=sessions.get)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.alice = self.client(ALICE)
        self.bob = self.client(BOB)
        self.charlie = self.client(CHARLIE)

    def client(self, actor_id=None):
        client = TestClient(self.app)
        self.addCleanup(client.close)
        if actor_id is not None:
            client.cookies.set("session", f"session-{actor_id}")
        return client

    def open(self, client, friend_id):
        return client.post(CHATS, json={"friend_id": friend_id})

    def open_pair(self):
        response = self.open(self.alice, BOB)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def payload(self, text="Meet at the event?", **extras):
        return {
            "text": text, "client_message_id": "42d33fe2-a547-4fff-b17b-3c8132163e30", **extras,
        }

    def assert_not_found(self, response):
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(response.json(), NOT_FOUND)

    def test_two_mutual_friends_can_open_list_read_and_send(self):
        chat_id = self.open_pair()
        reverse = self.open(self.bob, ALICE)
        self.assertEqual(reverse.status_code, 200, reverse.text)
        self.assertEqual(reverse.json()["id"], chat_id)
        path = f"{CHATS}/{chat_id}/messages"
        for client, actor, peer in ((self.alice, ALICE, BOB), (self.bob, BOB, ALICE)):
            with self.subTest(actor=actor):
                self.assertEqual(client.get(CHATS).json()["conversations"], [
                    {"id": chat_id, "friend": self.store.profiles[peer]},
                ])
                sent = client.post(path, json=self.payload(sender_id=CHARLIE))
                self.assertEqual(sent.status_code, 201, sent.text)
                self.assertEqual(sent.json()["sender_id"], actor)
        for client in (self.alice, self.bob):
            self.assertEqual([row["sender_id"] for row in client.get(path).json()["messages"]], [ALICE, BOB])

    def test_third_account_cannot_list_read_or_send_to_a_pair_chat(self):
        chat_id = self.open_pair()
        path = f"{CHATS}/{chat_id}/messages"
        self.assertEqual(self.alice.post(path, json=self.payload()).status_code, 201)
        self.assertEqual(self.charlie.get(CHATS).json(), {"conversations": []})

        # Friendship with one participant does not grant access to their other chat.
        self.store.follows.update({(CHARLIE, ALICE), (ALICE, CHARLIE)})
        own = self.open(self.charlie, ALICE)
        self.assertEqual(own.status_code, 200, own.text)
        self.assertEqual([row["id"] for row in self.charlie.get(CHATS).json()["conversations"]], [own.json()["id"]])
        missing = f"{CHATS}/9999/messages"
        for denied, absent in (
            (self.charlie.get(path), self.charlie.get(missing)),
            (self.charlie.post(path, json=self.payload(sender_id=ALICE)),
             self.charlie.post(missing, json=self.payload())),
        ):
            self.assert_not_found(denied)
            self.assert_not_found(absent)
        self.assertEqual(self.store.history_reads, [])
        self.assertEqual(len(self.store.messages[chat_id]), 1)

    def test_one_way_follow_cannot_open_and_self_chat_is_invalid(self):
        self.store.follows.add((CHARLIE, ALICE))
        self.assert_not_found(self.open(self.charlie, ALICE))
        self.assert_not_found(self.open(self.alice, CHARLIE))
        self.assertEqual(self.open(self.alice, ALICE).status_code, 400)
        self.assertEqual(self.store.conversations, {})

    def test_unfollow_revokes_access_and_following_back_restores_it(self):
        chat_id = self.open_pair()
        path = f"{CHATS}/{chat_id}/messages"
        original = self.alice.post(path, json=self.payload()).json()
        self.store.follows.remove((BOB, ALICE))
        for client, peer in ((self.alice, BOB), (self.bob, ALICE)):
            self.assert_not_found(self.open(client, peer))
            self.assertEqual(client.get(CHATS).json(), {"conversations": []})
            self.assert_not_found(client.get(path))
            self.assert_not_found(client.post(path, json=self.payload("Denied")))
        self.assertEqual(self.store.history_reads, [])
        self.store.follows.add((BOB, ALICE))
        self.assertEqual(self.open(self.bob, ALICE).json()["id"], chat_id)
        self.assertEqual(self.bob.get(path).json()["messages"], [original])

    def test_missing_and_invalid_sessions_are_denied_for_every_operation(self):
        path = f"{CHATS}/{self.open_pair()}/messages"
        for client in (self.client(), self.client(9999)):
            for response in (self.open(client, BOB), client.get(CHATS), client.get(path),
                             client.post(path, json=self.payload())):
                self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(self.store.history_reads, [])
        self.assertEqual(self.store.messages, {})

    def test_lookup_failure_blocks_access_without_exposing_database_details(self):
        path = f"{CHATS}/{self.open_pair()}/messages"
        self.store.lookup_failure = True
        for response in (self.open(self.alice, BOB), self.alice.get(CHATS), self.alice.get(path),
                         self.alice.post(path, json=self.payload())):
            self.assertEqual(response.status_code, 503, response.text)
            self.assertEqual(response.json(), {"detail": "Private chat is unavailable."})
        self.assertEqual(self.store.history_reads, [])
        self.assertEqual(self.store.messages, {})
