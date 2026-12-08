# AI-USAGE SUMMARY
# Authors: Ryan Chiu
# Tools: Claude (Anthropic, claude.ai), prompted by Ryan Chiu
# Overall AI Contribution: ~90%
# AI-Assisted Areas: Gemini fallback parser for chat requests the rule-based parser cannot read; output validation; 15 s model wait (Claude Code (Claude Opus), prompted by Daniel Winnie)
# Human Contributions: Ryan Chiu: requirements, model and API choice (Gemini), API access setup, testing, reviewed and decided what to keep
# Notes/Verification: tests/test_ai_parser.py (model mocked, no network); one real Gemini call recorded in the PR

"""Fallback for chat requests the rule-based parser cannot read.

Asks a Gemini model for the same fields parse_event_request() returns. Returns
None on any problem (no key, timeout, HTTP error, bad JSON, invalid values), so
the caller keeps the original clarification. The API key is read from the
server's environment only and is never sent to the browser.
"""

import json
import os
import re
import urllib.parse
import urllib.request
from datetime import date, datetime, time

from app.request_parser import BOSTON, BOSTON_TIMEZONE

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Most model replies take about 1 s, but some take 4-5 s, so 5 s was too tight.
# The browser waits longer than this (REQUEST_TIMEOUT_MS in ChatPanel.jsx), so a
# slow model still ends in the clarification, not a "took too long" error.
TIMEOUT_SECONDS = 15
CATEGORIES = ("Music", "Arts", "Food", "Outdoors", "Social")
KEYS = ("category", "date", "time", "time_operator", "location", "location_operator")

PROMPT = """You turn a request for events in Boston into search filters.
Today in Boston is {today} ({weekday}).
Reply with one JSON object only, with exactly these keys:
- category: one of {categories}, or null
- date: YYYY-MM-DD, or null. Resolve words like "tomorrow" or "Friday" from today.
- time: HH:MM in 24-hour time, or null
- time_operator: "after", "before" or "at"; null when time is null
- location: a Boston neighborhood or place name, or null
- location_operator: "in" or "near"; null when location is null
If the request is not about finding an event, set every value to null."""


def parse_with_model(message: str, now: datetime) -> dict | None:
    """The parser's fields for `message` according to the model, or None."""
    api_key, model = os.environ.get("AI_API_KEY"), os.environ.get("AI_MODEL")
    if not api_key or not model:
        return None
    today = now.astimezone(BOSTON).date()
    prompt = PROMPT.format(today=today.isoformat(), weekday=today.strftime("%A"),
                           categories=", ".join(CATEGORIES))
    try:
        return _validate(json.loads(_call_model(api_key, model, prompt, message)))
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        # OSError covers timeouts and HTTP errors; ValueError covers bad JSON and bad dates.
        return None


def _call_model(api_key: str, model: str, prompt: str, message: str) -> str:
    """One Gemini request; returns the model's text (expected to be JSON)."""
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": prompt}]},
        "contents": [{"role": "user", "parts": [{"text": message}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }).encode()
    request = urllib.request.Request(
        API_URL.format(model=urllib.parse.quote(model)), data=body,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
    )
    # Bandit B310 reviewed: always the fixed https API_URL above; the model name is URL-quoted.
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310
        parts = json.load(response)["candidates"][0]["content"]["parts"]
    # Skip any "thought" parts; join the answer text.
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


def _validate(data: object) -> dict | None:
    """The model's answer in the parser's shape, or None if anything is off."""
    if not isinstance(data, dict):
        return None
    result = {key: data.get(key) for key in KEYS}
    if any(value is not None and not isinstance(value, str) for value in result.values()):
        return None
    if result["category"] is not None:
        result["category"] = result["category"].capitalize()
        if result["category"] not in CATEGORIES:
            return None
    if result["date"] is not None:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", result["date"]):
            return None
        date.fromisoformat(result["date"])  # ValueError for impossible dates like 2026-02-30
    if result["time"] is not None:
        if not re.fullmatch(r"[0-9]{2}:[0-9]{2}", result["time"]):
            return None
        time.fromisoformat(result["time"])  # ValueError for 25:00
    if result["time_operator"] not in (None, "after", "before", "at") or \
            (result["time"] is None) != (result["time_operator"] is None):
        return None
    if result["location_operator"] not in (None, "in", "near") or \
            (result["location"] is None) != (result["location_operator"] is None) or \
            len(result["location"] or "") > 100:
        return None
    if not any(result[key] for key in ("category", "date", "time", "location")):
        return None
    return {**result, "timezone": BOSTON_TIMEZONE, "needs_clarification": False}