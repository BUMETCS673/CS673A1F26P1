-- AI-USAGE SUMMARY
-- Author: Yuchen Xu (task owner); implementation prepared by OpenAI Codex
-- Tools: OpenAI Codex, requested by Yuchen Xu
-- AI-Assisted Areas: FV-100 private-chat schema, constraints and indexes
-- Human Contributions: Yuchen Xu requested implementation within the team plan;
-- review and manual verification by the task owner are pending.
-- Notes/Verification: tests/live_private_chat.py; no existing table is changed.

-- Separate from FV-121 chat_messages, which holds user/Chatbot exchanges.
-- Store the smaller user ID first so opening A/B or B/A finds the same row.
CREATE TABLE IF NOT EXISTS private_conversations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_low_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_high_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT private_conversations_order CHECK (user_low_id < user_high_id),
    CONSTRAINT private_conversations_pair UNIQUE (user_low_id, user_high_id)
);

CREATE TABLE IF NOT EXISTS private_messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id BIGINT NOT NULL REFERENCES private_conversations(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_message_id UUID NOT NULL,
    body TEXT NOT NULL CHECK (char_length(body) BETWEEN 1 AND 4000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Retries reuse this key. Different senders or conversations have independent keys.
    CONSTRAINT private_messages_retry UNIQUE (conversation_id, sender_id, client_message_id)
);

CREATE INDEX IF NOT EXISTS private_messages_history_idx
    ON private_messages (conversation_id, id DESC);
