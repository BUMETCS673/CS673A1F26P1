import unittest
from datetime import datetime, timezone
from app.friend_chat import Chat


class ChatTests(unittest.TestCase):

    def setUp(self):
        self.chat = Chat('alice', 'bob')

    # Test 1: User can successfully send a message
    def test_send_message(self):
        message = self.chat.send('alice', 'Hello')

        self.assertEqual(message['text'], 'Hello')
        self.assertEqual(len(self.chat.messages), 1)

    # Test 2: Receiver can retrieve the message,
    # sender, and timestamp
    def test_receive_message(self):
        before = datetime.now(timezone.utc)
        sent = self.chat.send('alice', 'Hello')
        after = datetime.now(timezone.utc)

        received = self.chat.history('bob')[0]

        self.assertEqual(received['text'], 'Hello')
        self.assertEqual(received['sender'], 'alice')
        self.assertEqual(
            received['timestamp'], sent['timestamp']
        )
        self.assertTrue(
            before <= received['timestamp'] <= after
        )

    # Test 3: Blank messages are rejected
    def test_blank_message(self):
        for text in ('', '   ', '\n'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    self.chat.send('alice', text)

        self.assertEqual(self.chat.messages, [])

    # Test 4: Unauthorized users cannot send
    # or retrieve private messages
    def test_unauthorized_user(self):
        self.chat.send('alice', 'Private message')

        with self.assertRaises(PermissionError):
            self.chat.send('eve', 'Hello')

        with self.assertRaises(PermissionError):
            self.chat.history('eve')

        self.assertEqual(
            len(self.chat.history('bob')), 1
        )


if __name__ == '__main__':
    unittest.main()
