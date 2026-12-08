# Authors: Jibek Kelgenbaeva
# Tools and AI Contribution: ChatGPT 90%
# AI-Assisted Areas: Automated API testing, authentication,
# authorization, request validation, and error handling (FV-100).
# Human Contributions: Feature requirements and acceptance criteria.
# Notes/Verification: All 8 FV-100 API tests passed inside
# Docker using Python unittest and FastAPI TestClient.
# Full backend regression suite: 226 tests passed.
# Database operations are mocked for API testing.

import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import create_app
from app.routes.auth import require_user
from app.database import DatabaseConfigurationError


class FriendChatApiTests(unittest.TestCase):

    def setUp(self):
        self.app = create_app()

        # Simulate a signed-in user.
        self.app.dependency_overrides[require_user] = (
            self.current_user
        )

        self.client = TestClient(self.app)

    def current_user(self):
        return {"id": 3, "username": "alice"}

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()

    # Test 1: Open a private conversation.
    @patch("app.friend_chat.open_conversation")
    def test_open_conversation(self, mock_open):
        mock_open.return_value = {
            "id": 1,
            "user_one_id": 3,
            "user_two_id": 5
        }

        response = self.client.post(
            "/api/friend-chat/conversations/5"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], 1)
        mock_open.assert_called_once_with(3, 5)

    # Test 2: Send a private message.
    @patch("app.friend_chat.send_message")
    def test_send_message(self, mock_send):
        message_id = uuid4()

        mock_send.return_value = {
            "id": 1,
            "sender_id": 3,
            "message_text": "Hello"
        }

        response = self.client.post(
            "/api/friend-chat/1/messages",
            json={
                "text": "Hello",
                "client_message_id": str(message_id)
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["message_text"], "Hello"
        )

        mock_send.assert_called_once_with(
            1, 3, "Hello", message_id
        )

    # Test 3: Retrieve private message history.
    @patch("app.friend_chat.get_messages")
    def test_get_messages(self, mock_history):
        mock_history.return_value = [
            {
                "id": 1,
                "sender": "alice",
                "message_text": "Hello",
                "created_at": "2026-12-07T23:00:00Z"
            }
        ]

        response = self.client.get(
            "/api/friend-chat/1/messages"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()[0]["sender"], "alice"
        )
        self.assertEqual(
            response.json()[0]["created_at"],
            "2026-12-07T23:00:00Z"
        )

        mock_history.assert_called_once_with(1, 3)

    # Test 4: Reject blank messages.
    @patch("app.friend_chat.send_message")
    def test_blank_message(self, mock_send):
        mock_send.side_effect = ValueError(
            "Message cannot be blank"
        )

        response = self.client.post(
            "/api/friend-chat/1/messages",
            json={
                "text": "   ",
                "client_message_id": str(uuid4())
            }
        )

        self.assertEqual(response.status_code, 400)

    # Test 5: Reject unauthorized message retrieval.
    @patch("app.friend_chat.get_messages")
    def test_unauthorized_retrieval(self, mock_history):
        mock_history.side_effect = PermissionError(
            "Access denied"
        )

        response = self.client.get(
            "/api/friend-chat/1/messages"
        )

        self.assertEqual(response.status_code, 403)

    # Test 6: Reject unauthorized message sending.
    @patch("app.friend_chat.send_message")
    def test_unauthorized_send(self, mock_send):
        mock_send.side_effect = PermissionError(
            "Access denied"
        )

        response = self.client.post(
            "/api/friend-chat/1/messages",
            json={
                "text": "Unauthorized message",
                "client_message_id": str(uuid4())
            }
        )

        self.assertEqual(response.status_code, 403)

    # Test 7: List private conversations.
    @patch("app.friend_chat.list_conversations")
    def test_list_conversations(self, mock_list):
        mock_list.return_value = [
            {"id": 1, "friend_id": 5}
        ]

        response = self.client.get(
            "/api/friend-chat/conversations"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["id"], 1)
        mock_list.assert_called_once_with(3)

    # Test 8: Return 503 for database configuration errors.
    @patch("app.friend_chat.open_conversation")
    def test_database_unavailable(self, mock_open):
        mock_open.side_effect = DatabaseConfigurationError(
            "Database unavailable"
        )

        response = self.client.post(
            "/api/friend-chat/conversations/5"
        )

        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()