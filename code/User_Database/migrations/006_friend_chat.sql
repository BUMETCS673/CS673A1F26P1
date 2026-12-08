-- Authors: Jibek Kelgenbaeva
-- Tools and Overall AI Contribution: ChatGPT 90%
-- AI-Assisted Areas: PostgreSQL schema, table definitions, constraints,
-- foreign keys, duplicate message prevention, and indexes (FV-100).
-- Human Contributions: Jibek Kelgenbaeva: feature requirements,
-- Notes/Verification: Migration successfully applied to PostgreSQL.
-- Table definitions, message persistence, conversation retrieval,
-- and duplicate prevention verified through localhost testing.
-- acceptance criteria, and implementation scope.

-- FV-100: Private friend messaging.
-- Stores private conversations and messages between two users.

CREATE TABLE IF NOT EXISTS friend_conversations (
    -- Unique ID automatically assigned to each conversation.
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- First participant in the conversation.
    user_one_id INTEGER NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    -- Second participant in the conversation.
    user_two_id INTEGER NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    -- Records when the conversation was created.
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Keeps participant IDs in a consistent order and prevents self-chat.
    CHECK (user_one_id < user_two_id),

    -- Prevents duplicate conversations between the same two users.
    UNIQUE (user_one_id, user_two_id)
);

-- Stores individual messages within private conversations.
CREATE TABLE IF NOT EXISTS friend_messages (
    -- Unique ID automatically assigned to each message.
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- Identifies the conversation to which the message belongs.
    -- Deleting a conversation also deletes its messages.
    conversation_id BIGINT NOT NULL
        REFERENCES friend_conversations(id) ON DELETE CASCADE,

    -- Identifies the user who sent the message.
    sender_id INTEGER NOT NULL
        REFERENCES users(id) ON DELETE CASCADE,

    -- Stores the message content with a maximum of 2000 characters.
    message_text VARCHAR(2000) NOT NULL,

    -- Client-generated identifier used to recognize retried messages.
    client_message_id UUID NOT NULL,

    -- Records when the message was sent.
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Rejects empty messages and messages containing only whitespace.
    CHECK (message_text ~ '[^[:space:]]'),

    -- Prevents duplicate messages when the same send request is retried.
    UNIQUE (conversation_id, sender_id, client_message_id)
);

-- Improves message history retrieval for a specific conversation.
CREATE INDEX IF NOT EXISTS friend_messages_conversation_idx
ON friend_messages (conversation_id, id);

-- Improves conversation lookup by the second participant's ID.
CREATE INDEX IF NOT EXISTS friend_conversations_user_two_idx
ON friend_conversations (user_two_id);