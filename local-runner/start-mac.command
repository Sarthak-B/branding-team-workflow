#!/bin/bash
# Creator Studio — restart the background runner (double-click). It also picks up the newest version.
# Not set up yet? Use the dashboard: Settings → Local run → Set up this computer.
. "$(cd "$(dirname "$0")" && pwd)/names.sh"
OLD="$(old_service)" && [ ! -f "$HOME/Library/LaunchAgents/$LABEL.plist" ] && LABEL="$OLD"   # not moved to the new name yet
PL="$HOME/Library/LaunchAgents/$LABEL.plist"
if [ -f "$PL" ]; then
  launchctl kickstart -k "gui/$(id -u)/$LABEL" 2>/dev/null || { launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null; launchctl bootstrap "gui/$(id -u)" "$PL"; }
  echo "Restarting the Creator Studio runner…"
  for i in $(seq 1 45); do curl -s -m 2 http://127.0.0.1:8787/health >/dev/null 2>&1 && { echo "✓ Runner is running. You can close this window."; exit 0; }; sleep 2; done
  echo "The runner didn't come back. Last log lines:"; tail -n 15 "$STATE/runner.log"
else
  cd "$(dirname "$0")/.." && bash local-runner/run.sh
fi
