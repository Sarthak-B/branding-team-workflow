#!/usr/bin/env bash
# One-time setup for viral-video-editor v2.
#   bash scripts/setup.sh                 # everything
#   WHISPER=large-v3 bash scripts/setup.sh  # better transcription (slower)
# Installs: ffmpeg check, Node engine (Remotion) into ~/.vve/engine, Python deps, Chromium, and models:
#   Robust Video Matting (speaker cut-out), rembg isnet/u2net_human_seg (image cut-outs), faster-whisper.
set -e
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
ENGINE="${VVE_ENGINE:-$HOME/.vve/engine}"
PIP="python3 -m pip install -q"
python3 -m pip install --help 2>/dev/null | grep -q break-system-packages && PIP="$PIP --break-system-packages" || true

command -v ffmpeg >/dev/null || { echo "Install ffmpeg first (brew install ffmpeg / sudo apt install ffmpeg)"; exit 1; }
command -v node >/dev/null || { echo "Install Node.js 18+ first (https://nodejs.org)"; exit 1; }

echo "==> engine (Remotion) → $ENGINE"
mkdir -p "$ENGINE"
rsync -a --delete --exclude node_modules --exclude out "$SKILL/remotion/" "$ENGINE/" 2>/dev/null || { rm -rf "$ENGINE"; cp -R "$SKILL/remotion" "$ENGINE"; rm -rf "$ENGINE/node_modules"; }
(cd "$ENGINE" && npm install --no-audit --no-fund)

echo "==> python packages"
$PIP numpy pillow opencv-python-headless onnxruntime playwright "rembg[cpu]" faster-whisper
python3 -m playwright install chromium || true

echo "==> models"
mkdir -p ~/.vve_models
[ -f ~/.vve_models/rvm_mobilenetv3_fp32.onnx ] || curl -fsSL -o ~/.vve_models/rvm_mobilenetv3_fp32.onnx \
  https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx
cp -n "$SKILL/models/haarcascade_frontalface_default.xml" ~/.vve_models/ 2>/dev/null || true
python3 - <<PY
import os
from rembg import new_session
for m in ["isnet-general-use", "u2net_human_seg"]: new_session(m); print("  rembg", m)
from faster_whisper import WhisperModel
WhisperModel(os.environ.get("WHISPER", "small"), compute_type="int8"); print("  whisper ok")
PY
echo "==> done. Test: python3 $SKILL/scripts/render.py $SKILL/examples/demo/plan.json --sheet"
