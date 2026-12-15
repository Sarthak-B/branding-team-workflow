#!/bin/bash
# Creator Studio — where this computer keeps its settings, and the background service's name (Mac / Linux).
# Sourced by run.sh, wake.sh and start-mac.command. install.sh carries the same lines (it runs before the files exist).
STATE="$HOME/.creator-studio"
LABEL="com.creatorstudio.runner"
UNIT="creator-studio"

# An older install kept its settings in another ~/.<name>-studio folder. Move it here once, so the pairing,
# AI accounts, keys and models carry over. It's recognised by what's inside (the runner's pairing token).
if [ ! -d "$STATE" ]; then
  for d in "$HOME"/.*-studio; do
    [ -d "$d" ] && [ "$d" != "$STATE" ] && [ -f "$d/runner-token" ] && mv "$d" "$STATE" && break
  done
fi
mkdir -p "$STATE"

# An older install's background service under another name: its label (Mac) / unit (Linux), if there is one.
old_service() {
  local p
  for p in "$HOME"/Library/LaunchAgents/*.plist; do
    [ -f "$p" ] || continue
    [ "$(basename "$p" .plist)" = "$LABEL" ] && continue
    grep -q "local-runner/run.sh" "$p" 2>/dev/null && { basename "$p" .plist; return 0; }
  done
  return 1
}
old_unit() {
  local u
  for u in "$HOME"/.config/systemd/user/*.service; do
    [ -f "$u" ] || continue
    [ "$(basename "$u" .service)" = "$UNIT" ] && continue
    grep -q "local-runner/run.sh" "$u" 2>/dev/null && { basename "$u" .service; return 0; }
  done
  return 1
}
write_plist() {   # $1 = plist path, $2 = project folder
  cat > "$1" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$2/local-runner/run.sh</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>WorkingDirectory</key><string>$2</string>
  <key>StandardOutPath</key><string>$STATE/runner.log</string>
  <key>StandardErrorPath</key><string>$STATE/runner.log</string>
</dict></plist>
PLIST
}
write_unit() {    # $1 = project folder
  mkdir -p "$HOME/.config/systemd/user"
  cat > "$HOME/.config/systemd/user/$UNIT.service" <<UNITF
[Unit]
Description=Creator Studio runner
[Service]
ExecStart=/bin/bash "$1/local-runner/run.sh"
Restart=always
RestartSec=10
StandardOutput=append:$STATE/runner.log
StandardError=append:$STATE/runner.log
[Install]
WantedBy=default.target
UNITF
}
