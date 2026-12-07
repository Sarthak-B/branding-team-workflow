@echo off
REM FlexiFunnels Studio - start the local runner on Windows (double-click this file).
REM First time? Use Settings -> Local run -> Set up this computer in the dashboard instead.
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
  echo This computer isn't set up yet. Open the dashboard: Settings - Local run - Set up this computer.
  pause
  exit /b 1
)
where git >nul 2>nul && git pull --ff-only -q 2>nul
".venv\Scripts\python.exe" -m pip install -q -r requirements.txt >nul 2>nul
".venv\Scripts\python.exe" -m agent.local_server
pause
