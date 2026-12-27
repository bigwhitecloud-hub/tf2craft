@echo off
setlocal
cd /d "%~dp0"
echo =============================================
echo TF2 Craft Tracker - Windows EXE build
echo =============================================

where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python launcher was not found. Install Python 3.13 from python.org and enable Add Python to PATH.
  pause
  exit /b 1
)

py -m pip install --upgrade pip
if errorlevel 1 goto :error
py -m pip install --upgrade keyring pyinstaller
if errorlevel 1 goto :error

echo.
echo Running offline tests...
for %%F in (tests\tf2_test_*.py) do (
  echo.
  echo --- %%F ---
  py "%%F"
  if errorlevel 1 goto :error
)

echo.
echo Building the Windows application...
py -m PyInstaller --noconfirm --clean --windowed --onedir --contents-directory "." --name "TF2 Craft Tracker" --add-data "tf2_craft_catalog.json;." --add-data "tf2_paints.json;." --collect-all keyring tf2_app.py
if errorlevel 1 goto :error

echo.
echo BUILD COMPLETE
echo Run: dist\TF2 Craft Tracker\TF2 Craft Tracker.exe
echo Keep the entire "TF2 Craft Tracker" folder together when moving the app.
echo Do not put it in Program Files; use a writable folder such as Downloads or Desktop.
pause
exit /b 0

:error
echo.
echo BUILD FAILED. Read the error above and send a screenshot or copy of the message.
pause
exit /b 1
