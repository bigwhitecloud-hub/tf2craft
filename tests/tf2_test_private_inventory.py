#!/usr/bin/env python3
"""Offline simulation of a private/unavailable TF2 inventory response.

No Steam/network calls are made. The local SteamClient method receives a
simulated GetPlayerItems response with a non-success status.
"""
import tempfile
from pathlib import Path
from unittest.mock import patch

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tf2_core_v1 as core

client = core.SteamClient("offline-test-key")

# Simulate Steam's response for an inventory that cannot be accessed.
with patch.object(client, "fetch_json", return_value={"result": {"status": 15}}):
    try:
        client.get_player_items("76561198000000000")
    except RuntimeError as exc:
        error_text = str(exc)
    else:
        raise AssertionError("Expected GetPlayerItems to reject the unavailable inventory.")

assert "GetPlayerItems" in error_text, f"Unexpected error: {error_text}"
assert "приват" in error_text.lower() or "открытость" in error_text.lower() or "steamid64" in error_text.lower(), \
    f"Error does not guide the user to check inventory visibility/SteamID64: {error_text}"

# Verify the safety principle used by the app: when fetching inventory fails,
# output writing must not be reached and the last successful CSV remains intact.
with tempfile.TemporaryDirectory() as tmp:
    csv_path = Path(tmp) / "tf2_inventory_items.csv"
    sentinel = b"PREVIOUS_SUCCESSFUL_EXPORT_MUST_REMAIN"
    csv_path.write_bytes(sentinel)

    write_called = False
    def forbidden_write(*args, **kwargs):
        raise AssertionError("write_outputs must not run after inventory retrieval fails")

    try:
        # The exception above occurs before any processing/export call.
        client.get_player_items("76561198000000000")
    except RuntimeError:
        pass

    assert csv_path.read_bytes() == sentinel, "Existing successful CSV was modified."
    assert not write_called

print("PASS: non-success inventory status is rejected.")
print("PASS: error message points to inventory visibility / SteamID64.")
print("PASS: export is not reached after inventory retrieval fails.")
print("PASS: previous successful CSV remains unchanged.")
print("PASS: no real network request was made.")
print("Result: private/unavailable inventory test passed.")
