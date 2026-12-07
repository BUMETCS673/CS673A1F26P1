# AI-USAGE SUMMARY
# Author: Ji Wu (FV-100 permissions owner)
# Tools: OpenAI Codex
# Overall AI Contribution: Codex drafted the permission helpers and integration contract.
# AI-Assisted Areas: Participant checks, mutual-follow checks, and HTTP error mapping.
# Human Contributions: Ji Wu supplied the team plan and acceptance criteria.
# Notes/Verification: tests/test_private_chat_permissions.py exercises the contract with stubs.

"""FV-100 route guards for the signed-in account and a server-loaded chat row."""

from collections.abc import Callable, Iterable, Mapping

import psycopg
from fastapi import HTTPException

from app import plans
from app.database import DatabaseConfigurationError

FriendLookup = Callable[[int, int], dict | None]
Conversation = Mapping[str, object]


def private_chat_not_found() -> HTTPException:
    """Use the same response for a missing chat and a chat the user cannot access."""
    return HTTPException(status_code=404, detail="Private chat not found.")


def _mutual_friend(lookup: FriendLookup, actor_id: int, friend_id: int) -> dict | None:
    try:
        return lookup(actor_id, friend_id)
    except (psycopg.Error, DatabaseConfigurationError):
        raise HTTPException(status_code=503, detail="Private chat is unavailable.") from None


def require_chat_friend(
    actor_id: int, friend_id: int, *, lookup: FriendLookup = plans.mutual_friend,
) -> dict:
    """Authorize opening a chat and return the peer's public profile."""
    if actor_id == friend_id:
        raise HTTPException(status_code=400, detail="Choose another user.")
    friend = _mutual_friend(lookup, actor_id, friend_id)
    if friend is None:
        raise private_chat_not_found()
    return friend


def _peer_id(actor_id: int, conversation: Conversation | None) -> int | None:
    if conversation is None:
        return None
    low = conversation.get("user_low_id")
    high = conversation.get("user_high_id")
    if type(low) is not int or type(high) is not int or not 0 < low < high:
        return None
    if actor_id == low:
        return high
    if actor_id == high:
        return low
    return None


def require_chat_access(
    actor_id: int, conversation: Conversation | None, *,
    lookup: FriendLookup = plans.mutual_friend,
) -> dict:
    """Check membership and current mutual follows before reading or sending."""
    friend_id = _peer_id(actor_id, conversation)
    if friend_id is None:
        raise private_chat_not_found()
    return require_chat_friend(actor_id, friend_id, lookup=lookup)


def visible_chats(
    actor_id: int, conversations: Iterable[Conversation], *,
    lookup: FriendLookup = plans.mutual_friend,
) -> list[tuple[Conversation, dict]]:
    """Return visible rows and peer profiles in the candidate list's original order."""
    visible = []
    for conversation in conversations:
        friend_id = _peer_id(actor_id, conversation)
        if friend_id is None:
            continue
        friend = _mutual_friend(lookup, actor_id, friend_id)
        if friend is not None:
            visible.append((conversation, friend))
    return visible
