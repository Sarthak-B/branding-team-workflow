#!/bin/bash
# FlexiFunnels Studio — what the background service runs (Mac LaunchAgent / Linux systemd --user).
# Updates the project, then starts the runner. If the runner stops, the service starts this again.
main() {
  DIR="$(cd "$(dirname "$0")/.." && pwd)"
  export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
  for d in "$HOME"/.nvm/versions/node/*/bin "$HOME/.npm-global/bin" "$HOME/.bun/bin" "$HOME/.antigravity/bin"; do
    [ -d "$d" ] && PATH="$d:$PATH"
  done
  export PATH PYTHONUNBUFFERED=1 PYTHONUTF8=1 FLEXI_SERVICE=1 LANG="${LANG:-en_US.UTF-8}"
  mkdir -p "$HOME/.flexi-studio"
  # newest code + packages (quiet; a failed update never blocks the runner)
  bash "$DIR/local-runner/update.sh" >>"$HOME/.flexi-studio/update.log" 2>&1 || true
  cd "$DIR" || exit 1
  if [ "$(uname -s)" = "Darwin" ]; then
    # caffeinate -s: the Mac doesn't go to sleep while it's on the charger, so teammates' jobs keep running
    exec /usr/bin/caffeinate -s "$DIR/.venv/bin/python" -m agent.local_server
  fi
  exec "$DIR/.venv/bin/python" -m agent.local_server
}
main "$@"
