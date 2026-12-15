# Creator Studio - started by the dashboard's "Start the runner" button (a flexistudio:// link). Windows.
# Starts the background runner if it isn't running; "flexistudio://restart" restarts it. Hidden: no window.
param([string]$Link = "")
$ErrorActionPreference = "SilentlyContinue"
$Here = $PSScriptRoot; $Dir = Split-Path -Parent $Here
$State = Join-Path $HOME ".flexi-studio"; New-Item -ItemType Directory -Force -Path $State | Out-Null
$Port = if ($env:FLEXI_RUNNER_PORT) { $env:FLEXI_RUNNER_PORT } else { "8787" }
$Want = if ($Link -like "*restart*") { "restart" } else { "start" }
Add-Content -Path (Join-Path $State "wake.log") -Value ((Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " link: $Want")
function Health { try { (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2).StatusCode -eq 200 } catch { $false } }
if ($Want -eq "start" -and (Health)) { exit 0 }
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and ($_.CommandLine -like '*agent.local_server*' -or $_.CommandLine -like '*local-runner\run.ps1*') } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 2
$started = $false
foreach ($t in @("Creator Studio Runner", "FlexiFunnels Studio Runner")) {
  if (-not $started) { try { Start-ScheduledTask -TaskName $t -ErrorAction Stop; $started = $true } catch {} }
}
if (-not $started) { Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Here 'run.ps1')) }
exit 0
