# AI-USAGE SUMMARY
# Authors: Daniel Winnie, Ji Wu, Yuchen Xu (original Docker app)
# Tools: OpenAI Codex (CLI agent), prompted by Daniel Winnie; Claude Code (Claude Opus), prompted by Daniel Winnie (router registration for events/auth/chat/plans/friends going); OpenAI Codex, prompted by Ji Wu (FV-117/118 demo-router registration)
# Overall AI Contribution: ~85% (Daniel's parts); 80% (Ji Wu's part)
# AI-Assisted Areas: application factory and router registration; OpenAI Codex for FV-120 session enforcement
# Human Contributions: Daniel Winnie: requirements and prompts, design choices (FastAPI, Docker layout, beginner-friendly comments), reviewed every change before committing, decided what to keep; Ji Wu: requirements, prompts, scope decisions, and review of FV-117/118 demo integration results
# Notes/Verification: unit tests in AI_Movie_Chatbot/tests (65 passing), manual checks in Swagger /docs

# Private friend messaging (Jibek Kelgenbaeva, FV-100):
# Tools and AI Contribution: ChatGPT 90%
# AI-Assisted Areas: Private messaging router registration
# and integration with the protected API router.
# Human Contributions: Feature requirements, implementation,
# and integration testing.
# Notes/Verification: All 226 backend regression tests passed.

"""Assemble the API. Importing this module does not start a server."""

from fastapi import APIRouter, Depends, FastAPI
from fastapi.responses import PlainTextResponse

from app.routes import (
    auth,
    chat,
    events,
    filter_demo,
    follows,
    friend_chat,
    friends_going,
    health,
    parser_demo,
    plans,
)


def create_app() -> FastAPI:
    """Create an independent application for Uvicorn or tests."""
    application = FastAPI(
        title="Event Planning API",
        description="API foundation for the team's event-planning application.",
        version="0.1.0",
    )
    application.include_router(health.router, prefix="/api")
    application.include_router(auth.router, prefix="/api")

    protected = APIRouter(
        dependencies=[Depends(auth.require_user)],
        responses={401: {"description": "Not logged in"}},
    )
    protected.include_router(events.router)
    protected.include_router(chat.router)
    protected.include_router(filter_demo.router)
    protected.include_router(parser_demo.router)
    protected.include_router(follows.router)
    protected.include_router(plans.router)
    protected.include_router(friends_going.router)
    # FV-100: Authenticated private friend messaging endpoints.
    # AI-Assisted: ChatGPT (OpenAI), prompted by Jibek Kelgenbaeva.
    protected.include_router(friend_chat.router)
    application.include_router(protected, prefix="/api")

    @application.get("/", response_class=PlainTextResponse, include_in_schema=False)
    async def status() -> str:
        # Keep the existing startup page useful while features are added.
        return "Boston Events Planner API is running"

    return application


app = create_app()
