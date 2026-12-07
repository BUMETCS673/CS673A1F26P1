# FV-100 private chat: storage integration

Owner: Yuchen Xu. Implementation and tests prepared with OpenAI Codex at Yuchen's
request; task-owner review is pending. This change provides migration and storage.
Daniel owns the HTTP API, Ji owns mutual-friend policy, and Jibek/Junshuo own UI
integration. No private-chat HTTP routes or UI are added here.

## Database

`code/User_Database/migrations/006_private_chat.sql` is automatically discovered
by `code/start_project.sh` and the live-database CI job. Apply it to an existing
database; do not reset the Docker volume. It also works after init.sql and all
earlier migrations on a fresh database.

| Table | Fields and guarantees |
| --- | --- |
| `private_conversations` | `id`, `user_low_id`, `user_high_id`, `created_at`; ordered, distinct users and one unique pair |
| `private_messages` | `id`, `conversation_id`, `sender_id`, `client_message_id` (UUID), `body`, `created_at`; one row per retry key |

Deleting a participant deletes their conversations and the associated messages.
Existing users, sessions, follows, Chatbot history and plans are not modified.
`chat_messages` / `004_chat_messages.sql` belong to FV-121 Chatbot history and
must remain separate. The new migration can be reapplied without losing data.

## Storage contract for Daniel

Import `from app import private_chat`. All operations commit before returning
and use the existing `app.database.get_connection`. Returned dictionaries contain
timezone-aware Python datetimes; message UUIDs are returned as strings.

| Function | Return / behavior |
| --- | --- |
| `get_or_create_conversation(user_id, friend_id)` | Conversation dictionary; opening A/B and B/A, even concurrently, returns the same ID |
| `get_conversation(conversation_id, user_id)` | Conversation dictionary, only for a participant |
| `save_message(conversation_id, sender_id, client_message_id, body)` | Message dictionary; exact retry returns the original ID and timestamp |
| `list_messages(conversation_id, user_id, limit=50, before_id=None)` | Latest page, ascending ID order; limit 1–100; empty history is `[]` |

A conversation dictionary contains `id`, `user_low_id`, `user_high_id`,
`created_at`. A message dictionary contains `id`, `conversation_id`, `sender_id`,
`client_message_id`, `body`, `created_at`.

Use the first message ID in a page as `before_id` to load older history. This
method is not an incremental polling/real-time transport. The API/UI still needs
to choose how to refresh after another participant sends a message.

Retry scope is `(conversation_id, sender_id, client_message_id)`. The client must
generate a UUID for each new send and reuse it with identical text after an
uncertain/failed response. Reusing a key for different text raises
`MessageConflictError`; the original row is unchanged. Concurrent identical
retries also return one stored message. Treat IDs as opaque; sequences can have
gaps after retries. IDs define display order, not a delivery/read acknowledgement.

Bodies retain their original text, including Unicode and markup. They must have
non-whitespace content and at most 4000 characters. Render as plain text in React;
do not insert user messages as HTML.

## Permission and error handling

- Obtain the actor/sender ID from `require_user`, never from a client-supplied
  sender field. This module accepts trusted server IDs, not session tokens.
- Ji's policy must authorize mutual follows before opening a conversation and
  before every send. Reuse or adapt the existing `plans.mutual_friend` query.
- For existing conversations, first use `get_conversation(id, actor_id)` to obtain
  the peer for the policy check. Reads also require the team's agreed policy.
  Whether old history remains readable after unfollowing is still undecided.
- Storage rejects a third account for lookup, history and send. Both a missing
  conversation and a nonparticipant raise `ConversationNotFoundError`. Map to
  the same generic 404 response to avoid revealing conversation existence.
- `MessageConflictError`: suggested HTTP 409. Invalid IDs/body/UUID/page bounds
  raise `ValueError`: validate in request schemas (suggested HTTP 422).
- Database and configuration errors propagate. Use the existing generic 503
  pattern, without exposing SQL or connection settings. A missing peer triggers
  a foreign-key error; the API should check peer eligibility before storage.
- Pair/retry uniqueness is enforced by PostgreSQL. Participant checks run in the
  storage functions; a privileged raw SQL connection can bypass them. This change
  does not add row-level security or implement Ji's permission layer.

## Verification

With PostgreSQL running, all migrations applied, and the normal DB_* variables
set, run from `code/AI_Movie_Chatbot`:

```bash
python -m unittest discover -s tests -p 'live_private_chat.py' -v
```

The checks cover reverse/concurrent conversation creation, both senders,
persistence across connections, identical/concurrent retries, conflicting retry
text, retry scope, a third account, pagination, input bounds, database constraints,
account deletion and a repeatable upgrade preserving preexisting records.

The upgrade test creates and removes its own isolated schema. The other tests
create and remove uniquely named fixture users. They never reset the database.
CI already discovers `live_*.py`, so no workflow change is needed.

These are storage checks. API session checks, mutual-follow authorization,
three-account HTTP regression, UI reload/retry behavior and the Docker smoke
test remain integration work.

### Implementation validation

Against base `e9aede1` with the repository's pinned Python dependencies:

- Python unit suite: 214 passed.
- Live database suite: 35 passed, including all 14 new FV-100 checks.
- Live checks used a fresh PostgreSQL 16.2 instance with migrations 001–006.
  The project's CI job separately uses PostgreSQL 17.
- Python compilation and `git diff --check` passed.
- Docker smoke testing and API/UI integration have not been performed for this change.
