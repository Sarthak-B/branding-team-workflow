# Creator Studio - (re)start the background runner on Windows, then open the dashboard.
# Started by start-windows.bat (double-click). Every problem ends in a plain-English line saying what to do.
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$Here = $PSScriptRoot
$Dir = Split-Path -Parent $Here
$State = Join-Path $HOME ".flexi-studio"
$Port = if ($env:FLEXI_RUNNER_PORT) { $env:FLEXI_RUNNER_PORT } else { "8787" }
$Dash = "https://sb.flexifunnels.com/branding"
function Say([string]$m, [string]$c = "Gray") { Write-Host ("  " + $m) -ForegroundColor $c }
function Health { try { $r = Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2; return $r.StatusCode -eq 200 } catch { return $false } }
function Tail([string]$f, [int]$n) { if (Test-Path $f) { Get-Content $f -Tail $n -ErrorAction SilentlyContinue | ForEach-Object { Say ("  " + $_) "DarkGray" } } }

# 1) set up at all?
$py = Join-Path $Dir ".venv\Scripts\python.exe"
if (-not (Test-Path $py) -or -not (Test-Path (Join-Path $Dir "agent\local_server.py"))) {
  Say "This PC isn't set up for Creator Studio yet (no runner in $Dir)." Yellow
  Say "Open the dashboard -> Settings -> This computer -> Windows -> copy the setup command," Yellow
  Say "then paste it into PowerShell or Command Prompt and press Enter. It installs everything." Yellow
  Start-Process $Dash; exit 2
}

# 2) files downloaded from the internet can be blocked by Windows ("Mark of the Web") - unblock ours
Get-ChildItem -Path $Here -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue

# 3) already running? just open the dashboard
if (Health) { Say "The runner is already running." Green; Start-Process $Dash; exit 0 }

# 4) stop leftovers, then start the background task (or the runner directly)
Say "Starting the runner..."
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -and ($_.CommandLine -like '*agent.local_server*' -or $_.CommandLine -like '*local-runner\run.ps1*') } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
$started = $false
foreach ($t in @("Creator Studio Runner", "FlexiFunnels Studio Runner")) {
  if (-not $started) { try { Start-ScheduledTask -TaskName $t -ErrorAction Stop; $started = $true; Say "Background task started ($t)." } catch {} }
}
if (-not $started) {
  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Here 'run.ps1'))
  Say "Started the runner directly (no background task found - run setup again to make it start at sign-in)."
}

# 5) wait for it (the first start after an update can take a minute)
Write-Host -NoNewline "  Waiting for it to answer"
for ($i = 0; $i -lt 60; $i++) {
  if (Health) { Write-Host ""; Say "Runner is running. Opening the dashboard - you can close this window." Green; Start-Process $Dash; exit 0 }
  Write-Host -NoNewline "."; Start-Sleep -Seconds 2
}
Write-Host ""

# 6) it didn't come up: say why
Say "The runner didn't start. Here's why:" Red
$busy = $null; try { $busy = Get-NetTCPConnection -LocalPort ([int]$Port) -State Listen -ErrorAction Stop | Select-Object -First 1 } catch {}
if ($busy) { $pn = (Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue).ProcessName; Say "Port $Port is taken by another program ($pn). Close it or restart the PC, then double-click start-windows.bat again." Yellow }
$log = Join-Path $State "runner.log"; $ulog = Join-Path $State "update.log"
if (Test-Path $log) { Say "Last lines of the runner log ($log):" Yellow; Tail $log 15 }
else { Say "The runner never wrote a log, so it never started. Run the setup command again (Settings -> This computer -> Windows)." Yellow }
if (Test-Path $ulog) { Say "Last lines of the update log:" Yellow; Tail $ulog 6 }
Say "Still stuck? Send a screenshot of this window." Yellow
exit 1
