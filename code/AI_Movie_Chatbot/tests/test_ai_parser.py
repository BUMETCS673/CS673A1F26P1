# AI-USAGE SUMMARY
# Authors: Ryan Chiu
# Tools: Claude (Anthropic, claude.ai), prompted by Ryan Chiu
# Overall AI Contribution: ~90%
# AI-Assisted Areas: unit tests for the AI model fallback (FV-129); 15 s wait test (Claude Code (Claude Opus), prompted by Daniel Winnie)
# Human Contributions: Ryan Chiu: requirements, chose the test cases, ran and reviewed the tests
# Notes/Verification: python -m unittest discover -s tests -v; the model is always mocked (no network)

"""AI fallback tests. The model is always mocked: the PR checks have no network.

Run from AI_Movie_Chatbot: python -m unittest discover -s tests -v.
"""

import os
import unittest
import urllib.error
from unittest import mock

import test_chat
from app import ai_parser, chat

NOW = test_chat.NOW  # Sunday 2026-11-15, noon in Boston
QUESTION = "Any live music in Allston tomorrow evening?"  # the rule-based parser cannot read this
ALLSTON_MUSIC = {
    "category": "Music", "date": "2026-11-16", "time": "18:00", "time_operator": "after",
    "location": "Allston", "location_operator": "in",
    "timezone": "America/New_York", "needs_clarification": False,
}


class ModelInChatTests(unittest.TestCase):
    """The three required cases, through POST /api/chat with the fixture catalog."""

    # Reuse test_chat's fixture setup without rerunning its tests.
    setUp = test_chat.ChatApiTests.setUp
    ask = test_chat.ChatApiTests.ask
    ids = test_chat.ChatApiTests.ids

    def test_understood_requests_never_call_the_model(self):
        with mock.patch.object(chat, "parse_with_model") as model:
            self.assertEqual(self.ids("music"), ["fixture-06", "fixture-10"])
            self.assertEqual(self.ids("music tomorrow after 6pm in Allston"), ["fixture-06"])
        model.assert_not_called()

    def test_model_json_turns_into_events(self):
        with mock.patch.object(chat, "parse_with_model", return_value=ALLSTON_MUSIC) as model:
            data = self.ask(QUESTION)
        model.assert_called_once()
        self.assertFalse(data["interpretation"]["needs_clarification"])
        self.assertEqual([event["id"] for event in data["events"]], ["fixture-06"])

    def test_model_failure_keeps_the_clarification(self):
        failures = {
            "returns None": {"return_value": None},
            "raises": {"side_effect": RuntimeError("model down")},
            "times out": {"side_effect": TimeoutError()},
        }
        for name, behaviour in failures.items():
            with self.subTest(name), mock.patch.object(chat, "parse_with_model", **behaviour):
                data = self.ask(QUESTION)
                self.assertTrue(data["interpretation"]["needs_clarification"])
                self.assertEqual(data["events"], [])


class ParseWithModelTests(unittest.TestCase):
    """parse_with_model itself, with the Gemini call (_call_model) mocked."""

    def setUp(self):
        env = mock.patch.dict(os.environ, {"AI_API_KEY": "test-key", "AI_MODEL": "test-model"})
        env.start()
        self.addCleanup(env.stop)

    def model_replies(self, text):
        return mock.patch.object(ai_parser, "_call_model", return_value=text)

    def test_valid_json_becomes_the_parser_fields(self):
        with self.model_replies(
            '{"category": "music", "date": "2026-11-16", "time": "18:00", '
            '"time_operator": "after", "location": "Allston", "location_operator": "in"}'
        ):
            self.assertEqual(ai_parser.parse_with_model(QUESTION, NOW), ALLSTON_MUSIC)

    def test_bad_answers_return_none(self):
        for text in (
            "not json",
            '{"category": "Movies"}',              # unknown category
            '{"date": "2026-02-30"}',              # impossible date
            '{"date": "Friday"}',                  # not YYYY-MM-DD
            '{"time": "18:00"}',                   # time without an operator
            '{"location": "Allston"}',             # place without an operator
            '{"category": null, "date": null}',    # nothing understood
            '["Music"]',                           # not an object
        ):
            with self.subTest(text=text), self.model_replies(text):
                self.assertIsNone(ai_parser.parse_with_model(QUESTION, NOW))

    def test_network_problems_return_none(self):
        busy = urllib.error.HTTPError("https://example.test", 503, "Service Unavailable", None, None)
        for error in (TimeoutError(), busy):
            with self.subTest(error=error), \
                    mock.patch.object(ai_parser, "_call_model", side_effect=error):
                self.assertIsNone(ai_parser.parse_with_model(QUESTION, NOW))

    def test_model_call_waits_up_to_15_seconds(self):
        with mock.patch.object(ai_parser.urllib.request, "urlopen", side_effect=TimeoutError()) as urlopen:
            self.assertIsNone(ai_parser.parse_with_model(QUESTION, NOW))
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 15)

    def test_missing_key_skips_the_model(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(ai_parser, "_call_model") as call:
            self.assertIsNone(ai_parser.parse_with_model(QUESTION, NOW))
        call.assert_not_called()


if __name__ == "__main__":
    unittest.main()