-- AI-USAGE SUMMARY
-- Author: Yuchen Xu (task owner); implementation prepared by OpenAI Codex
-- Tools: OpenAI Codex, requested by Yuchen Xu
-- AI-Assisted Areas: FV-100 private-chat schema, constraints and indexes
-- Human Contributions: Yuchen Xu requested implementation within the team plan;
-- review and manual verification by the task owner are pending.
-- Notes/Verification: tests/live_private_chat_storage.py; safe to reapply after v1.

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
    body TEXT NOT NULL CHECK (char_length(body) BETWEEN 1 AND 2000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- A sender must not reuse a retry key in a different conversation.
    CONSTRAINT private_messages_sender_retry_idx UNIQUE (sender_id, client_message_id)
);

-- Also enforce the new retry scope on a volume initialized by the earlier draft.
-- Existing tables/columns and message bodies are never changed or removed.
-- If old rows reuse a sender's UUID, fail visibly rather than delete their history.
CREATE UNIQUE INDEX IF NOT EXISTS private_messages_sender_retry_idx
    ON private_messages (sender_id, client_message_id);

CREATE INDEX IF NOT EXISTS private_messages_history_idx
    ON private_messages (conversation_id, id DESC);
