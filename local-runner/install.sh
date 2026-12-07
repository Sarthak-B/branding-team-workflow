#!/bin/bash
# FlexiFunnels Studio — one-step setup for a Mac (or Linux) laptop, started from the dashboard.
#   curl -fsSL https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/local-runner/install.sh | bash -s -- <pairing-token> <progress-channel>
# 1. downloads the project files   2. installs Python packages + the renderer browser
# 3. saves the pairing token the dashboard made   4. starts the local runner
# Every step is also sent to the dashboard (it shows the setup log live) through a private, random ntfy.sh channel.
# The pairing token itself is never sent anywhere.

TOKEN="$1"
CHAN="$2"
REPO="Sarthak-B/branding-team-workflow"
DIR="${FLEXI_DIR:-$HOME/FlexiFunnels Studio}"
CHAN_OK=0
[[ "$CHAN" =~ ^ffs[a-z0-9]{8,40}$ ]] && CHAN_OK=1

say() {   # print and (best effort) tell the dashboard
  echo "▸ $1"
  if [ "$CHAN_OK" = 1 ]; then
    curl -s -m 6 -H "Content-Type: text/plain" --data-binary "$1" "https://ntfy.sh/$CHAN" >/dev/null 2>&1 &
  fi
}
fail() { say "✗ $1"; echo; echo "Setup stopped. Fix the problem above and run the same command again."; exit 1; }

echo "──────────────────────────────────────────────"
echo "  FlexiFunnels Studio · setting up this computer"
echo "──────────────────────────────────────────────"
say "Setup started on $(scutil --get ComputerName 2>/dev/null || hostname)"

# --- Python 3.10+
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  if command -v brew >/dev/null 2>&1; then
    say "Installing Python 3.12 with Homebrew (one time, a few minutes)…"
    brew install python@3.12 >/dev/null 2>&1 || fail "Couldn't install Python. Run: brew install python@3.12"
    PY="$(brew --prefix)/bin/python3.12"
  else
    fail "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ then run this again."
  fi
fi
say "Python found: $($PY --version 2>&1)"

# --- project files
if [ -d "$DIR/.git" ] && command -v git >/dev/null 2>&1; then
  say "Updating the project files in $DIR"
  git -C "$DIR" pull --ff-only -q || say "⚠ Couldn't update with git — using the files already there"
elif command -v git >/dev/null 2>&1; then
  say "Downloading the project files to $DIR"
  git clone -q --depth 1 "https://github.com/$REPO.git" "$DIR" || fail "Download failed. Check the internet connection."
else
  say "Downloading the project files (zip) to $DIR"
  TMP="$(mktemp -d)"
  curl -fsSL "https://codeload.github.com/$REPO/zip/refs/heads/main" -o "$TMP/p.zip" || fail "Download failed. Check the internet connection."
  unzip -q "$TMP/p.zip" -d "$TMP" || fail "Couldn't unzip the project."
  mkdir -p "$DIR" && cp -R "$TMP"/branding-team-workflow-main/. "$DIR"/ && rm -rf "$TMP"
fi
cd "$DIR" || fail "Project folder missing: $DIR"
say "✓ Project files ready ($(ls agent/*.py | wc -l | tr -d ' ') agent files)"

# --- Python environment + packages
if [ ! -d .venv ]; then
  say "Creating the Python environment"
  "$PY" -m venv .venv || fail "Couldn't create the Python environment."
fi
source .venv/bin/activate
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  say "Installing Python packages (2–4 minutes the first time)…"
  pip install -q --upgrade pip >/dev/null 2>&1
  pip install -q -r requirements.txt > /tmp/flexi-pip.log 2>&1 || fail "Package install failed: $(tail -n 2 /tmp/flexi-pip.log | tr '\n' ' ')"
  say "✓ Python packages installed"
  say "Installing the renderer browser (Chromium)…"
  python -m playwright install chromium > /tmp/flexi-pw.log 2>&1 || fail "Chromium install failed: $(tail -n 1 /tmp/flexi-pw.log)"
  touch .venv/.installed
  say "✓ Renderer browser installed"
else
  say "✓ Packages already installed"
fi

# --- AI tools on this computer (sign-ins stay with the user)
for t in claude:"Claude Code" codex:"Codex" agy:"Antigravity"; do
  bin="${t%%:*}"; name="${t#*:}"
  if command -v "$bin" >/dev/null 2>&1; then say "✓ $name found"; else say "⚠ $name not installed (optional)"; fi
done
command -v claude >/dev/null 2>&1 || command -v codex >/dev/null 2>&1 || command -v agy >/dev/null 2>&1 || \
  say "⚠ No AI tool found. Install Claude Code: npm i -g @anthropic-ai/claude-code — then run 'claude' once to sign in."

# --- pairing token from the dashboard (kept only on this computer)
mkdir -p "$HOME/.flexi-studio"
if [[ "$TOKEN" =~ ^[A-Za-z0-9_-]{16,64}$ ]]; then
  printf '%s' "$TOKEN" > "$HOME/.flexi-studio/runner-token"
  chmod 600 "$HOME/.flexi-studio/runner-token"
  say "✓ Paired with the dashboard"
else
  say "⚠ No pairing token given — copy the token the runner prints into the dashboard"
fi

chmod +x local-runner/start-mac.command local-runner/start.sh 2>/dev/null
if curl -s -m 3 "http://127.0.0.1:${FLEXI_RUNNER_PORT:-8787}/health" >/dev/null 2>&1; then
  say "✓ Setup done — a runner is already running; restart it to load the new files"
  echo "Close the old runner window, then double-click: $DIR/local-runner/start-mac.command"
  exit 0
fi
say "✓ Setup done — starting the local runner (keep this window open)"
say "Next time, just double-click: $DIR/local-runner/start-mac.command"
exec python -m agent.local_server
