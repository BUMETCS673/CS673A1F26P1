// AI-USAGE SUMMARY
// Author: Junshuo Huang (FV-100)
// Tool: OpenAI Codex
// AI-assisted areas: drafting the frontend API adapter checks with mocked fetch.
// Human contributions: task scope from the team's Iteration 3 plan.

import { afterEach, expect, it, vi } from 'vitest';
import { privateChatApi } from './api.js';

afterEach(() => vi.unstubAllGlobals());

it('opens a conversation for the selected friend and reads history by conversation ID', async () => {
  const conversation = { id: 'conversation-1' };
  const history = { messages: [] };
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json(conversation))
    .mockResolvedValueOnce(Response.json(history));
  vi.stubGlobal('fetch', fetch);

  const opened = await privateChatApi.openConversation(2);
  expect(opened).toEqual(conversation);
  expect(await privateChatApi.listMessages(opened.id)).toEqual(history);
  expect(fetch).toHaveBeenNthCalledWith(1, '/api/friends/2/conversation', expect.objectContaining({ method: 'PUT' }));
  expect(fetch.mock.calls[1][0]).toBe('/api/conversations/conversation-1/messages');
});

it('preserves the client message ID when retrying a failed send', async () => {
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({ detail: 'Try sending again.' }, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ id: 7 }));
  vi.stubGlobal('fetch', fetch);

  const message = { text: 'Meet at six?', client_message_id: 'client-message-1' };
  await expect(privateChatApi.sendMessage('conversation-1', message)).rejects.toMatchObject({
    status: 503,
    message: 'Try sending again.',
  });
  expect(await privateChatApi.sendMessage('conversation-1', message)).toEqual({ id: 7 });

  const [firstRequest, retryRequest] = fetch.mock.calls;
  expect(firstRequest[0]).toBe('/api/conversations/conversation-1/messages');
  expect(firstRequest[1].method).toBe('POST');
  expect(JSON.parse(firstRequest[1].body)).toEqual(message);
  expect(retryRequest).toEqual(firstRequest);
});
