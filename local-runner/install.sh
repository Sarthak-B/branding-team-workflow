#!/bin/bash
# Creator Studio — one-paste setup for a Mac (or Linux) laptop, started from the dashboard.
#   curl -fsSL https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/local-runner/install.sh | bash -s -- <pairing-token> <progress-channel>
# Installs everything this laptop needs, with no admin password:
#   uv + Python 3.12 + every Python package · the renderer browser · the cutout model · Claude Code · Google Chrome (for B-roll)
# then runs the runner as a background service: it starts with the Mac, restarts itself if it stops,
# updates itself from GitHub, and keeps the Mac awake on the charger. The Terminal window can be closed afterwards.
# Each step is also shown live in the dashboard (private random ntfy.sh channel). The pairing token is never sent anywhere.

main() {
TOKEN="${1:-}"
CHAN="${2:-}"
REPO="Sarthak-B/branding-team-workflow"
DIR="${STUDIO_DIR:-$HOME/Creator Studio}"
STATE="$HOME/.creator-studio"
PORT="${STUDIO_RUNNER_PORT:-8787}"
LABEL="com.creatorstudio.runner"
UNIT="creator-studio"
OS="$(uname -s)"
# an older install kept its settings in another ~/.<name>-studio folder: move it here once (found by its pairing token)
if [ ! -d "$STATE" ]; then
  for d in "$HOME"/.*-studio; do [ -d "$d" ] && [ "$d" != "$STATE" ] && [ -f "$d/runner-token" ] && mv "$d" "$STATE" && break; done
fi
mkdir -p "$STATE" "$DIR"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
[[ "$CHAN" =~ ^ffs[a-z0-9]{8,40}$ ]] || CHAN=""
export STUDIO_CHAN="$CHAN"

say() {
  echo "▸ $1"
  [ -n "$CHAN" ] && curl -s -m 6 -H "Content-Type: text/plain" --data-binary "$1" "https://ntfy.sh/$CHAN" >/dev/null 2>&1
  return 0
}
fail() { say "✗ $1"; echo; echo "Setup stopped. Fix the problem above and paste the same command again."; exit 1; }
tmo() { perl -e 'alarm shift; exec @ARGV' "$@"; }    # timeout that works on every Mac

echo "──────────────────────────────────────────────"
echo "  Creator Studio · setting up this computer"
echo "──────────────────────────────────────────────"
say "Setup started on $(scutil --get ComputerName 2>/dev/null || hostname) ($( [ "$OS" = Darwin ] && echo "macOS $(sw_vers -productVersion)" || echo "$OS"))"
command -v curl >/dev/null 2>&1 || fail "curl is missing."

health() { curl -s -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; }
save_token() {   # this browser's pairing; earlier browsers keep theirs (runner-tokens, newest last, 12 kept)
  printf '%s' "$TOKEN" > "$STATE/runner-token"; chmod 600 "$STATE/runner-token"
  { grep -vx "$TOKEN" "$STATE/runner-tokens" 2>/dev/null | tail -n 11; echo "$TOKEN"; } > "$STATE/runner-tokens.new" \
    && mv "$STATE/runner-tokens.new" "$STATE/runner-tokens"; chmod 600 "$STATE/runner-tokens"
}
start_service() {
  if [ "$OS" = Darwin ] && [ -f "$HOME/Library/LaunchAgents/$LABEL.plist" ]; then
    launchctl kickstart "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/$LABEL.plist" >/dev/null 2>&1
  elif command -v systemctl >/dev/null 2>&1 && [ -f "$HOME/.config/systemd/user/$UNIT.service" ]; then
    systemctl --user start "$UNIT" >/dev/null 2>&1
  else
    nohup bash "$DIR/local-runner/run.sh" >>"$STATE/runner.log" 2>&1 &
  fi
}

# ---- already set up? Just connect this browser — nothing is downloaded or reinstalled (a few seconds) --
if [ "${STUDIO_FULL:-0}" != 1 ] && { [ -f "$STATE/installed" ] || [ -f "$HOME/Library/LaunchAgents/$LABEL.plist" ] || [ -f "$HOME/.config/systemd/user/$UNIT.service" ]; } && [ -x "$DIR/.venv/bin/python" ] && [ -f "$DIR/agent/local_server.py" ] \
   && [[ "$TOKEN" =~ ^[A-Za-z0-9_-]{16,64}$ ]]; then
  say "This computer is already set up — connecting it, nothing to install"
  save_token
  health || { say "Starting the runner…"; start_service; }
  for i in $(seq 1 45); do health && break; sleep 2; done
  if health; then
    say "✓ Paired with the dashboard"
    say "✓ All set — this window can be closed. The runner keeps working in the background."
    return 0
  fi
  say "⚠ The runner didn't answer — doing the full setup instead"
fi

# ---- stop an older runner so its files can be replaced --------------------------------------
if [ "$OS" = Darwin ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1
  for p in "$HOME"/Library/LaunchAgents/*.plist; do   # an older install's service under another name
    [ -f "$p" ] && [ "$(basename "$p" .plist)" != "$LABEL" ] && grep -q "local-runner/run.sh" "$p" 2>/dev/null \
      && { launchctl bootout "gui/$(id -u)/$(basename "$p" .plist)" >/dev/null 2>&1; rm -f "$p"; }
  done
fi
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user stop "$UNIT" >/dev/null 2>&1
  for u in "$HOME"/.config/systemd/user/*.service; do
    [ -f "$u" ] && [ "$(basename "$u" .service)" != "$UNIT" ] && grep -q "local-runner/run.sh" "$u" 2>/dev/null \
      && { systemctl --user disable --now "$(basename "$u" .service)" >/dev/null 2>&1; rm -f "$u"; }
  done
fi
pkill -f "agent.local_server" >/dev/null 2>&1 && say "Stopped the old runner"

# ---- project files + Python + packages + one-time downloads (same script the service uses) --
if [ ! -f "$DIR/local-runner/update.sh" ]; then
  say "Downloading the project files to $DIR"
  curl -fsSL -m 60 "https://raw.githubusercontent.com/$REPO/main/local-runner/update.sh" -o "$STATE/update-boot.sh" || fail "Download failed. Check the internet connection."
  mkdir -p "$DIR/local-runner" && cp "$STATE/update-boot.sh" "$DIR/local-runner/update.sh"
fi
rm -f "$STATE/version"            # always fetch the newest files on setup
bash "$DIR/local-runner/update.sh" || fail "Setup couldn't finish installing (see the line above)."
say "✓ Project and Python ready"

# ---- Claude Code (the AI the runner drives) ----------------------------------------------------
if ! command -v claude >/dev/null 2>&1; then
  say "Installing the AI tool (one time)…"
  curl -fsSL https://claude.ai/install.sh | bash >"$STATE/claude-install.log" 2>&1
  export PATH="$HOME/.local/bin:$PATH"
fi
if command -v claude >/dev/null 2>&1; then
  say "✓ AI tool ready"
else
  say "⚠ The AI tool didn't install: $(tail -n 2 "$STATE/claude-install.log" 2>/dev/null | tr '\n' ' ')"
fi

# ---- Google Chrome (B-roll / Google Flow runs in your own Chrome) ------------------------------
if [ "$OS" = Darwin ]; then
  if [ -d "/Applications/Google Chrome.app" ] || [ -d "$HOME/Applications/Google Chrome.app" ]; then
    say "✓ Google Chrome found"
  else
    say "Installing Google Chrome (for B-roll, one time)…"
    T="$(mktemp -d)"
    if curl -fsSL -m 600 "https://dl.google.com/chrome/mac/universal/stable/GGRO/googlechrome.dmg" -o "$T/chrome.dmg" \
       && hdiutil attach -nobrowse -quiet -mountpoint "$T/m" "$T/chrome.dmg"; then
      DEST="/Applications"; [ -w /Applications ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
      cp -R "$T/m/Google Chrome.app" "$DEST/" && say "✓ Google Chrome installed in $DEST" || say "⚠ Couldn't copy Chrome — install it from google.com/chrome"
      hdiutil detach -quiet "$T/m" >/dev/null 2>&1
    else
      say "⚠ Couldn't download Chrome — install it from google.com/chrome (only B-roll needs it)"
    fi
    rm -rf "$T"
  fi
elif ! command -v google-chrome >/dev/null 2>&1 && ! command -v chromium >/dev/null 2>&1; then
  say "⚠ Google Chrome not found — install it for B-roll (everything else works without it)"
fi

# ---- pairing token from the dashboard (kept only on this computer) ----------------------------
if [[ "$TOKEN" =~ ^[A-Za-z0-9_-]{16,64}$ ]]; then
  save_token
  say "✓ Paired with the dashboard"
elif [ -f "$STATE/runner-token" ]; then
  say "✓ Keeping this computer's existing pairing"
else
  say "⚠ No pairing token given — run setup from the dashboard to pair"
fi

# ---- background service ------------------------------------------------------------------------
chmod +x "$DIR"/local-runner/*.sh "$DIR"/local-runner/*.command 2>/dev/null
if [ "$OS" = Darwin ]; then
  PL="$HOME/Library/LaunchAgents/$LABEL.plist"
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$DIR/local-runner/run.sh</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>StandardOutPath</key><string>$STATE/runner.log</string>
  <key>StandardErrorPath</key><string>$STATE/runner.log</string>
</dict></plist>
PLIST
  launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1
  launchctl bootstrap "gui/$(id -u)" "$PL" 2>"$STATE/launchd.err" || launchctl load -w "$PL" 2>>"$STATE/launchd.err"
  say "✓ Runner installed as a background service (starts with the Mac, restarts itself)"
elif command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/$UNIT.service" <<UNITF
[Unit]
Description=Creator Studio runner
[Service]
ExecStart=/bin/bash "$DIR/local-runner/run.sh"
Restart=always
RestartSec=10
StandardOutput=append:$STATE/runner.log
StandardError=append:$STATE/runner.log
[Install]
WantedBy=default.target
UNITF
  systemctl --user daemon-reload && systemctl --user enable --now "$UNIT" >/dev/null 2>&1
  say "✓ Runner installed as a background service"
else
  nohup bash "$DIR/local-runner/run.sh" >>"$STATE/runner.log" 2>&1 &
  say "✓ Runner started in the background"
fi

# ---- wait for it ---------------------------------------------------------------------------------
for i in $(seq 1 60); do
  curl -s -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break
  sleep 2
done
curl -s -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 || fail "The runner didn't start. Last lines: $(tail -n 3 "$STATE/runner.log" | tr '\n' ' ')"
say "✓ Runner is running on this computer"
date > "$STATE/installed"    # next time a browser connects, setup only pairs (seconds)

# ---- Claude sign-in check (one tiny request) ----------------------------------------------------
if command -v claude >/dev/null 2>&1; then
  OUT="$(cd "$STATE" && tmo 90 claude -p "Reply with just the word OK" 2>&1 </dev/null)"
  if echo "$OUT" | grep -qw 'OK' && ! echo "$OUT" | grep -qiE 'log ?in|sign ?in|auth|credit|invalid api'; then
    say "✓ The AI is signed in and answering"
  else
    say "⚠ The AI needs a one-time sign-in — a Terminal window is opening: sign in there, then type /exit"
    if [ "$OS" = Darwin ]; then
      osascript -e 'tell application "Terminal" to activate' -e 'tell application "Terminal" to do script "claude"' >/dev/null 2>&1 \
        || echo "Open a new Terminal window and run:  claude"
    else
      echo "Run this once in a terminal and sign in:  claude"
    fi
  fi
fi

say "✓ All set — this window can be closed. The runner keeps working in the background."
echo
echo "Runner log: $STATE/runner.log"
}
main "$@"
