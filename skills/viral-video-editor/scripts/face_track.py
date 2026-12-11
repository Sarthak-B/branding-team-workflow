#!/usr/bin/env python3
"""Face track for live reframing: the engine frames every shot around the speaker's face.

  python face_track.py src.mp4 [-o src.faces.json] [--rate 10] [--smooth 0.8]

Writes {"w","h","rate","pts":[[t, cx, cy, fw], ...]} with cx/cy/fw normalised to the frame (face centre + face width),
smoothed, with gaps (turned away / pointing at a screen) held at the last known position.
Put it in the plan:  "aroll": {"src": "src.mp4", "track": "src.faces.json"}
Then 16:9 footage needs NO pre-crop: full-frame scenes reframe to 9:16 around the face, and the bottom panel uses
the original landscape framing at full sharpness.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import cv2


MODELS = Path(__file__).resolve().parent.parent / "models"


def cascade():
    """OpenCV 4.x Haar cascade (OpenCV 5.1+ dropped CascadeClassifier — then YuNet is used)."""
    if not hasattr(cv2, "CascadeClassifier"):
        return None
    for c in [Path(getattr(getattr(cv2, "data", None), "haarcascades", "") or "/x") / "haarcascade_frontalface_default.xml",
              MODELS / "haarcascade_frontalface_default.xml",
              Path.home() / ".vve_models" / "haarcascade_frontalface_default.xml"]:
        if c.exists():
            return cv2.CascadeClassifier(str(c))
    return None


def yunet(w, h):
    m = MODELS / "face_detection_yunet_2023mar.onnx"
    if not hasattr(cv2, "FaceDetectorYN") or not m.exists():
        return None
    try:
        return cv2.FaceDetectorYN.create(str(m), "", (w, h), 0.6, 0.3, 50)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("-o", "--out")
    ap.add_argument("--rate", type=float, default=10); ap.add_argument("--smooth", type=float, default=0.8)
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.src)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30; n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    dur = n / fps; sc = 640 / max(W, H); sw, sh = int(W * sc), int(H * sc)
    yn = yunet(sw, sh); casc = cascade(); prof = None
    if yn is None and casc is None:
        sys.exit("no face detector: needs OpenCV with FaceDetectorYN (models/face_detection_yunet_2023mar.onnx) or CascadeClassifier")
    pf = Path(getattr(getattr(cv2, "data", None), "haarcascades", "") or "/x") / "haarcascade_profileface.xml"
    if casc is not None and pf.exists():
        prof = cv2.CascadeClassifier(str(pf))
    ts = np.arange(0, dur, 1 / a.rate)
    raw = np.full((len(ts), 3), np.nan)
    for i, t in enumerate(ts):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, f = cap.read()
        if not ok:
            continue
        small = cv2.resize(f, (sw, sh)); d = []
        if yn is not None:
            _, faces = yn.detect(small)
            if faces is not None:
                d = [tuple(int(v) for v in r[:4]) for r in faces if r[2] >= sh / 16]
        if not len(d) and casc is not None:
            g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            d = casc.detectMultiScale(g, 1.1, 5, minSize=(int(H * sc / 14),) * 2)
        if not len(d) and prof is not None and not prof.empty():
            d = prof.detectMultiScale(g, 1.1, 5, minSize=(int(H * sc / 14),) * 2)
        if len(d):
            x, y, w, h = max(d, key=lambda r: r[2] * r[3])
            raw[i] = [(x + w / 2) / sc / W, (y + h / 2) / sc / H, w / sc / W]
    ok = ~np.isnan(raw[:, 0])
    print(f"[track] face in {ok.sum()}/{len(ts)} samples", flush=True)
    if not ok.any():
        raw[:] = [0.5, 0.35, 0.18]
    else:
        idx = np.where(ok, np.arange(len(ts)), 0); np.maximum.accumulate(idx, out=idx); idx[: np.argmax(ok)] = np.argmax(ok)
        raw = raw[idx]
    # reject single-sample jumps, then smooth
    med = np.array([np.median(raw[max(0, i - 3): i + 4], axis=0) for i in range(len(raw))])
    k = max(1, int(a.smooth * a.rate)) | 1
    pad = np.pad(med, ((k // 2, k // 2), (0, 0)), mode="edge")
    sm = np.stack([np.convolve(pad[:, j], np.ones(k) / k, "valid") for j in range(3)], 1)
    out = Path(a.out) if a.out else Path(a.src).with_suffix(".faces.json")
    out.write_text(json.dumps({"w": W, "h": H, "rate": a.rate, "pts": [[round(float(t), 2)] + [round(float(v), 4) for v in p] for t, p in zip(ts, sm)]}))
    print(out)


if __name__ == "__main__":
    main()
