# AI-USAGE SUMMARY
# Author: Ji Wu (FV-100 integration)
# Tool: OpenAI Codex
# Overall AI Contribution: Codex drafted the route and response wiring.
# AI-Assisted Areas: Validation, error mapping, actor-scoped routes, and retry responses.
# Human Contributions: Ji Wu requested the integration and supplied the team acceptance criteria.
# Notes/Verification: tests/live_private_chat_api.py runs the real routes with PostgreSQL.

"""FV-100 HTTP contract used by the Friends frontend."""

from collections.abc import Mapping
from datetime import datetime
from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app import private_chat as storage
from app.database import DatabaseConfigurationError
from app.private_chat_permissions import (
    private_chat_not_found, require_chat_access, require_chat_friend, visible_chats,
)
from app.routes.follows import CurrentUser, PublicUser

router = APIRouter(prefix="/private-chats", tags=["private chat"])
ConversationId = Annotated[int, Path(ge=1, le=9_223_372_036_854_775_807)]
AfterId = Annotated[int | None, Query(ge=0, le=9_223_372_036_854_775_807)]
HistoryLimit = Annotated[int, Query(ge=1, le=storage.MAX_HISTORY_LIMIT)]


class OpenChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    friend_id: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: Annotated[str, Field(min_length=1, max_length=2000)]
    client_message_id: UUID

    @field_validator("text")
    @classmethod
    def nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message text cannot be blank.")
        return value


class Conversation(BaseModel):
    id: int
    friend: PublicUser
    last_message_at: datetime | None


class ConversationList(BaseModel):
    conversations: list[Conversation]


class Message(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    text: str
    client_message_id: UUID
    created_at: datetime


class MessagePage(BaseModel):
    messages: list[Message]


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Private chat is unavailable.")


def _conversation_response(row: Mapping[str, object], friend: dict) -> dict:
    return {"id": row["id"], "friend": friend, "last_message_at": row["last_message_at"]}


def _message_response(row: dict) -> dict:
    message = row.copy()
    message["text"] = message.pop("body")
    return message


def _require_access(conversation_id: int, actor_id: int) -> None:
    row = storage.get_conversation(conversation_id, actor_id)
    require_chat_access(actor_id, row)


@router.post("", response_model=Conversation)
def open_chat(request: OpenChatRequest, user: CurrentUser) -> dict:
    actor_id = user["id"]
    friend = require_chat_friend(actor_id, request.friend_id)
    try:
        row = storage.get_or_create_conversation(actor_id, request.friend_id)
    except (storage.ConversationNotFoundError, psycopg.errors.ForeignKeyViolation):
        raise private_chat_not_found() from None
    except (psycopg.Error, DatabaseConfigurationError):
        raise _unavailable() from None
    return _conversation_response(row, friend)


@router.get("", response_model=ConversationList)
def list_chats(user: CurrentUser) -> dict:
    actor_id = user["id"]
    try:
        rows = storage.list_conversations(actor_id)
    except (psycopg.Error, DatabaseConfigurationError):
        raise _unavailable() from None
    return {"conversations": [
        _conversation_response(row, friend) for row, friend in visible_chats(actor_id, rows)
    ]}


@router.get("/{conversation_id}/messages", response_model=MessagePage)
def list_messages(
    conversation_id: ConversationId, user: CurrentUser,
    after: AfterId = None, limit: HistoryLimit = storage.HISTORY_LIMIT,
) -> dict:
    actor_id = user["id"]
    try:
        _require_access(conversation_id, actor_id)
        rows = storage.list_messages(conversation_id, actor_id, limit, after_id=after)
    except storage.ConversationNotFoundError:
        raise private_chat_not_found() from None
    except (psycopg.Error, DatabaseConfigurationError):
        raise _unavailable() from None
    return {"messages": [_message_response(row) for row in rows]}


@router.post(
    "/{conversation_id}/messages", response_model=Message, status_code=201,
    responses={200: {"model": Message, "description": "Original message returned for an identical retry"}},
)
def send_message(
    conversation_id: ConversationId, request: SendMessageRequest, response: Response, user: CurrentUser,
) -> dict:
    actor_id = user["id"]
    try:
        _require_access(conversation_id, actor_id)
        row, created = storage.save_message_with_status(
            conversation_id, actor_id, request.client_message_id, request.text,
        )
    except storage.ConversationNotFoundError:
        raise private_chat_not_found() from None
    except storage.MessageConflictError:
        raise HTTPException(status_code=409, detail="Retry key already used for a different message.") from None
    except (psycopg.Error, DatabaseConfigurationError):
        raise _unavailable() from None
    if not created:
        response.status_code = 200
    return _message_response(row)
