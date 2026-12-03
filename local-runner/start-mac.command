#!/bin/bash
# Flexi Studio local runner — double-click to start (first run installs everything, ~3-5 min).
cd "$(dirname "$0")/.." || exit 1

PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed. Install it with:  brew install python@3.12"
  echo "(No Homebrew? See https://brew.sh)"; read -n 1 -s -r -p "Press any key to close"; exit 1
fi

if [ ! -d .venv ]; then
  echo "First run: setting up (this takes a few minutes)…"
  "$PY" -m venv .venv || exit 1
fi
source .venv/bin/activate
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  pip install --upgrade pip >/dev/null
  pip install -r requirements.txt || { read -n 1 -s -r -p "Install failed. Press any key to close"; exit 1; }
  python -m playwright install chromium || exit 1
  touch .venv/.installed
fi

git pull --ff-only >/dev/null 2>&1 || true   # pick up the latest agent code when this is a git clone
python -m agent.local_server
