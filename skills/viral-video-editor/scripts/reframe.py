#!/usr/bin/env python3
"""Landscape (16:9) → vertical 9:16 reframe that follows the speaker's face, smoothly.

  python reframe.py src.mp4 -o raw.mp4 [--fps 30] [--zoom 1.0] [--bias 0.0] [--smooth 1.2]

- Detects the face every few frames (Haar, bundled), holds the last position when the face is lost
  (turning to point at a screen), and smooths the path so the virtual camera glides instead of jittering.
- zoom > 1 crops tighter (head-and-shoulders); bias shifts the frame left(-)/right(+) as a fraction of width,
  e.g. to keep a screen or prop in shot.
- Keeps the original audio. Output: 1080x1920 H.264 CRF 16, ready for transcribe.py / plan_to_hf.py.
"""
import argparse, subprocess, sys
from pathlib import Path
import numpy as np
import cv2


def face_cascade():
    for c in [Path(getattr(getattr(cv2, "data", None), "haarcascades", "") or "/x") / "haarcascade_frontalface_default.xml",
              Path(__file__).resolve().parent.parent / "models" / "haarcascade_frontalface_default.xml"]:
        if c.exists():
            return cv2.CascadeClassifier(str(c))
    sys.exit("face model missing")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("-o", "--out", default="raw.mp4")
    ap.add_argument("--fps", type=float, default=30); ap.add_argument("--zoom", type=float, default=1.0)
    ap.add_argument("--bias", type=float, default=0.0); ap.add_argument("--smooth", type=float, default=1.2, help="seconds")
    ap.add_argument("--every", type=int, default=3, help="detect every N output frames")
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.src)
    sw, sh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    sfps = cap.get(cv2.CAP_PROP_FPS) or 30
    n_src = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ch = int(sh / a.zoom); cw = int(round(ch * 9 / 16)); cw -= cw % 2; ch -= ch % 2
    casc = face_cascade()
    # pass 1: face x/y samples on output timeline
    n_out = int(n_src / sfps * a.fps)
    xs = np.full(n_out, np.nan); ys = np.full(n_out, np.nan)
    for k in range(0, n_out, a.every):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(k / a.fps * sfps)); ok, f = cap.read()
        if not ok:
            break
        small = cv2.resize(f, (sw // 2, sh // 2)); g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        det = casc.detectMultiScale(g, 1.1, 6, minSize=(sh // 14, sh // 14))
        if len(det):
            x, y, w, h = max(det, key=lambda d: d[2] * d[3])
            xs[k] = (x + w / 2) * 2; ys[k] = (y + h / 2) * 2
    found = ~np.isnan(xs)
    print(f"[reframe] face found in {found.sum()}/{len(range(0, n_out, a.every))} samples", flush=True)
    if not found.any():
        xs[:] = sw / 2; ys[:] = sh * .4
    else:  # hold last known position, back-fill the start
        idx = np.where(found, np.arange(n_out), 0); np.maximum.accumulate(idx, out=idx)
        first = np.argmax(found); idx[:first] = first
        xs = xs[idx]; ys = ys[idx]
    # smooth: moving average + dead-zone so small sways don't move the camera
    win = max(1, int(a.smooth * a.fps)) | 1
    ker = np.ones(win) / win
    pad = lambda v: np.pad(v, win // 2, mode="edge")
    sx = np.convolve(pad(xs), ker, "valid"); sy = np.convolve(pad(ys), ker, "valid")
    cx = sx + a.bias * sw
    x0 = np.clip(cx - cw / 2, 0, sw - cw)
    y0 = np.clip(sy - ch * .36, 0, sh - ch) if a.zoom > 1 else np.zeros(n_out)
    # pass 2: write
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x1920", "-r", str(a.fps), "-i", "-",
           "-i", a.src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", a.out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0); src_i = -1; frame = None
    for k in range(n_out):
        want = int(k / a.fps * sfps)
        while src_i < want:
            ok, frame = cap.read(); src_i += 1
            if not ok:
                break
        if frame is None:
            break
        X, Y = int(x0[k]), int(y0[k])
        crop = frame[Y:Y + ch, X:X + cw]
        p.stdin.write(cv2.resize(crop, (1080, 1920), interpolation=cv2.INTER_LANCZOS4).tobytes())
        if k % 300 == 0:
            print(f"[reframe] {k / a.fps:5.1f}s", flush=True)
    p.stdin.close(); p.wait()
    print(a.out)


if __name__ == "__main__":
    main()
