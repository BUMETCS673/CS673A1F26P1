// AI-USAGE SUMMARY
// Author: Ji Wu (FV-100 integration)
// Tool: OpenAI Codex
// AI Contribution: Drafted the chat view and connected it to the existing API wrappers.
// Human Contributions: Ji Wu requested the minimal integration and supplied the acceptance criteria.
// Verification: Friends whole-app regression and three-account browser check.

import React, { useEffect, useRef, useState } from 'react';
import { getPrivateMessages, sendPrivateMessage } from '../api.js';
import { personName } from '../friendsGoing.js';

const POLL_INTERVAL_MS = 2000;

function mergeMessages(current, incoming) {
  const byId = new Map(current.map((message) => [message.id, message]));
  for (const message of incoming) byId.set(message.id, message);
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

function accessDenied(error) {
  return error.status === 401 || error.status === 404;
}

export default function PrivateChatView({ conversation, currentUserId }) {
  const { id, friend } = conversation;
  const [messages, setMessages] = useState([]);
  const [history, setHistory] = useState({ status: 'loading' });
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [failedSend, setFailedSend] = useState(null);
  const messageLog = useRef(null);

  useEffect(() => {
    let active = true;
    let timer;
    let after;

    async function load() {
      try {
        const page = await getPrivateMessages(id, after);
        if (!active) return;
        if (page.messages.length) {
          // The cursor follows fetched history, even if a send response arrived first.
          after = page.messages.at(-1).id;
          setMessages((current) => mergeMessages(current, page.messages));
        }
        setHistory({ status: 'ready' });
      } catch (error) {
        if (!active) return;
        setHistory({ status: 'error', error });
        if (accessDenied(error)) return;
      }
      timer = setTimeout(load, POLL_INTERVAL_MS);
    }

    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id]);

  useEffect(() => {
    const log = messageLog.current;
    if (log) log.scrollTop = log.scrollHeight;
  }, [messages]);

  async function handleSubmit(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;
    const payload = failedSend?.payload ?? { text, client_message_id: crypto.randomUUID() };
    setSending(true);
    try {
      const message = await sendPrivateMessage(id, payload);
      setMessages((current) => mergeMessages(current, [message]));
      setDraft('');
      setFailedSend(null);
    } catch (error) {
      setFailedSend({ error, payload });
    } finally {
      setSending(false);
    }
  }

  const unavailable = [history.error, failedSend?.error].find((error) => error && accessDenied(error));
  if (unavailable) return <p role="alert">{unavailable.message}</p>;

  return (
    <div className="chat-panel">
      {history.error && <p role="alert">{history.error.message}</p>}
      <div className="chat-messages" role="log" aria-label="Private messages" ref={messageLog}>
        {history.status === 'loading' && <p role="status">Loading messages…</p>}
        {history.status === 'ready' && messages.length === 0 && <p className="muted-text">No messages yet.</p>}
        {messages.map((message) => {
          const own = message.sender_id === currentUserId;
          return (
            <div className={own ? 'chat-message from-user' : 'chat-message'} key={message.id}>
              <strong>{own ? 'You' : personName(friend)}</strong>
              <p>{message.text}</p>
            </div>
          );
        })}
      </div>
      <form onSubmit={handleSubmit}>
        <label htmlFor="private-chat-message">Message</label>
        <input
          id="private-chat-message"
          type="text"
          maxLength={2000}
          disabled={sending}
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value);
            setFailedSend(null);
          }}
        />
        {failedSend && <p role="alert">{failedSend.error.message}</p>}
        <div className="buttons">
          <button className="primary-button" type="submit" disabled={sending || !draft.trim()}>
            {sending ? 'Sending…' : failedSend ? 'Retry send' : 'Send'}
          </button>
        </div>
      </form>
    </div>
  );
}
