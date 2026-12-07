// AI-USAGE SUMMARY
// Author: Junshuo Huang (FV-100)
// Tool: OpenAI Codex
// AI-assisted areas: drafting the in-memory private-chat fixture.
// Human contributions: workflow and HTTP contract supplied by the team.

export function createPrivateChatMock(backend, now, json) {
  const conversations = [];
  let nextMessageId = 1;

  function areMutual(a, b) {
    return backend.follows.has(`${a}:${b}`) && backend.follows.has(`${b}:${a}`);
  }

  function otherUser(conversation, userId) {
    return conversation.participants.find((id) => id !== userId);
  }

  function canAccess(conversation, userId) {
    return conversation.participants.includes(userId) && areMutual(userId, otherUser(conversation, userId));
  }

  function publicConversation(conversation, userId) {
    const friendId = otherUser(conversation, userId);
    const { id, username, display_name } = backend.users.find((user) => user.id === friendId);
    return {
      id: conversation.id,
      friend: { id, username, display_name },
      last_message_at: conversation.messages.at(-1)?.created_at ?? null,
    };
  }

  return function privateChatRequest(userId, method, url, body) {
    if (url.pathname === '/api/private-chats') {
      if (method === 'GET') {
        const visible = conversations.filter((chat) => canAccess(chat, userId))
          .sort((a, b) => (b.messages.at(-1)?.id ?? 0) - (a.messages.at(-1)?.id ?? 0));
        return json({ conversations: visible.map((chat) => publicConversation(chat, userId)) });
      }
      if (method === 'POST') {
        const friendId = body.friend_id;
        if (friendId === userId) return json({ detail: 'Choose another user.' }, 400);
        if (!areMutual(userId, friendId)) return json({ detail: 'Private chat not found.' }, 404);

        let chat = conversations.find((item) =>
          item.participants.includes(userId) && item.participants.includes(friendId)
        );
        if (!chat) {
          chat = { id: conversations.length + 1, participants: [userId, friendId], messages: [] };
          conversations.push(chat);
        }
        return json(publicConversation(chat, userId));
      }
    }

    const match = /^\/api\/private-chats\/(\d+)\/messages$/.exec(url.pathname);
    const chat = match && conversations.find((item) => item.id === Number(match[1]));
    if (!chat || !canAccess(chat, userId)) return json({ detail: 'Private chat not found.' }, 404);

    if (method === 'GET') {
      const after = url.searchParams.get('after');
      const limit = Number(url.searchParams.get('limit') ?? 50);
      const messages = after === null
        ? chat.messages.slice(-limit)
        : chat.messages.filter((message) => message.id > Number(after)).slice(0, limit);
      return json({ messages });
    }
    if (method === 'POST') {
      const { text, client_message_id } = body;
      if (typeof text !== 'string' || !text.trim() || text.length > 2000 || !client_message_id) {
        return json({ detail: 'A valid message is required.' }, 422);
      }
      const existing = chat.messages.find((message) =>
        message.sender_id === userId && message.client_message_id === client_message_id
      );
      if (existing) return json(existing);

      const message = {
        id: nextMessageId++, conversation_id: chat.id, sender_id: userId,
        text, client_message_id, created_at: now().toISOString(),
      };
      chat.messages.push(message);
      return json(message, 201);
    }
    return json({ detail: 'Method not allowed.' }, 405);
  };
}
