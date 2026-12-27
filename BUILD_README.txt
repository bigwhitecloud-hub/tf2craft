TF2 CRAFT TRACKER - WINDOWS BUILD KIT

1. Extract this entire ZIP to a normal writable folder, for example:
   D:\Downloads\TF2 Craft Tracker Build

2. Make sure these two data files are beside tf2_app.py:
   tf2_craft_catalog.json
   tf2_paints.json
   (They are included in this build kit.)

3. Double-click build_windows.bat and wait for BUILD COMPLETE.
   The script installs PyInstaller and keyring, runs the offline tests,
   then creates the Windows GUI application.

4. Launch:
   dist\TF2 Craft Tracker\TF2 Craft Tracker.exe

IMPORTANT
- Keep the complete "TF2 Craft Tracker" output folder together. The EXE
  depends on files in that folder; do not move only the EXE by itself.
- Run it from a writable folder (Downloads/Desktop), not Program Files.
- The Steam API key is stored in Windows Credential Manager.
- SteamID64 and local cache/output are stored beside the application.
- No API key, SteamID64, inventory CSV, or previous cache is included here.
- The build process does not contact Steam.
