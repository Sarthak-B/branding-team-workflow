#!/usr/bin/env python3
"""Speaker cut-out for VIDEO with Robust Video Matting (temporally stable, clean hair, no colour spill).

  python matte_video.py raw.mp4 -o matte/ [--fps 30] [--ranges 0-4.5,12-15] [--dr 0.375] [--work 1080]

Writes matte/000001.png … (1-based, one per output frame at --fps, RGBA). Frames outside --ranges are skipped
(only scenes that show the cut-out need it). Edges use RVM's de-spilled foreground colour so green/blue screens
or coloured walls don't leave a halo; the solid interior keeps the original pixels (sharp).

Model: ~/.vve_models/rvm_mobilenetv3_fp32.onnx (setup.sh downloads it). --dr = downsample ratio:
0.25 fast / 0.375 default / 0.5 finest hair. CPU ≈ 0.3–0.6 s per 1080×1920 frame; GPU via onnxruntime-gpu.
"""
import argparse, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image

MODEL = Path.home() / ".vve_models" / "rvm_mobilenetv3_fp32.onnx"


def parse_ranges(s, fps, n):
    if not s:
        return [(0, n)]
    out = []
    for part in s.split(","):
        a, b = part.split("-")
        out.append((max(0, int(float(a) * fps) - 2), min(n, int(float(b) * fps) + 2)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("-o", "--out", default="matte")
    ap.add_argument("--fps", type=float, default=30); ap.add_argument("--ranges", default="")
    ap.add_argument("--dr", type=float, default=0.375); ap.add_argument("--work", type=int, default=1080, help="process width (lower = faster)")
    ap.add_argument("--choke", type=float, default=0.06, help="alpha levels: cut faint edge noise")
    a = ap.parse_args()
    import onnxruntime as ort
    if not MODEL.exists():
        sys.exit(f"missing {MODEL} — run scripts/setup.sh")
    prov = [p for p in ["CUDAExecutionProvider", "CoreMLExecutionProvider", "CPUExecutionProvider"] if p in ort.get_available_providers()]
    sess = ort.InferenceSession(str(MODEL), providers=prov)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "default=nw=1", a.video], capture_output=True, text=True).stdout
    kv = dict(l.split("=") for l in probe.split() if "=" in l)
    W, H, D = int(kv["width"]), int(kv["height"]), float(kv["duration"])
    n_total = int(D * a.fps)
    ww = min(a.work, W); hh = int(round(H * ww / W / 2) * 2)
    for (f0, f1) in parse_ranges(a.ranges, a.fps, n_total):
        todo = [k for k in range(f0, f1) if not (out / f"{k + 1:06d}.png").exists()]
        if not todo:
            continue
        # decode the span once at the output fps (warm-up 1 s earlier so the recurrent state is settled)
        warm = min(f0, int(a.fps))
        t0 = (f0 - warm) / a.fps
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", a.video, "-t", f"{(f1 - f0 + warm) / a.fps + 0.1:.3f}",
               "-vf", f"fps={a.fps},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        rec = [np.zeros((1, 1, 1, 1), np.float32)] * 4
        dr = np.array([a.dr], np.float32)
        k = f0 - warm
        print(f"[matte] frames {f0 + 1}-{f1} ({(f1 - f0) / a.fps:.1f}s)", flush=True)
        while k < f1:
            buf = p.stdout.read(W * H * 3)
            if len(buf) < W * H * 3:
                break
            full = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
            small = np.asarray(Image.fromarray(full).resize((ww, hh), Image.BILINEAR), np.float32) / 255 if ww != W else full.astype(np.float32) / 255
            fgr, pha, *rec = sess.run(None, {"src": small.transpose(2, 0, 1)[None], "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": dr})
            if k >= f0:
                al = pha[0, 0]; fg = fgr[0].transpose(1, 2, 0)
                if ww != W:
                    al = np.asarray(Image.fromarray((al * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), np.float32) / 255
                    fg = np.asarray(Image.fromarray((np.clip(fg, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255
                al = np.clip((al - a.choke) / (1 - 2 * a.choke), 0, 1)
                src = full.astype(np.float32) / 255
                wgt = np.clip((al - 0.88) / 0.12, 0, 1)[..., None]
                col = src * wgt + fg * (1 - wgt)
                rgba = np.dstack([(np.clip(col, 0, 1) * 255).astype(np.uint8), (al * 255).astype(np.uint8)])
                Image.fromarray(rgba, "RGBA").save(out / f"{k + 1:06d}.png", compress_level=1)
                if (k - f0) % 60 == 0:
                    print(f"[matte]   {k + 1}", flush=True)
            k += 1
        p.kill()
    print(out)


if __name__ == "__main__":
    main()
