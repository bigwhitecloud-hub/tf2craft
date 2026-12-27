# TF2 Craft Tracker

A local Windows application for tracking Team Fortress 2 hats included in the project's craft catalog. It compares the catalog with a Steam inventory and records whether each item was crafted by the account owner.

## Features

- Tracks only catalog hats (`tf2_craft_catalog.json`).
- Shows catalog size, unique owned names, duplicate instances, collection progress, total hat instances, and items crafted by you.
- Stores the Steam Web API key in Windows Credential Manager through `keyring`.
- Stores SteamID64 locally in the application configuration file.
- Supports manual synchronization and keeps the last successful local result if an update fails.
- Exports the inventory to CSV, with one row per item instance.

## Requirements

- Windows 10/11
- Python 3.9 or newer
- `keyring` Python package

Install the dependency:

```powershell
python -m pip install keyring
```

## Run from source

Open PowerShell in the project directory and run:

```powershell
python .\tf2_app.py
```

On first launch, enter your Steam Web API key and your 17-digit SteamID64 in the Credentials dialog. The API key is stored in Windows Credential Manager; it is not written to the project files. SteamID64 is saved in `tf2_user_config.json` next to the application.

Use **Refresh** to manually synchronize with Steam. Do not close the application while synchronization is in progress. Use **Export to CSV** to save a copy of the latest successful inventory export.

## Project files

- `tf2_app.py` — Windows GUI.
- `tf2_core_v1.py` — Steam API client, inventory processing, statistics, and CSV/JSON output.
- `tf2_sync.py` — command-line synchronization utility.
- `tf2_craft_catalog.json` — curated list of craftable hats tracked by the application.
- `tf2_paints.json` — local paint-name lookup table.
- `tests/` — tests for API errors and inventory access conditions.
- `output/` — generated inventory, summary, and last-successful-sync files.

Do not commit API keys, personal credentials, or private inventory data to the repository.

## CSV fields

The inventory export contains one row per item instance. It includes Asset ID, item name, category, Defindex, paint, level, Craft #, Crafted by Me, and crafting method. Missing Craft # values are allowed; they do not indicate a processing error.

## Troubleshooting

- **Invalid SteamID64:** use the numeric 17-digit SteamID64 for an individual Steam account.
- **API key or access error:** verify the key and make sure the TF2 inventory is visible to the API.
- **HTTP 429:** Steam has rate-limited requests. Wait before trying again; do not repeatedly press Refresh.
- **No catalog hats found:** the application preserves the previous successful result rather than replacing it with an empty export.
- **Credential storage error:** install `keyring` with `python -m pip install keyring` and try again.

## Tests

Run all offline tests from the project directory in PowerShell:

```powershell
Get-ChildItem .\tests\tf2_test_*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE -ne 0) { throw "Test failed: $($_.Name)" } }
```
