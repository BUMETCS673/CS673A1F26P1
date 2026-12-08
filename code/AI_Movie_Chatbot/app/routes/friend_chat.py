# Authors: Jibek Kelgenbaeva
# Tools and AI Contribution: ChatGPT 90%
# AI-Assisted Areas: FastAPI endpoints, request validation,
# session authentication, authorization, and error handling (FV-100).
# Human Contributions: Jibek Kelgenbaeva: feature requirements,
# acceptance criteria, and implementation scope.
# Notes/Verification: Manually verified through three-account
# localhost testing, including message sending, retrieval,
# persistence, authorization, duplicate prevention, failed
# message retry, and private conversation listing.

from typing import Annotated
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field, ConfigDict

from app import friend_chat
from app.database import DatabaseConfigurationError
from app.routes.auth import require_user


router = APIRouter(tags=["friend-chat"])

# Retrieve the currently signed-in user.
CurrentUser = Annotated[dict, Depends(require_user)]

UserId = Annotated[int, Path(ge=1, le=2147483647)]
ConversationId = Annotated[int, Path(ge=1, le=9223372036854775807)]


# Defines the required fields for sending a message.
class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=2000)
    client_message_id: UUID


# Return a safe error when the database is unavailable.
def database_unavailable():
    return HTTPException(
        status_code=503,
        detail="The private messaging service is unavailable."
    )


# Create or retrieve a conversation with a friend.
@router.post("/friend-chat/conversations/{friend_id}")
def open_conversation(friend_id: UserId, user: CurrentUser):

    try:
        return friend_chat.open_conversation(
            user["id"], friend_id
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=403, detail=str(error)
        ) from None

    except (psycopg.Error, DatabaseConfigurationError):
        raise database_unavailable() from None

    except ValueError as error:
        raise HTTPException(
            status_code=400, detail=str(error)
        ) from None


# Send a message to a private conversation.
@router.post("/friend-chat/{conversation_id}/messages")
def send_message(
    conversation_id: ConversationId,
    request: MessageRequest,
    user: CurrentUser
):

    try:
        return friend_chat.send_message(
            conversation_id,
            user["id"],
            request.text,
            request.client_message_id
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=403, detail=str(error)
        ) from None

    except ValueError as error:
        raise HTTPException(
            status_code=400, detail=str(error)
        ) from None

    except (psycopg.Error, DatabaseConfigurationError):
        raise database_unavailable() from None


# Retrieve the message history of a private conversation.
@router.get("/friend-chat/{conversation_id}/messages")
def get_messages(
    conversation_id: ConversationId,
    user: CurrentUser
):

    try:
        return friend_chat.get_messages(
            conversation_id, user["id"]
        )

    except PermissionError as error:
        raise HTTPException(
            status_code=403, detail=str(error)
        ) from None

    except (psycopg.Error, DatabaseConfigurationError):
        raise database_unavailable() from None

# FV-100: List private conversations for the signed-in user.
@router.get("/friend-chat/conversations")
def list_conversations(user: CurrentUser):

    try:
        return friend_chat.list_conversations(user["id"])

    except (psycopg.Error, DatabaseConfigurationError):
        raise database_unavailable() from None