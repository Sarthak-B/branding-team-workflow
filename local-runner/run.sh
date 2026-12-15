#!/bin/bash
# Creator Studio — what the background service runs (Mac LaunchAgent / Linux systemd --user).
# Updates the project, then starts the runner. If the runner stops, the service starts this again.
main() {
  DIR="$(cd "$(dirname "$0")/.." && pwd)"
  export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
  for d in "$HOME"/.nvm/versions/node/*/bin "$HOME/.npm-global/bin" "$HOME/.bun/bin" "$HOME/.antigravity/bin"; do
    [ -d "$d" ] && PATH="$d:$PATH"
  done
  export PATH PYTHONUNBUFFERED=1 PYTHONUTF8=1 STUDIO_SERVICE=1 LANG="${LANG:-en_US.UTF-8}"
  . "$DIR/local-runner/names.sh"          # settings folder (moved from an older name once) + service names
  # started by an older install's service name: hand over to the current name, then let the old one go
  if [ "$(uname -s)" = Darwin ] && OLD="$(old_service)"; then
    NEWPL="$HOME/Library/LaunchAgents/$LABEL.plist"
    write_plist "$NEWPL" "$DIR"
    rm -f "$HOME/Library/LaunchAgents/$OLD.plist"
    launchctl bootstrap "gui/$(id -u)" "$NEWPL" 2>>"$STATE/launchd.err"
    launchctl bootout "gui/$(id -u)/$OLD" 2>/dev/null     # stops this (old) service; the new one is already starting
    exit 0
  fi
  if [ "$(uname -s)" != Darwin ] && command -v systemctl >/dev/null 2>&1 && OLDU="$(old_unit)"; then
    write_unit "$DIR"
    systemctl --user daemon-reload && systemctl --user enable --now "$UNIT" >/dev/null 2>&1
    rm -f "$HOME/.config/systemd/user/$OLDU.service"
    systemctl --user disable --now "$OLDU" >/dev/null 2>&1   # stops this (old) one
    exit 0
  fi
  # newest code + packages (quiet; a failed update never blocks the runner)
  bash "$DIR/local-runner/update.sh" >>"$STATE/update.log" 2>&1 || true
  cd "$DIR" || exit 1
  if [ "$(uname -s)" = "Darwin" ]; then
    # caffeinate -s: the Mac doesn't go to sleep while it's on the charger, so teammates' jobs keep running
    exec /usr/bin/caffeinate -s "$DIR/.venv/bin/python" -m agent.local_server
  fi
  exec "$DIR/.venv/bin/python" -m agent.local_server
}
main "$@"
