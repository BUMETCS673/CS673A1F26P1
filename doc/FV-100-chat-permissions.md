# FV-100 Private Chat Permissions

Ji Wu owns the permission checks and three-account regression. Daniel's API can use `app.private_chat_permissions` with the existing session dependency and Yuchen's conversation rows. The helper defaults to the same mutual-follow lookup used by Friends Going. The tests inject an in-memory lookup and run the real `require_user` dependency with three fixture sessions.

## API wiring

Take the actor ID from `require_user` for every operation. The request may choose a peer or a conversation ID. The sender ID comes from the session. Use storage-provided `user_low_id` and `user_high_id` to check the participants.

| Route | Guard | Where to call it |
| --- | --- | --- |
| `POST /api/private-chats` | `require_chat_friend(actor_id, friend_id)` | Before creating or returning the conversation. The result is the peer's public profile. |
| `GET /api/private-chats` | `visible_chats(actor_id, rows)` | Scope the storage query to the actor and filter before serializing or applying any response count or page limit. The result pairs each visible row with its peer profile. |
| `GET /api/private-chats/{id}/messages` | `require_chat_access(actor_id, row)` | Resolve the conversation with `private_chat.get_conversation(id, actor_id)`, then authorize before reading messages. |
| `POST /api/private-chats/{id}/messages` | `require_chat_access(actor_id, row)` | Resolve and authorize before inserting or returning a retry result. Pass the authenticated actor to storage and preserve `client_message_id`. |

Map storage `ConversationNotFoundError` to `private_chat_not_found()`. Missing conversations, nonparticipants, and absent mutual follows get the same `404 Private chat not found.` on open, history, and send. The list omits inaccessible rows. A self-open is `400`, a missing or invalid session is `401`, and a permission lookup failure returns a generic `503`. Handle storage outages with the API's generic `503` as well.

The current rule follows the Friends frontend mock. A conversation is visible and writable only while both participants follow one another. Unfollowing blocks access on the next request. The existing conversation and its messages are retained so access can resume if the users follow each other again. The guard checks eligibility per request. If the team requires a strict ordering between a concurrent unfollow and a send, perform the check and write under a shared database transaction with the necessary locking.

## Three-account regression

Run the standalone checks from `code/AI_Movie_Chatbot`.

```bash
python -m unittest discover -s tests -p "test_private_chat_permissions.py" -v
```

Once the API and storage are integrated, repeat these cases with three accounts on a test deployment. Use separate sessions for Alice, Bob, and Charlie.

| Setup or request | Expected result |
| --- | --- |
| Alice and Bob follow each other, then each opens the chat. | Both get the same conversation ID and see it in their lists. |
| Alice and Bob each send, then each reloads history. | Both messages are visible with the sender from the corresponding session. |
| Charlie lists his chats and tries history and send against Alice and Bob's conversation ID. | The list excludes their chat. History and send return the same `404` as an unknown conversation ID. The original history stays unchanged. |
| Charlie and Alice follow each other and open a separate chat. Repeat Charlie's checks. | Charlie sees his own chat and still cannot list, read, or send to Alice and Bob's chat. |
| Bob unfollows Alice. Both participants repeat open, list, history, and send. | Open, history, and send return `404`. The conversation disappears from both lists. Following back restores visibility to the existing history. |
| Repeat the four operations without a valid session. | All operations return `401`. |

| AI tool | Assistance | Team input |
| --- | --- | --- |
| OpenAI Codex | Drafted the route guard, stub HTTP tests, and integration notes. | Ji Wu supplied the task scope and acceptance criteria. The current frontend mock informed the follow policy. |
