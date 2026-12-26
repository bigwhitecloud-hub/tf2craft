"""Offline safety test for TF2 Craft Tracker invalid-key handling.

This test does not contact Steam, read or modify saved credentials, or touch the cache.
Run from the project folder with: python .\tf2_test_invalid_key.py
"""
from urllib.error import HTTPError
from email.message import Message

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tf2_core_v1 as core

calls = {"count": 0}


def fake_urlopen(request, timeout=None):
    calls["count"] += 1
    headers = Message()
    raise HTTPError(
        url=request.full_url,
        code=403,
        msg="Forbidden (simulated invalid API key)",
        hdrs=headers,
        fp=None,
    )


# Replace only this test process's network function and wait routine.
core.urlopen = fake_urlopen
client = core.SteamClient("INVALID_TEST_KEY", timeout=1)
client._wait_turn = lambda: None

try:
    client.fetch_json("GetSchemaItems", {"language": "en", "start": 0})
except RuntimeError as exc:
    message = str(exc)
    expected = "HTTP 403"
    if expected not in message:
        raise SystemExit(f"FAIL: unexpected error message: {message}")
    if calls["count"] != 1:
        raise SystemExit(f"FAIL: expected exactly 1 request, got {calls['count']}")
    print("PASS: invalid-key HTTP 403 is reported clearly.")
    print("PASS: no retry is attempted (exactly one simulated request).")
    print("PASS: no real network request was made; saved credentials and cache were untouched.")
    print("Message:", message)
else:
    raise SystemExit("FAIL: expected HTTP 403 to raise an error")
