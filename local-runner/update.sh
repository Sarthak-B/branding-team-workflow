#!/bin/bash
# Creator Studio — keep this laptop's copy current (Mac / Linux).
# Run by install.sh and every time the background runner starts. Safe to run any time.
#   1. newest project files from GitHub (zip — no git or Xcode needed)
#   2. Python 3.12 + packages through uv (fast, no system Python needed)
#   3. renderer browser + person-cutout model, downloaded once
# Progress lines go to stdout and, when STUDIO_CHAN is set, to the dashboard's setup log.

main() {   # everything runs inside main so replacing this file mid-update is safe
REPO="Sarthak-B/branding-team-workflow"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/.creator-studio"
mkdir -p "$STATE"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"
CHAN="${STUDIO_CHAN:-}"
[[ "$CHAN" =~ ^ffs[a-z0-9]{8,40}$ ]] || CHAN=""

say() {
  echo "▸ $1"
  [ -n "$CHAN" ] && curl -s -m 6 -H "Content-Type: text/plain" --data-binary "$1" "https://ntfy.sh/$CHAN" >/dev/null 2>&1
  return 0
}
fail() { say "✗ $1"; exit 1; }

# ---- uv (Python manager) -------------------------------------------------------------
if ! command -v uv >/dev/null 2>&1; then
  say "Installing uv (Python manager, one time)…"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >"$STATE/uv-install.log" 2>&1 \
    || fail "Couldn't install uv: $(tail -n 2 "$STATE/uv-install.log" | tr '\n' ' ')"
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || fail "uv installed but isn't on PATH — open a new Terminal and run setup again."
fi

# ---- project files ---------------------------------------------------------------------
if [ "${STUDIO_SKIP_CODE:-0}" != 1 ]; then
  SHA="$(curl -fsS -m 15 -H 'Accept: application/vnd.github.sha' "https://api.github.com/repos/$REPO/commits/main" 2>/dev/null)"
  [[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || SHA=""      # rate-limited or offline → just use main
  HAVE="$(cat "$STATE/version" 2>/dev/null)"
  if [ -n "$SHA" ] && [ "$SHA" != "$HAVE" ] || [ ! -f "$DIR/agent/local_server.py" ]; then
    REF="${SHA:-main}"
    say "Downloading the newest project files (${REF:0:7})…"
    TMP="$(mktemp -d)"
    if { curl -fsSL -m 180 "https://codeload.github.com/$REPO/zip/$REF" -o "$TMP/p.zip" || curl -fsSL -m 180 "https://codeload.github.com/$REPO/zip/main" -o "$TMP/p.zip"; } && unzip -q "$TMP/p.zip" -d "$TMP"; then
      SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
      # copy over the old files; .venv and anything the runner made are left alone
      (cd "$SRC" && tar cf - .) | (cd "$DIR" && tar xf -) && [ -n "$SHA" ] && printf '%s' "$SHA" > "$STATE/version"
      chmod +x "$DIR"/local-runner/*.sh "$DIR"/local-runner/*.command 2>/dev/null
      say "✓ Project files up to date"
    elif [ -f "$DIR/agent/local_server.py" ]; then
      say "⚠ Couldn't download updates — keeping the files already here"
    else
      fail "Couldn't download the project files. Check the internet connection and paste the command again."
    fi
    rm -rf "$TMP"
  fi
fi
cd "$DIR" || fail "Project folder missing: $DIR"

# ---- Python + packages -----------------------------------------------------------------
PY="$DIR/.venv/bin/python"
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1; then
  say "Setting up Python 3.12 (one time, about a minute)…"
  rm -rf "$DIR/.venv"
  uv venv -q --python 3.12 "$DIR/.venv" >"$STATE/venv.log" 2>&1 || fail "Couldn't set up Python: $(tail -n 2 "$STATE/venv.log" | tr '\n' ' ')"
  rm -f "$STATE/req.hash"
fi
SUM="shasum"; command -v shasum >/dev/null 2>&1 || SUM="sha1sum"
REQ_HASH="$( (cat requirements.txt; "$PY" -V) 2>/dev/null | $SUM | cut -c1-40)"
if [ "$REQ_HASH" != "$(cat "$STATE/req.hash" 2>/dev/null)" ]; then
  say "Installing Python packages (1–3 minutes the first time)…"
  uv pip install -q --python "$PY" -r requirements.txt >"$STATE/pip.log" 2>&1 \
    || fail "Package install failed: $(tail -n 3 "$STATE/pip.log" | tr '\n' ' ')"
  printf '%s' "$REQ_HASH" > "$STATE/req.hash"
  say "✓ Python packages installed"
fi

# ---- one-time downloads ------------------------------------------------------------------
if [ ! -f "$STATE/chromium.ok" ]; then
  say "Installing the renderer browser (Chromium, one time)…"
  "$PY" -m playwright install chromium >"$STATE/pw.log" 2>&1 && touch "$STATE/chromium.ok" && say "✓ Renderer browser installed" \
    || say "⚠ Renderer browser didn't download ($(grep -m1 -oE 'Error: .{0,140}' "$STATE/pw.log" || tail -n 1 "$STATE/pw.log")) — thumbnails will use Google Chrome instead; setup retries next time"
fi
if [ ! -f "$STATE/cutout.ok" ]; then
  say "Downloading the person-cutout model (≈170 MB, one time)…"
  "$PY" -c "from rembg import new_session; new_session('u2net_human_seg')" >"$STATE/cutout.log" 2>&1 && touch "$STATE/cutout.ok" && say "✓ Cutout model ready" \
    || say "⚠ Cutout model didn't download — it will retry on the first thumbnail run"
fi
# ---- Node.js 22 for HyperFrames video edits (portable, no admin password) ---------------------
NODE_OK=0
if command -v node >/dev/null 2>&1; then
  node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=19)?0:1)' >/dev/null 2>&1 && NODE_OK=1
fi
if [ "$NODE_OK" = 0 ] && [ -x "$STATE/node/bin/node" ]; then NODE_OK=1; fi
if [ "$NODE_OK" = 0 ]; then
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) NP=darwin-arm64 ;; Darwin-x86_64) NP=darwin-x64 ;; Linux-x86_64) NP=linux-x64 ;; Linux-aarch64) NP=linux-arm64 ;; *) NP="" ;;
  esac
  if [ -n "$NP" ]; then
    say "Installing Node.js 22 for video edits (one time, ~50 MB)…"
    BASE="https://nodejs.org/dist/latest-v22.x"
    SUMS="$(curl -fsSL -m 30 "$BASE/SHASUMS256.txt" 2>/dev/null)"
    FILE="$(printf '%s\n' "$SUMS" | grep -oE "node-v22\.[0-9]+\.[0-9]+-$NP\.tar\.gz" | head -n 1)"
    WANT="$(printf '%s\n' "$SUMS" | grep " $FILE\$" | cut -d' ' -f1)"
    TMP="$(mktemp -d)"
    if [ -n "$FILE" ] && curl -fsSL -m 300 "$BASE/$FILE" -o "$TMP/n.tgz" \
       && [ "$( (shasum -a 256 "$TMP/n.tgz" 2>/dev/null || sha256sum "$TMP/n.tgz") | cut -d' ' -f1)" = "$WANT" ]; then
      rm -rf "$STATE/node" && mkdir -p "$STATE/node" && tar xzf "$TMP/n.tgz" -C "$STATE/node" --strip-components 1 \
        && say "✓ Node.js $("$STATE/node/bin/node" --version) ready" || say "⚠ Node.js didn't unpack — video edits stay off; setup retries next time"
    else
      say "⚠ Node.js didn't download — video edits stay off until it does (or: brew install node)"
    fi
    rm -rf "$TMP"
  fi
fi
# the dashboard's "Start the runner" button: a creatorstudio:// link that starts this runner
bash "$DIR/local-runner/url-handler.sh" 2>>"$STATE/url-handler.log" | while read -r l; do say "$l"; done
[ -x "$STATE/node/bin/node" ] && export PATH="$STATE/node/bin:$PATH"
if command -v npm >/dev/null 2>&1 && [ ! -f "$STATE/hyperframes-0.10.33.ok" ]; then
  say "Installing HyperFrames 0.10.33 (video renderer, one time)…"
  npm i -g --prefix "$( [ -x "$STATE/node/bin/node" ] && echo "$STATE/node" || npm config get prefix)" hyperframes@0.10.33 >"$STATE/hf-install.log" 2>&1 \
    && touch "$STATE/hyperframes-0.10.33.ok" && say "✓ HyperFrames installed" \
    || say "⚠ HyperFrames didn't install ($(tail -n 1 "$STATE/hf-install.log")) — edits use npx instead"
  command -v hyperframes >/dev/null 2>&1 && hyperframes telemetry disable >/dev/null 2>&1
fi
return 0
}
main "$@"
exit $?
