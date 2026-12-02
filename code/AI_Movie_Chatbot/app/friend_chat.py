from datetime import datetime, timezone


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
