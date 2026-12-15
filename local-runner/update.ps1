# Creator Studio - keep this PC's copy current (Windows).
# Run by install.ps1 and every time the background runner starts. Safe to run any time.
#   1. newest project files from GitHub (zip - no git needed)
#   2. Python 3.12 + packages through uv (no system Python, no Microsoft Store shortcut problems)
#   3. renderer browser + person-cutout model, downloaded once
param([string]$Chan = "")

$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$Repo = "Sarthak-B/branding-team-workflow"
$Dir = Split-Path -Parent $PSScriptRoot
$State = Join-Path $HOME ".creator-studio"
New-Item -ItemType Directory -Force -Path $State | Out-Null
$env:Path = (Join-Path $HOME ".local\bin") + ";" + $env:Path
if (-not $Chan -and $env:STUDIO_CHAN) { $Chan = $env:STUDIO_CHAN }
$ChanOk = $Chan -match '^ffs[a-z0-9]{8,40}$'
$OK = [string][char]0x2713; $WARN = [string][char]0x26A0; $BAD = [string][char]0x2717

function Say([string]$msg) {
  Write-Host ("> " + $msg)
  if ($ChanOk) { try { Invoke-RestMethod -Method Post -Uri "https://ntfy.sh/$Chan" -Body ([Text.Encoding]::UTF8.GetBytes($msg)) -ContentType "text/plain; charset=utf-8" -TimeoutSec 6 | Out-Null } catch {} }
}
function Fail([string]$msg) { Say "$BAD $msg"; exit 1 }
trap { Say ("$WARN " + $_.Exception.Message); continue }
function Tail([string]$f, [int]$n = 2) { if (Test-Path $f) { ((Get-Content $f -Tail $n) -join " ") } else { "" } }

# ---- uv ------------------------------------------------------------------------------------------
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Say "Installing uv (Python manager, one time)..."
  $env:UV_NO_MODIFY_PATH = "1"
  & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" *> (Join-Path $State "uv-install.log")
  $env:Path = (Join-Path $HOME ".local\bin") + ";" + $env:Path
  if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Fail ("Couldn't install uv: " + (Tail (Join-Path $State "uv-install.log"))) }
}

# ---- project files -------------------------------------------------------------------------------
if ($env:STUDIO_SKIP_CODE -ne "1") {
  # newest commit id (plain JSON call; anything that isn't a 40-character id is ignored)
  $sha = ""
  try {
    $c = Invoke-RestMethod -UseBasicParsing -ErrorAction Stop -TimeoutSec 15 -Uri "https://api.github.com/repos/$Repo/commits/main" -Headers @{ "User-Agent" = "creator-studio-setup" }
    $sha = [string]($c.sha)
  } catch {}
  if ($sha -notmatch '^[0-9a-f]{40}$') { $sha = "" }
  $have = ""
  if (Test-Path (Join-Path $State "version")) { $have = ([string](Get-Content (Join-Path $State "version") -Raw)).Trim() }
  if (($sha -and $sha -ne $have) -or -not (Test-Path (Join-Path $Dir "agent\local_server.py"))) {
    $label = if ($sha) { $sha.Substring(0, 7) } else { "latest" }
    Say "Downloading the newest project files ($label)..."
    $got = $false
    foreach ($ref in @($sha, "main") | Where-Object { $_ }) {
      $tmp = Join-Path $env:TEMP ("studio-" + [Guid]::NewGuid().ToString("N"))
      New-Item -ItemType Directory -Force -Path $tmp | Out-Null
      try {
        Invoke-WebRequest -UseBasicParsing -ErrorAction Stop -TimeoutSec 300 -Uri "https://codeload.github.com/$Repo/zip/$ref" -OutFile (Join-Path $tmp "p.zip")
        Expand-Archive -ErrorAction Stop -Force -Path (Join-Path $tmp "p.zip") -DestinationPath $tmp
        $src = Get-ChildItem -Path $tmp -Directory | Select-Object -First 1
        & robocopy $src.FullName $Dir /E /NFL /NDL /NJH /NJS /NP /R:2 /W:2 | Out-Null   # merges over the old files; .venv is left alone
        if ($LASTEXITCODE -ge 8) { throw "copy failed (robocopy $LASTEXITCODE)" }
        if ($sha) { [IO.File]::WriteAllText((Join-Path $State "version"), $sha) }
        $got = $true
      } catch { $err = $_.Exception.Message }
      Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
      if ($got) { break }
    }
    if ($got) { Say "$OK Project files up to date" }
    elseif (Test-Path (Join-Path $Dir "agent\local_server.py")) { Say "$WARN Couldn't download updates - keeping the files already here ($err)" }
    else { Fail "Couldn't download the project files ($err). Check the internet connection and paste the command again." }
  }
}
Set-Location $Dir

# ---- Python + packages ---------------------------------------------------------------------------
$Py = Join-Path $Dir ".venv\Scripts\python.exe"
$pyOk = $false
if (Test-Path $Py) { & $Py -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null; $pyOk = ($LASTEXITCODE -eq 0) }
if (-not $pyOk) {
  Say "Setting up Python 3.12 (one time, about a minute)..."
  Remove-Item -Recurse -Force (Join-Path $Dir ".venv") -ErrorAction SilentlyContinue
  & uv venv -q --python 3.12 (Join-Path $Dir ".venv") *> (Join-Path $State "venv.log")
  if ($LASTEXITCODE -ne 0) { Fail ("Couldn't set up Python: " + (Tail (Join-Path $State "venv.log"))) }
  Remove-Item -Force (Join-Path $State "req.hash") -ErrorAction SilentlyContinue
}
$req = Join-Path $Dir "requirements.txt"
$ver = (& $Py -V 2>&1) -join ""
$hash = [BitConverter]::ToString((New-Object Security.Cryptography.SHA1Managed).ComputeHash([Text.Encoding]::UTF8.GetBytes((Get-Content $req -Raw) + $ver))) -replace '-', ''
$haveHash = if (Test-Path (Join-Path $State "req.hash")) { (Get-Content (Join-Path $State "req.hash") -Raw).Trim() } else { "" }
if ($hash -ne $haveHash) {
  Say "Installing Python packages (1-3 minutes the first time)..."
  & uv pip install -q --python $Py -r $req *> (Join-Path $State "pip.log")
  if ($LASTEXITCODE -ne 0) { Fail ("Package install failed: " + (Tail (Join-Path $State "pip.log") 3)) }
  [IO.File]::WriteAllText((Join-Path $State "req.hash"), $hash)
  Say "$OK Python packages installed"
}

# ---- one-time downloads --------------------------------------------------------------------------
if (-not (Test-Path (Join-Path $State "chromium.ok"))) {
  Say "Installing the renderer browser (Chromium, one time)..."
  & $Py -m playwright install chromium *> (Join-Path $State "pw.log")
  if ($LASTEXITCODE -eq 0) { New-Item -ItemType File -Force -Path (Join-Path $State "chromium.ok") | Out-Null; Say "$OK Renderer browser installed" }
  else {
    $why = Select-String -Path (Join-Path $State "pw.log") -Pattern 'Error: .{0,140}' -ErrorAction SilentlyContinue | Select-Object -First 1
    Say ("$WARN Renderer browser didn't download (" + $(if ($why) { $why.Matches[0].Value } else { Tail (Join-Path $State "pw.log") 1 }) + ") - thumbnails will use Google Chrome instead; setup retries next time")
  }
}
# ---- the dashboard's "Start the runner" button: a creatorstudio:// link that starts this runner (current user only) ----
try {
  $k = "HKCU:\Software\Classes\creatorstudio"
  $wake = Join-Path $Dir "local-runner\wake.ps1"
  $cmd = 'powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $wake + '" "%1"'
  if ((Get-ItemProperty -Path "$k\shell\open\command" -ErrorAction SilentlyContinue).'(default)' -ne $cmd) {
    New-Item -Path "$k\shell\open\command" -Force | Out-Null
    Set-ItemProperty -Path $k -Name "(default)" -Value "URL:Creator Studio runner"
    Set-ItemProperty -Path $k -Name "URL Protocol" -Value ""
    Set-ItemProperty -Path "$k\shell\open\command" -Name "(default)" -Value $cmd
    Say "$OK Start button link registered (creatorstudio://)"
  }
} catch { Say "$WARN Couldn't register the Start button link - the start file still works" }
if (-not (Test-Path (Join-Path $State "cutout.ok"))) {
  Say "Downloading the person-cutout model (about 170 MB, one time)..."
  & $Py -c "from rembg import new_session; new_session('u2net_human_seg')" *> (Join-Path $State "cutout.log")
  if ($LASTEXITCODE -eq 0) { New-Item -ItemType File -Force -Path (Join-Path $State "cutout.ok") | Out-Null; Say "$OK Cutout model ready" }
  else { Say "$WARN Cutout model didn't download - it will retry on the first thumbnail run" }
}
exit 0
