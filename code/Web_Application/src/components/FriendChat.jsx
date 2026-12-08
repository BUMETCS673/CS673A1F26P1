// AI-USAGE SUMMARY
// Authors: Jibek Kelgenbaeva
// Tools: ChatGPT (OpenAI), prompted by Jibek Kelgenbaeva
// Overall AI Contribution: 100% of the initial code draft.
// AI-Assisted Areas: React private messaging interface,
// message history, timestamps, input validation,
// error handling, and retry functionality (FV-100).
// Human Contributions: Jibek Kelgenbaeva: feature requirements,
// acceptance criteria, and implementation scope.
// Notes/Verification: Manually verified through three-account
// localhost testing, including message sending, retrieval,
// timestamps, persistence, blank message rejection, and retry.
// All 99 frontend regression tests passed.
// Production build completed successfully.

import React, { useEffect, useState } from 'react';

import {
    openFriendConversation,
    getFriendMessages,
    sendFriendMessage
} from '../api.js';

export default function FriendChat({ friend, onClose }) {

    const [conversation, setConversation] = useState(null);
    const [messages, setMessages] = useState([]);
    const [text, setText] = useState('');
    const [loading, setLoading] = useState(true);
    const [sending, setSending] = useState(false);
    const [error, setError] = useState('');
    const [pendingMessage, setPendingMessage] = useState(null);

    // Open the conversation and retrieve previous messages.
    useEffect(() => {
        let active = true;

        async function loadConversation() {
            try {
                const data = await openFriendConversation(friend.id);
                const history = await getFriendMessages(data.id);

                if (active) {
                    setConversation(data);
                    setMessages(history);
                }

            } catch (error) {
                if (active) {
                    setError(error.message);
                }

            } finally {
                if (active) {
                    setLoading(false);
                }
            }
        }

        loadConversation();

        return () => {
            active = false;
        };

    }, [friend.id]);

    // Check for new messages every three seconds.
    useEffect(() => {
        if (!conversation) return;

        let active = true;

        const interval = setInterval(async () => {
            try {
                const history = await getFriendMessages(conversation.id);

                if (active) {
                    setMessages(history);
                }

            } catch (error) {
                // The next refresh will retry retrieving the history.
            }

        }, 3000);

        return () => {
            active = false;
            clearInterval(interval);
        };

    }, [conversation]);

    // Send a message or retry a previously failed message.
    async function handleSend(event) {
        event.preventDefault();

        if (sending || !conversation) return;

        if (!text.trim() && !pendingMessage) {
            setError('Message cannot be blank.');
            return;
        }

        // Reuse the same ID when retrying to prevent duplicates.
        const message = pendingMessage || {
            text: text,
            id: crypto.randomUUID()
        };

        setSending(true);
        setError('');
        setPendingMessage(message);

        try {
            await sendFriendMessage(
                conversation.id,
                message.text,
                message.id
            );

            setText('');
            setPendingMessage(null);

        } catch (error) {
            setError(error.message + ' Please retry.');
            setSending(false);
            return;
        }

        // Refresh the message history after a successful send.
        try {
            const history = await getFriendMessages(conversation.id);
            setMessages(history);

        } catch (error) {
            setError('Message sent, but history could not be refreshed.');

        } finally {
            setSending(false);
        }
    }

    return (
        <section className="panel friend-chat">

            <div className="section-heading">
                <h2>
                    Chat with {friend.display_name || friend.username}
                </h2>

                <button
                    className="text-button"
                    type="button"
                    onClick={onClose}
                >
                    Close
                </button>
            </div>

            {loading && (
                <p role="status">Loading conversation...</p>
            )}

            {error && (
                <p role="alert">{error}</p>
            )}

            {!loading && conversation && (
                <>
                    <div className="friend-chat-messages">

                        {messages.length === 0 && (
                            <p className="muted-text">
                                No messages yet. Start a conversation.
                            </p>
                        )}

                        {messages.map((message) => (
                            <div
                                className="friend-chat-message"
                                key={message.id}
                            >
                                <strong>{message.sender}</strong>

                                <p>{message.message_text}</p>

                                <small className="muted-text">
                                    {new Date(
                                        message.created_at
                                    ).toLocaleString('en-US', {
                                        timeZone: 'America/New_York'
                                    })}
                                </small>
                            </div>
                        ))}

                    </div>

                    <form
                        className="friend-chat-form"
                        onSubmit={handleSend}
                    >
                        <label htmlFor="friend-message">
                            Message
                        </label>

                        <textarea
                            id="friend-message"
                            value={text}
                            maxLength={2000}
                            placeholder="Type a message..."
                            disabled={sending || pendingMessage !== null}
                            onChange={(event) =>
                                setText(event.target.value)
                            }
                        />

                        <button
                            className="primary-button"
                            type="submit"
                            disabled={sending}
                        >
                            {sending
                                ? 'Sending...'
                                : pendingMessage
                                    ? 'Retry'
                                    : 'Send'}
                        </button>
                    </form>
                </>
            )}

        </section>
    );
}