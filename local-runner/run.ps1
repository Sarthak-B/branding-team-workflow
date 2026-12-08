# FlexiFunnels Studio - what the background task runs on Windows (hidden window, starts at sign-in).
# Updates the project, then runs the runner; if the runner stops, it starts it again after a few seconds.
$ErrorActionPreference = "Continue"
$Dir = Split-Path -Parent $PSScriptRoot
$State = Join-Path $HOME ".flexi-studio"
New-Item -ItemType Directory -Force -Path $State | Out-Null
$extra = @((Join-Path $HOME ".local\bin"), (Join-Path $env:APPDATA "npm"), (Join-Path $env:LOCALAPPDATA "Programs\Antigravity\bin"))
$env:Path = (($extra | Where-Object { Test-Path $_ }) -join ";") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUNBUFFERED = "1"; $env:FLEXI_SERVICE = "1"
$log = Join-Path $State "runner.log"

# only one copy at a time
$mutex = New-Object Threading.Mutex($false, "Local\FlexiFunnelsStudioRunner")
if (-not $mutex.WaitOne(0)) { exit 0 }

while ($true) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "update.ps1") *>> (Join-Path $State "update.log")
  Set-Location $Dir
  $py = Join-Path $Dir ".venv\Scripts\python.exe"
  if (Test-Path $py) {
    Add-Content -Path $log -Value ("---- runner start " + (Get-Date -Format s))
    & $py -m agent.local_server *>> $log
  }
  Start-Sleep -Seconds 8
}
