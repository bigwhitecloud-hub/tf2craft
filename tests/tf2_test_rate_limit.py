#!/usr/bin/env python3
"""Offline HTTP 429 rate-limit tests for TF2 Craft Tracker.

No real network calls and no real waiting. Simulates 429 with and without
Retry-After and verifies the core stops immediately.
"""
from email.message import Message
from urllib.error import HTTPError
from unittest.mock import patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tf2_core_v1 as core


def simulate_429(retry_after=None):
    calls = {"count": 0}
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)

    def fake_urlopen(request, timeout=None):
        calls["count"] += 1
        raise HTTPError(
            url=request.full_url,
            code=429,
            msg="Too Many Requests (simulated)",
            hdrs=headers,
            fp=None,
        )

    client = core.SteamClient("OFFLINE_TEST_KEY", timeout=1)
    client._wait_turn = lambda: None

    with patch.object(core, "urlopen", side_effect=fake_urlopen), \
         patch.object(core.time, "sleep") as sleep_mock:
        try:
            client.fetch_json("GetSchemaItems", {"language": "en", "start": 0})
        except RuntimeError as exc:
            message = str(exc)
        else:
            raise AssertionError("Expected simulated HTTP 429 to raise RuntimeError.")

        assert calls["count"] == 1, f"429 should stop after one request; got {calls['count']}"
        assert sleep_mock.call_count == 0, "429 must not trigger automatic retry waits."
        assert "HTTP 429" in message and "requests stopped" in message, message
        return message


# A Retry-After longer than the 5-minute fallback must be respected.
message_header = simulate_429(600)
assert "600 seconds" in message_header, message_header
print("PASS: HTTP 429 with Retry-After: 600 is reported as a 600-second wait.")
print("PASS: exactly one simulated request; no automatic retry or sleep.")

# Missing Retry-After must use the 300-second minimum fallback.
message_fallback = simulate_429()
assert "300 seconds" in message_fallback, message_fallback
print("PASS: HTTP 429 without Retry-After uses the 300-second minimum.")
print("PASS: exactly one simulated request; no automatic retry or sleep.")

print("PASS: no real network request was made.")
print("Result: HTTP 429 rate-limit test passed.")
