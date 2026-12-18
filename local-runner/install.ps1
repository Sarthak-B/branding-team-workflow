# Creator Studio - one-paste setup for a Windows PC, started from the dashboard.
# Works when pasted into Command Prompt or PowerShell (no admin needed):
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/local-runner/install.ps1))) <pairing-token> <progress-channel>"
# Installs everything this PC needs: uv + Python 3.12 + every Python package, the renderer browser, the cutout model,
# Claude Code and Google Chrome (for B-roll); then runs the runner as a hidden background task that starts at sign-in,
# restarts itself if it stops, updates itself from GitHub and keeps the PC awake while plugged in.
# Each step is also shown live in the dashboard (private random ntfy.sh channel). The pairing token is never sent anywhere.

param([string]$Token = "", [string]$Chan = "")

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Repo = "Sarthak-B/branding-team-workflow"
$Dir = if ($env:STUDIO_DIR) { $env:STUDIO_DIR } else { Join-Path $HOME "Creator Studio" }
$State = Join-Path $HOME ".creator-studio"
# an older install kept its settings in another .<name>-studio folder: move it here once (found by its pairing token)
if (-not (Test-Path $State)) {
  $old = Get-ChildItem -Path $HOME -Directory -Force -Filter ".*-studio" -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName "runner-token") } | Select-Object -First 1
  if ($old) { try { Move-Item -LiteralPath $old.FullName -Destination $State -ErrorAction Stop } catch {} }
}
$Port = if ($env:STUDIO_RUNNER_PORT) { $env:STUDIO_RUNNER_PORT } else { "8787" }
$TaskName = "Creator Studio Runner"
New-Item -ItemType Directory -Force -Path $State, $Dir, (Join-Path $Dir "local-runner") | Out-Null
$ChanOk = $Chan -match '^ffs[a-z0-9]{8,40}$'
if ($ChanOk) { $env:STUDIO_CHAN = $Chan }
$env:Path = (Join-Path $HOME ".local\bin") + ";" + $env:Path
$OK = [string][char]0x2713; $WARN = [string][char]0x26A0; $BAD = [string][char]0x2717

function Say([string]$msg) {
  Write-Host ("> " + $msg)
  if ($ChanOk) { try { Invoke-RestMethod -Method Post -Uri "https://ntfy.sh/$Chan" -Body ([Text.Encoding]::UTF8.GetBytes($msg)) -ContentType "text/plain; charset=utf-8" -TimeoutSec 6 | Out-Null } catch {} }
}
function Fail([string]$msg) {
  Say "$BAD $msg"
  Write-Host ""
  Write-Host "Setup stopped. Fix the problem above and paste the same command again." -ForegroundColor Yellow
  exit 1
}
trap { Say ("$WARN " + $_.Exception.Message); continue }
function Tail([string]$f, [int]$n = 2) { if (Test-Path $f) { ((Get-Content $f -Tail $n) -join " ") } else { "" } }
function Health { try { Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 2 | Out-Null; $true } catch { $false } }

Write-Host "----------------------------------------------"
Write-Host "  Creator Studio - setting up this computer"
Write-Host "----------------------------------------------"
Say "Setup started on $env:COMPUTERNAME (Windows $([Environment]::OSVersion.Version))"

function Save-Token {   # this browser's pairing; earlier browsers keep theirs (runner-tokens, newest last, 12 kept)
  [IO.File]::WriteAllText((Join-Path $State "runner-token"), $Token)
  $tf = Join-Path $State "runner-tokens"
  $list = @(); if (Test-Path $tf) { $list = @(Get-Content $tf | Where-Object { $_ -and $_ -ne $Token }) }
  $list = @($list | Select-Object -Last 11) + $Token
  [IO.File]::WriteAllText($tf, (($list -join "`n") + "`n"))
}
function Start-Runner {
  $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($t) { try { Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop; return } catch {} }
  $vbs = Join-Path ([Environment]::GetFolderPath("Startup")) "Creator Studio.vbs"
  if (Test-Path $vbs) { Start-Process -FilePath "wscript.exe" -ArgumentList "`"$vbs`""; return }
  $run = Join-Path $Dir "local-runner\run.ps1"
  Start-Process -WindowStyle Hidden -FilePath "powershell.exe" -ArgumentList "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$run`""
}

# ---- already set up? Just connect this browser - nothing is downloaded or reinstalled (a few seconds) --
$py = Join-Path $Dir ".venv\Scripts\python.exe"
$was = (Test-Path (Join-Path $State "installed")) -or (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path ([Environment]::GetFolderPath("Startup")) "Creator Studio.vbs"))
if ($env:STUDIO_FULL -ne "1" -and $was -and (Test-Path $py) -and (Test-Path (Join-Path $Dir "agent\local_server.py")) -and $Token -match '^[A-Za-z0-9_-]{16,64}$') {
  Say "This computer is already set up - connecting it, nothing to install"
  Save-Token
  if (-not (Health)) { Say "Starting the runner..."; Start-Runner }
  for ($i = 0; $i -lt 45 -and -not (Health); $i++) { Start-Sleep -Seconds 2 }
  if (Health) {
    Say "$OK Paired with the dashboard"
    Say "$OK All set - this window can be closed. The runner keeps working in the background."
    exit 0
  }
  Say "$WARN The runner didn't answer - doing the full setup instead"
}

# ---- stop an older runner so its files can be replaced --------------------------------------------
try { Stop-ScheduledTask -TaskName $TaskName -ErrorAction Stop } catch {}
$old = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -and ($_.CommandLine -like "*agent.local_server*" -or $_.CommandLine -like "*local-runner\run.ps1*") }
if ($old) { $old | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Say "Stopped the old runner"; Start-Sleep -Seconds 2 }


# ---- project files + Python + packages + one-time downloads (same script the background task uses) -
$upd = Join-Path $Dir "local-runner\update.ps1"
try { Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -TimeoutSec 60 -Uri "https://raw.githubusercontent.com/$Repo/main/local-runner/update.ps1" -OutFile $upd }
catch { if (-not (Test-Path $upd)) { Fail "Download failed. Check the internet connection." } }
Remove-Item -Force (Join-Path $State "version") -ErrorAction SilentlyContinue   # always fetch the newest files on setup
$uargs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $upd); if ($ChanOk) { $uargs += @("-Chan", $Chan) }
& powershell @uargs
if ($LASTEXITCODE -ne 0) { Fail "Setup couldn't finish installing (see the line above)." }
Say "$OK Project and Python ready"

# ---- Claude Code ---------------------------------------------------------------------------------
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Say "Installing the AI tool (one time)..."
  & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex" *> (Join-Path $State "claude-install.log")
  $env:Path = (Join-Path $HOME ".local\bin") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
}
$claude = Get-Command claude -ErrorAction SilentlyContinue
if (-not $claude -and (Test-Path (Join-Path $HOME ".local\bin\claude.exe"))) { $claude = Get-Item (Join-Path $HOME ".local\bin\claude.exe") }
if ($claude) { Say "$OK AI tool ready" }
else { Say ("$WARN The AI tool didn't install: " + (Tail (Join-Path $State "claude-install.log"))) }

# ---- Google Chrome (B-roll / Google Flow runs in your own Chrome) ----------------------------------
$chromes = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
if ($chromes | Where-Object { $_ -and (Test-Path $_) }) { Say "$OK Google Chrome found" }
elseif (Get-Command winget -ErrorAction SilentlyContinue) {
  Say "Installing Google Chrome (for B-roll, one time)..."
  winget install -e --id Google.Chrome --silent --accept-package-agreements --accept-source-agreements *> (Join-Path $State "chrome-install.log")
  if ($chromes | Where-Object { $_ -and (Test-Path $_) }) { Say "$OK Google Chrome installed" } else { Say "$WARN Couldn't install Chrome - get it from google.com/chrome (only B-roll needs it)" }
} else { Say "$WARN Google Chrome not found - install it from google.com/chrome (only B-roll needs it)" }

# ---- pairing token from the dashboard (kept only on this computer) --------------------------------
if ($Token -match '^[A-Za-z0-9_-]{16,64}$') {
  Save-Token
  Say "$OK Paired with the dashboard"
} elseif (Test-Path (Join-Path $State "runner-token")) { Say "$OK Keeping this computer's existing pairing" }
else { Say "$WARN No pairing token given - run setup from the dashboard to pair" }

# ---- background task (hidden, starts at sign-in, restarts itself) ----------------------------------
$run = Join-Path $Dir "local-runner\run.ps1"
$psArgs = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$run`""
$started = $false
try {
  $act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $psArgs -WorkingDirectory $Dir
  $trg = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
  $pri = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName $TaskName -Action $act -Trigger $trg -Settings $set -Principal $pri -Force -ErrorAction Stop | Out-Null
  Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop
  $started = $true
  Say "$OK Runner installed as a background task (starts at sign-in, restarts itself)"
} catch {
  # some PCs block Task Scheduler for normal users: fall back to the Startup folder
  $startup = [Environment]::GetFolderPath("Startup")
  $vbs = Join-Path $startup "Creator Studio.vbs"
  $line = 'CreateObject("WScript.Shell").Run "powershell.exe ' + $psArgs.Replace('"', '""') + '", 0, False'
  [IO.File]::WriteAllText($vbs, $line)
  Start-Process -FilePath "wscript.exe" -ArgumentList "`"$vbs`""
  $started = $true
  Say "$OK Runner set to start with Windows (Startup folder) and started in the background"
}

# ---- wait for it ----------------------------------------------------------------------------------
for ($i = 0; $i -lt 60 -and -not (Health); $i++) { Start-Sleep -Seconds 2 }
if (-not (Health)) { Fail ("The runner didn't start. Last lines: " + (Tail (Join-Path $State "runner.log") 3)) }
Say "$OK Runner is running on this computer"
[IO.File]::WriteAllText((Join-Path $State "installed"), (Get-Date).ToString("s"))   # next time a browser connects, setup only pairs

# ---- Claude sign-in check (one tiny request) ------------------------------------------------------
if ($claude) {
  $out = ""
  try {
    $job = Start-Job -ScriptBlock { param($s) Set-Location $s; (& claude -p "Reply with just the word OK" 2>&1) -join " " } -ArgumentList $State
    if (Wait-Job $job -Timeout 90) { $out = Receive-Job $job } ; Remove-Job $job -Force -ErrorAction SilentlyContinue
  } catch {}
  if ($out -match '\bOK\b' -and $out -notmatch '(?i)log ?in|sign ?in|auth|credit|invalid api') { Say "$OK The AI is signed in and answering" }
  else {
    Say "$WARN The AI needs a one-time sign-in - a window is opening: sign in there, then type /exit"
    Start-Process -FilePath "powershell.exe" -ArgumentList "-NoExit", "-Command", "claude"
  }
}

Say "$OK All set - this window can be closed. The runner keeps working in the background."
Write-Host ""
Write-Host "Runner log: $State\runner.log"
