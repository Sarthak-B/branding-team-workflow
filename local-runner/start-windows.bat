@echo off
title Creator Studio
REM Creator Studio - double-click to (re)start the background runner on this PC and open the dashboard.
REM The steps live in start-windows.ps1 next to this file; this file only starts it and keeps the window open.
echo.
echo   Creator Studio
echo   --------------
echo.
if not exist "%~dp0start-windows.ps1" goto missing
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-windows.ps1"
echo.
pause
exit /b

:missing
echo   This file has to stay in the "local-runner" folder inside "Creator Studio".
echo   If you opened it from inside a ZIP, extract the whole folder first.
echo.
echo   Not set up yet? Open the dashboard - Settings - This computer - Windows,
echo   copy the setup command and paste it into PowerShell or Command Prompt.
start "" "https://sb.flexifunnels.com/branding"
echo.
pause
