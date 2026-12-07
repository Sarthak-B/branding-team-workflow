# FlexiFunnels Studio - one-step setup for a Windows PC, started from the dashboard.
# Works when pasted into Command Prompt or PowerShell:
#   powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/local-runner/install.ps1))) <pairing-token> <progress-channel>"
# 1. downloads the project files   2. installs Python packages + the renderer browser
# 3. saves the pairing token the dashboard made   4. starts the local runner
# Each step is also sent to the dashboard through a private, random ntfy.sh channel. The token itself is never sent.

param([string]$Token = "", [string]$Chan = "")

$ErrorActionPreference = "Continue"   # native tools (git, pip) write to stderr; check exit codes instead
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Repo = "Sarthak-B/branding-team-workflow"
$Dir = if ($env:FLEXI_DIR) { $env:FLEXI_DIR } else { Join-Path $HOME "FlexiFunnels Studio" }
$ChanOk = $Chan -match '^ffs[a-z0-9]{8,40}$'

function Say([string]$msg) {
  Write-Host ("> " + $msg)
  if ($ChanOk) {
    try { Invoke-RestMethod -Method Post -Uri "https://ntfy.sh/$Chan" -Body ([Text.Encoding]::UTF8.GetBytes($msg)) -ContentType "text/plain; charset=utf-8" -TimeoutSec 6 | Out-Null } catch {}
  }
}
function Fail([string]$msg) {
  Say ([char]0x2717 + " " + $msg)
  Write-Host ""
  Write-Host "Setup stopped. Fix the problem above and paste the same command again." -ForegroundColor Yellow
  exit 1
}
$OK = [string][char]0x2713
$WARN = [string][char]0x26A0

Write-Host "----------------------------------------------"
Write-Host "  FlexiFunnels Studio - setting up this computer"
Write-Host "----------------------------------------------"
Say "Setup started on $env:COMPUTERNAME (Windows)"

# --- Python 3.10+
function Find-Python {
  foreach ($c in @(@("py", "-3"), @("python"), @("python3"))) {
    $exe = Get-Command $c[0] -ErrorAction SilentlyContinue
    if (-not $exe) { continue }
    if ($exe.Source -like "*WindowsApps*") { continue }   # the Microsoft Store shortcut, not a real Python
    try {
      $args2 = @(); if ($c.Length -gt 1) { $args2 += $c[1] }
      $v = & $exe.Source @args2 -c "import sys; print('%d.%d' % sys.version_info[:2]); sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) {
        $p = & $exe.Source @args2 -c "import sys; print(sys.executable)"
        return @{ Path = $p.Trim(); Version = $v.Trim() }
      }
    } catch {}
  }
  return $null
}
$Py = Find-Python
if (-not $Py) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Say "Installing Python 3.12 (one time, a few minutes)..."
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $Py = Find-Python
  }
  if (-not $Py) { Fail "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then paste the command again." }
}
Say "Python found: $($Py.Version)"

# --- project files
$git = Get-Command git -ErrorAction SilentlyContinue
if ((Test-Path (Join-Path $Dir ".git")) -and $git) {
  Say "Updating the project files in $Dir"
  git -C "$Dir" pull --ff-only -q 2>$null
  if ($LASTEXITCODE -ne 0) { Say "$WARN Couldn't update with git - using the files already there" }
} elseif ($git -and -not (Test-Path $Dir)) {
  Say "Downloading the project files to $Dir"
  git clone -q --depth 1 "https://github.com/$Repo.git" "$Dir" 2>$null
  if ($LASTEXITCODE -ne 0) { Fail "Download failed. Check the internet connection." }
} else {
  Say "Downloading the project files to $Dir"
  $tmp = Join-Path $env:TEMP ("flexi-" + [Guid]::NewGuid().ToString("N"))
  New-Item -ItemType Directory -Force -Path $tmp | Out-Null
  try {
    Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -Uri "https://codeload.github.com/$Repo/zip/refs/heads/main" -OutFile (Join-Path $tmp "p.zip")
    Expand-Archive -ErrorAction Stop -Force -Path (Join-Path $tmp "p.zip") -DestinationPath $tmp
  } catch { Fail "Download failed. Check the internet connection. ($($_.Exception.Message))" }
  New-Item -ItemType Directory -Force -Path $Dir | Out-Null
  Copy-Item -Recurse -Force -Path (Join-Path $tmp "branding-team-workflow-main\*") -Destination $Dir
  Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
Set-Location $Dir
$n = (Get-ChildItem -Path (Join-Path $Dir "agent") -Filter *.py -ErrorAction SilentlyContinue).Count
if (-not $n) { Fail "Project folder is missing its files: $Dir" }
Say "$OK Project files ready ($n agent files)"

# --- Python environment + packages
$VPy = Join-Path $Dir ".venv\Scripts\python.exe"
if (-not (Test-Path $VPy)) {
  Say "Creating the Python environment"
  & $Py.Path -m venv .venv
  if ($LASTEXITCODE -ne 0) { Fail "Couldn't create the Python environment." }
}
$stamp = Join-Path $Dir ".venv\.installed"
$req = Join-Path $Dir "requirements.txt"
if (-not (Test-Path $stamp) -or ((Get-Item $req).LastWriteTime -gt (Get-Item $stamp).LastWriteTime)) {
  Say "Installing Python packages (3-5 minutes the first time)..."
  & $VPy -m pip install -q --upgrade pip *> $null
  & $VPy -m pip install -q -r requirements.txt *> "$env:TEMP\flexi-pip.log"
  if ($LASTEXITCODE -ne 0) { Fail ("Package install failed: " + ((Get-Content "$env:TEMP\flexi-pip.log" -Tail 2) -join " ")) }
  Say "$OK Python packages installed"
  Say "Installing the renderer browser (Chromium)..."
  & $VPy -m playwright install chromium *> "$env:TEMP\flexi-pw.log"
  if ($LASTEXITCODE -ne 0) { Fail ("Chromium install failed: " + ((Get-Content "$env:TEMP\flexi-pw.log" -Tail 1) -join " ")) }
  New-Item -ItemType File -Force -Path $stamp | Out-Null
  Say "$OK Renderer browser installed"
} else {
  Say "$OK Packages already installed"
}

# --- AI tools on this computer (sign-ins stay with the user)
$found = $false
foreach ($t in @(@("claude", "Claude Code"), @("codex", "Codex"), @("agy", "Antigravity"))) {
  if (Get-Command $t[0] -ErrorAction SilentlyContinue) { Say "$OK $($t[1]) found"; $found = $true } else { Say "$WARN $($t[1]) not installed (optional)" }
}
if (-not $found) { Say "$WARN No AI tool found. Install Claude Code: npm i -g @anthropic-ai/claude-code - then run 'claude' once to sign in." }

# --- pairing token from the dashboard (kept only on this computer)
$home2 = Join-Path $HOME ".flexi-studio"
New-Item -ItemType Directory -Force -Path $home2 | Out-Null
if ($Token -match '^[A-Za-z0-9_-]{16,64}$') {
  [IO.File]::WriteAllText((Join-Path $home2 "runner-token"), $Token)
  Say "$OK Paired with the dashboard"
} else {
  Say "$WARN No pairing token given - copy the token the runner prints into the dashboard"
}

$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"
$port = if ($env:FLEXI_RUNNER_PORT) { $env:FLEXI_RUNNER_PORT } else { "8787" }
try {
  Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -Uri "http://127.0.0.1:$port/health" -TimeoutSec 3 | Out-Null
  Say "$OK Setup done - a runner is already running; close its window and start it again to load the new files"
  Write-Host "Next time, just double-click: $Dir\local-runner\start-windows.bat"
  exit 0
} catch {}
Say "$OK Setup done - starting the local runner (keep this window open)"
Say "Next time, just double-click: $Dir\local-runner\start-windows.bat"
& $VPy -m agent.local_server
