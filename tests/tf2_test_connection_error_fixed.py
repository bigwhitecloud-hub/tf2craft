#!/usr/bin/env python3
"""Offline test for TF2 Craft Tracker connection-error retry behavior.

No network requests are made. The test imports the local core, replaces its
HTTP opener with a simulated connection failure, and replaces sleep so no
real waiting occurs.
"""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import math

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tf2_core_v1 as core


sleep_calls = []
request_calls = []

def fake_urlopen(*args, **kwargs):
    request_calls.append((args, kwargs))
    raise core.URLError("simulated offline connection")

def fake_sleep(seconds):
    sleep_calls.append(seconds)

client = core.SteamClient("offline-test-key")

with patch.object(core, "urlopen", side_effect=fake_urlopen), \
     patch.object(core.time, "sleep", side_effect=fake_sleep):
    try:
        client.fetch_json("GetSchemaItems", {"key": "offline-test-key"})
    except Exception as exc:
        error_text = str(exc)
    else:
        raise AssertionError("Expected a connection error, but no error was raised.")

assert len(request_calls) == 3, f"Expected 3 attempts, got {len(request_calls)}"
assert len(sleep_calls) == 4, f"Expected retry waits plus pacing sleeps; got {sleep_calls}"

# Retry waits must be 30 and 120 seconds. The 2-second pacing intervals
# are floats and can differ by tiny rounding errors, so compare tolerantly.
retry_waits = [value for value in sleep_calls if math.isclose(value, 30.0) or math.isclose(value, 120.0)]
pacing_waits = [value for value in sleep_calls if math.isclose(value, 2.0, abs_tol=0.01)]

assert retry_waits == [30, 120], f"Unexpected retry waits: {sleep_calls}"
assert len(pacing_waits) == 2, f"Expected two ~2-second pacing waits: {sleep_calls}"
assert "соедин" in error_text.lower() or "connection" in error_text.lower() or "url" in error_text.lower(), \
    f"Error message does not clearly indicate a connection problem: {error_text}"

print("PASS: connection failure is reported.")
print("PASS: exactly 3 attempts were made (1 initial + 2 retries).")
print("PASS: retry delays are 30 and 120 seconds (simulated, no real waiting).")
print("PASS: 2-second request pacing was applied (floating-point tolerance used).")
print("PASS: no real network request was made.")
print("Result: offline connection-error test passed.")
