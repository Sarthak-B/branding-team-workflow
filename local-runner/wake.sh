#!/bin/bash
# Creator Studio — started by the dashboard's "Start the runner" button (a creatorstudio:// link).
# Starts the background runner if it isn't running; "creatorstudio://restart" restarts it. Quiet: no window.
LABEL="com.flexifunnels.studio"
PL="$HOME/Library/LaunchAgents/$LABEL.plist"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/.flexi-studio"
PORT="${STUDIO_RUNNER_PORT:-8787}"
mkdir -p "$STATE"
case "${1:-}" in *restart*) WANT=restart ;; *) WANT=start ;; esac
echo "$(date '+%F %T') link: $WANT" >>"$STATE/wake.log"
if [ "$WANT" = start ] && curl -s -m 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then exit 0; fi
if [ "$(uname -s)" = Darwin ] && [ -f "$PL" ]; then
  launchctl kickstart -k "gui/$(id -u)/$LABEL" 2>>"$STATE/wake.log" \
    || { launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null; launchctl bootstrap "gui/$(id -u)" "$PL" 2>>"$STATE/wake.log"; }
elif command -v systemctl >/dev/null 2>&1 && systemctl --user cat flexi-studio >/dev/null 2>&1; then
  systemctl --user restart flexi-studio
else
  pkill -f "agent.local_server" 2>/dev/null
  nohup bash "$DIR/local-runner/run.sh" >>"$STATE/runner.log" 2>&1 &
fi
exit 0
