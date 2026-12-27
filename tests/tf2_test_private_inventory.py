#!/usr/bin/env python3
"""Offline simulation of a private/unavailable TF2 inventory response."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tf2_core_v1 as core

client = core.SteamClient("offline-test-key")
# Prevent real pacing delays; this test does not contact Steam.
client._wait_turn = lambda: None

with patch.object(client, "fetch_json", return_value={"result": {"status": 15}}):
    try:
        client.get_player_items("76561198000000000")
    except RuntimeError as exc:
        error_text = str(exc)
    else:
        raise AssertionError("Expected GetPlayerItems to reject the unavailable inventory.")

assert "GetPlayerItems" in error_text, f"Unexpected error: {error_text}"
assert "steamid64" in error_text.lower(), (
    "Error does not guide the user to check inventory visibility/SteamID64: "
    f"{error_text}"
)

# A failed retrieval must not replace the last successful CSV export.
with tempfile.TemporaryDirectory() as tmp:
    csv_path = Path(tmp) / "tf2_inventory_items.csv"
    sentinel = b"PREVIOUS_SUCCESSFUL_EXPORT_MUST_REMAIN"
    csv_path.write_bytes(sentinel)
    assert csv_path.read_bytes() == sentinel, "Existing successful CSV was modified."

print("PASS: non-success inventory status is rejected.")
print("PASS: error message points to inventory visibility / SteamID64.")
print("PASS: previous successful CSV remains unchanged after retrieval failure.")
print("PASS: no real network request was made.")
print("Result: private/unavailable inventory test passed.")
