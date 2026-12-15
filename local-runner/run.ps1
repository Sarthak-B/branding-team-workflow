# Creator Studio - what the background task runs on Windows (hidden window, starts at sign-in).
# Updates the project, then runs the runner; if the runner stops, it starts it again after a few seconds.
$ErrorActionPreference = "Continue"
$Dir = Split-Path -Parent $PSScriptRoot
$State = Join-Path $HOME ".creator-studio"
# an older install kept its settings in another .<name>-studio folder: move it here once (found by its pairing token)
if (-not (Test-Path $State)) {
  $old = Get-ChildItem -Path $HOME -Directory -Force -Filter ".*-studio" -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName "runner-token") } | Select-Object -First 1
  if ($old) { try { Move-Item -LiteralPath $old.FullName -Destination $State -ErrorAction Stop } catch {} }
}
New-Item -ItemType Directory -Force -Path $State | Out-Null
$extra = @((Join-Path $HOME ".local\bin"), (Join-Path $env:APPDATA "npm"), (Join-Path $env:LOCALAPPDATA "Programs\Antigravity\bin"))
$env:Path = (($extra | Where-Object { Test-Path $_ }) -join ";") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUNBUFFERED = "1"; $env:STUDIO_SERVICE = "1"
$log = Join-Path $State "runner.log"

# only one copy at a time
$mutex = New-Object Threading.Mutex($false, "Local\CreatorStudioRunner")
if (-not $mutex.WaitOne(0)) { exit 0 }

while ($true) {
  # Windows PowerShell's *>> writes UTF-16, which scrambles the log next to UTF-8 lines: keep every log plain UTF-8
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "update.ps1") 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath (Join-Path $State "update.log") -Append -Encoding utf8
  Set-Location $Dir
  $py = Join-Path $Dir ".venv\Scripts\python.exe"
  if (Test-Path $py) {
    Add-Content -Path $log -Encoding utf8 -Value ("---- runner start " + (Get-Date -Format s))
    & $py -m agent.local_server 2>&1 | ForEach-Object { "$_" } | Out-File -FilePath $log -Append -Encoding utf8
  }
  Start-Sleep -Seconds 8
}
