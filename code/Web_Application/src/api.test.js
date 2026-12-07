// AI-USAGE SUMMARY
// Author: Junshuo Huang (FV-100)
// Tool: OpenAI Codex
// AI-assisted areas: drafting the frontend API adapter checks with mocked fetch.
// Human contributions: task scope from the team's Iteration 3 plan.

import { afterEach, expect, it, vi } from 'vitest';
import { getPrivateMessages, listPrivateChats, openPrivateChat, sendPrivateMessage } from './api.js';

afterEach(() => vi.unstubAllGlobals());

it('opens and lists conversations and reads history with the documented query', async () => {
  const conversation = { id: 12 };
  const history = { messages: [] };
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json(conversation))
    .mockResolvedValueOnce(Response.json({ conversations: [conversation] }))
    .mockResolvedValueOnce(Response.json(history));
  vi.stubGlobal('fetch', fetch);

  const opened = await openPrivateChat(2);
  expect(opened).toEqual(conversation);
  expect(await listPrivateChats()).toEqual({ conversations: [conversation] });
  expect(await getPrivateMessages(opened.id, 345, 50)).toEqual(history);
  expect(fetch).toHaveBeenNthCalledWith(1, '/api/private-chats', expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ friend_id: 2 }),
  }));
  expect(fetch.mock.calls[1][0]).toBe('/api/private-chats');
  expect(fetch.mock.calls[2][0]).toBe('/api/private-chats/12/messages?after=345&limit=50');
});

it('preserves the client message ID when retrying a failed send', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ detail: 'Try sending again.' }, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ id: 7 }));
  vi.stubGlobal('fetch', fetch);

  const message = { text: 'Meet at six?', client_message_id: 'ac58852b-fd1d-4fee-9f98-1ce253fb2b50' };
  await expect(sendPrivateMessage(12, message)).rejects.toMatchObject({
    status: 503,
    message: 'Try sending again.',
  });
  expect(await sendPrivateMessage(12, message)).toEqual({ id: 7 });

  const [firstRequest, retryRequest] = fetch.mock.calls;
  expect(firstRequest[0]).toBe('/api/private-chats/12/messages');
  expect(firstRequest[1].method).toBe('POST');
  expect(JSON.parse(firstRequest[1].body)).toEqual(message);
  expect(retryRequest).toEqual(firstRequest);
});
