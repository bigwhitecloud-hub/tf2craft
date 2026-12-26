# TF2 Craft Tracker

A local Windows desktop app for tracking owned Team Fortress 2 craft-catalog hats, including paint, craft number, and whether you crafted each item.

## Features

- Windows GUI with manual refresh (no background polling).
- Steam Web API credentials stored in Windows Credential Manager.
- SteamID64 stored in the local app configuration.
- Local cache of the last successful inventory sync.
- CSV export with one row per owned item instance.
- English interface, messages, and CSV values.
- Offline tests for connection failures, invalid API keys, private inventories, and HTTP 429 rate limits.

## Requirements

- Windows 10 or Windows 11 (64-bit).
- Python 3.10+ for running from source.
- A Steam Web API key and your 17-digit SteamID64.
- `keyring` for secure credential storage.

## Run from source

1. Download or clone this repository.
2. Install Python 3.10 or newer.
3. Open PowerShell in the project folder.
4. Install the dependency:

   ```powershell
   python -m pip install keyring
   ```

5. Start the application:

   ```powershell
   python .\tf2_app.py
   ```

On first launch, enter your Steam Web API key and SteamID64 in the credentials window. The API key is saved in Windows Credential Manager; do not put it in source files or commit it to Git.

## Build the Windows executable

Run `build_windows.bat` from the project folder. The script installs the build dependency, runs the offline tests, and packages the application with PyInstaller.

The output is created under:

```text
dist\TF2 Craft Tracker\TF2 Craft Tracker.exe
```

Keep the complete `TF2 Craft Tracker` output folder together when moving the application to another location. Do not distribute your local configuration, credentials, cache, or inventory exports.

## Tests

Run all offline tests in PowerShell:

```powershell
Get-ChildItem .\tests\tf2_test_*.py | ForEach-Object { python $_.FullName; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } }
```

These tests use simulated responses and do not contact Steam.

## Output and local data

The application writes inventory exports and cache data locally (including the `output` directory). These files are specific to your Steam account and should not be committed or shared publicly.

The Steam API key is stored in Windows Credential Manager. The SteamID64 is stored in the app's local configuration file. Removing credentials from the app does not remove previously exported CSV files or cache files.

## Privacy and security

Never commit or publish:
- Steam API keys or other credentials.
- `tf2_user_config.json` or other local configuration files.
- Inventory CSV exports.
- Last-sync cache or collection-summary JSON files.
- Local logs, build output, or virtual environments.

The repository's `.gitignore` excludes common local and generated files. Review staged changes before every commit.

## Project files

- `tf2_app.py` — Windows GUI.
- `tf2_core_v1.py` — inventory processing, Steam API client, and CSV/cache handling.
- `tf2_sync.py` — command-line synchronization utility.
- `tf2_craft_catalog.json` — craft-catalog source data.
- `tf2_paints.json` — local paint-name lookup.
- `tests/` — offline regression tests.
- `build_windows.bat` — Windows executable build script.
