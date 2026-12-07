# FV-100 private chat: storage integration

Owner: Yuchen Xu. Implementation, tests and this update were prepared with OpenAI
Codex at Yuchen's request. The update follows Daniel's Iteration 3 Starter Kit.
Human review and explanation of the final code remain with the task owner.

## Entry points and integration

Use `from app import private_chat_storage as storage` for the Starter Kit API.

| Function | Result |
| --- | --- |
| `get_or_create_conversation(user_a, user_b)` | One raw conversation dictionary per sorted pair, including concurrent opens |
| `get_conversation(conversation_id)` | Raw conversation including both participant IDs and `last_message_at`, or `None` |
| `list_conversations(user_id)` | Only that user's candidate conversations, newest message first |
| `list_messages(conversation_id, after_id, limit)` | `text` messages, oldest first; latest page without a cursor, first newer page with a cursor |
| `add_message(conversation_id, sender_id, client_message_id, text)` | `(message, created)`: `True` for a new message, `False` for an identical retry |

Raw conversation fields are `id`, `user_low_id`, `user_high_id`, `created_at` and
`last_message_at` (nullable). The API builds the public `friend` profile after its
mutual-follow check. A message contains `id`, `conversation_id`, `sender_id`,
`client_message_id` (string UUID), `text` and timezone-aware `created_at`.

The integrated branch `codex/FV-100-private-chat-api` (PR #51) already imports
`app/private_chat.py`. That module remains supported, including actor-scoped
`get_conversation(id, actor_id)`, `list_conversations`,
`list_messages(id, actor_id, limit, before_id=None, after_id=...)`,
`save_message` and `save_message_with_status`. Its message field remains `body`,
as expected by the existing route's response conversion. The Starter Kit adapter
returns `text`. Both entry points use the same tables, retry rules and limits.
The list/status/forward-cursor support and per-conversation send lock reuse Ji
Wu's integration work from PR #51; this update preserves that attribution.

## Retry and polling behavior

- Every new message has a client-generated UUID; retries reuse it and its text.
- PostgreSQL enforces `UNIQUE (sender_id, client_message_id)` across conversations.
- Insert uses `ON CONFLICT DO NOTHING RETURNING ...`. If nothing is inserted, a
  separate query loads the existing row. Exact retries return the same ID and
  timestamp; a different text or conversation raises `MessageConflictError`
  (map to 409). No original row is overwritten or returned to a different chat.
- New text must contain non-whitespace content and at most 2000 characters.
- Default history limit is 50, allowed range 1–100. Without `after_id`, return
  the latest page, oldest first. With `after_id` (including 0), return the first
  newer page, oldest first. Advance the cursor to the last returned ID so a
  limit does not skip messages. The frontend polls every 3 seconds.
- Sends lock their conversation before allocating message IDs. This preserves
  commit order within a chat and prevents a poll from skipping a lower ID whose
  transaction is still pending. IDs may still have gaps after retries.

## Authorization boundary

The Starter Kit functions are trusted server operations, not HTTP endpoints.
The API must obtain the actor from `require_user`, check participation and current
mutual follows before each history read or send, and filter conversation lists
through Ji's guards. Missing/inaccessible chats use the same generic 404.
After an unfollow, hide the chat for both users and reject reads/sends; keep its
history. The storage functions do not delete data when follows change.

The legacy actor-scoped functions also reject nonparticipants. They do not
replace mutual-follow authorization. `get_conversation(id)` and Starter Kit
`list_messages` intentionally have no actor parameter: never expose them through
an unguarded route. Database/configuration errors propagate to the existing safe
503 handler. Render message text as plain text in React.

## Migration and compatibility with existing volumes

`code/User_Database/migrations/006_private_chats.sql` is automatically discovered
by startup and CI. It replaces the singular filename from the earlier draft.
It creates `private_conversations` and `private_messages` with sorted distinct
user IDs, a unique pair, cascading user references and an indexed message history.
The physical `body` column stays compatible with the already-connected API.
Fresh databases have a 2000-character check; both Python entry points enforce it.

The migration uses `CREATE TABLE IF NOT EXISTS` and `CREATE UNIQUE INDEX IF NOT
EXISTS`; it never drops or changes an existing table. The sender-wide index is
also added on volumes that already ran the previous draft. Existing users,
sessions, follows, Chatbot history, plans and private messages are preserved,
including any old message longer than 2000 characters. Such old rows remain
readable; new sends use the new limit.

If an old volume already has duplicate `(sender_id, client_message_id)` pairs,
index creation fails explicitly. No history is silently deleted or rewritten;
the conflicting data needs a separate reviewed correction before upgrading.

## Verification

From `code/AI_Movie_Chatbot`, with the usual DB_* settings and migrations applied:

```bash
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p 'live_*.py' -v
```

`tests/live_private_chat_storage.py` covers 18 storage/migration cases: concurrent
opens/retries, both senders, sender-wide UUID uniqueness, conflict preservation,
Starter Kit return shapes, legacy API compatibility, list ordering, forward
polling, older history pages, bounds, nonparticipant access and cascading deletes.
An isolated schema verifies repeatable upgrades with existing account data and
private history. `tests/fixtures/private_chat_v1.sql` is a snapshot of the earlier
migration for that upgrade test. Ji's `tests/live_private_chat.py` name is free.

Local validation on this storage branch: 214 unit tests and 39 live database tests
passed using the pinned dependencies and PostgreSQL 16.2. GitHub CI separately
uses PostgreSQL 17. Integration with PR #51 is tested in an isolated checkout;
no teammate branch is changed by that check. Against PR #51 commit `ac10898`,
220 unit tests and 43 live database tests passed, including the existing HTTP
three-account, unfollow, history/retry and 201/200 checks.

That trial merge overlaps in `app/private_chat.py` because PR #51 extended the
same original functions. Resolve its header and retry-status conflict using
this PR's version of that file: it retains Ji's listing, forward cursor and send
lock, and applies the Starter Kit's sender-wide key and 2000-character limit.
Keep PR #51's routes, permission guards, API tests and frontend. The trial merge
was verified after that resolution; the teammate's remote branch is unchanged.
Docker/browser smoke testing and final release packaging remain separate work.
