@echo off
REM Creator Studio - restart the background runner on Windows (double-click). It also picks up the newest version.
REM Not set up yet? Use the dashboard: Settings - Local run - Set up this computer.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$p = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and ($_.CommandLine -like '*agent.local_server*' -or $_.CommandLine -like '*local-runner\run.ps1*') }; $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 2;" ^
  "try { Start-ScheduledTask -TaskName 'Creator Studio Runner' -ErrorAction Stop } catch { try { Start-ScheduledTask -TaskName 'FlexiFunnels Studio Runner' -ErrorAction Stop } catch { Start-Process powershell.exe -WindowStyle Hidden -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','%~dp0run.ps1' } };" ^
  "Write-Host 'Restarting the Creator Studio runner...'; for ($i=0; $i -lt 45; $i++) { try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8787/health -TimeoutSec 2 | Out-Null; Write-Host 'Runner is running. You can close this window.'; exit 0 } catch { Start-Sleep 2 } }; Write-Host 'The runner did not come back. Last log lines:'; Get-Content (Join-Path $HOME '.flexi-studio\runner.log') -Tail 15"
pause
