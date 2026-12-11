#!/usr/bin/env python3
"""Premium colour theory, step by step (Principle 1 of the premium talking-head style).

1. Collect accent colour SOURCES from the raw footage (shirt, lamp, window, wall…).
2. Pick ONE accent.
3. Extract a VIBRANT bright version and a DEEP dark rich version of it.
4. Take a white and a black and TINT both toward the accent.
Those 4 colours drive backgrounds, elements and text for the whole edit.

  python palette.py raw.mp4                 # list candidate accents + swatch image (candidates.png)
  python palette.py raw.mp4 --pick 2        # build the 4-colour theme from candidate #2
  python palette.py --hex "#E8B04A"         # build from a hex you chose by eye
Output: theme JSON to paste into plan.theme (style "premium").
"""
import argparse, colorsys, json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def frames(src, n=8):
    d = Path(tempfile.mkdtemp())
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src], capture_output=True, text=True).stdout or 10)
    for i in range(n):
        subprocess.run(["ffmpeg", "-v", "error", "-ss", str(dur * (i + .5) / n), "-i", src, "-frames:v", "1", "-vf", "scale=320:-2", str(d / f"{i}.jpg")])
    return [np.asarray(Image.open(p).convert("RGB")) for p in sorted(d.glob("*.jpg"))]


def kmeans(px, k=10, it=15, seed=0):
    r = np.random.default_rng(seed)
    c = px[r.choice(len(px), k, replace=False)].astype(float)
    for _ in range(it):
        lab = ((px[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            m = px[lab == j]
            if len(m):
                c[j] = m.mean(0)
    counts = np.bincount(lab, minlength=k)
    return c, counts


def hx(rgb):
    return "#" + "".join(f"{int(max(0, min(255, round(v)))):02x}" for v in rgb)


def from_hex(h):
    h = h.lstrip("#"); return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def build(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in rgb))
    vib = colorsys.hsv_to_rgb(h, max(.72, min(.92, s * 1.25 + .1)), max(.9, v))
    # deep: shift hue slightly toward warmer/darker neighbour, rich saturation, low value
    deep = colorsys.hsv_to_rgb((h - .03) % 1 if h < .5 else (h + .02) % 1, min(1, max(.8, s * 1.3)), .58)
    vib = [x * 255 for x in vib]; deep = [x * 255 for x in deep]
    white = [255 + (c - 255) * .07 for c in vib]
    black = [12 + (c - 12) * .07 for c in deep]
    return {"style": "premium", "vibrant": hx(vib), "deep": hx(deep), "white": hx(white), "black": hx(black)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="?")
    ap.add_argument("--pick", type=int)
    ap.add_argument("--hex")
    ap.add_argument("-k", type=int, default=10)
    a = ap.parse_args()
    if a.hex:
        print(json.dumps(build(from_hex(a.hex)), indent=2)); return
    if not a.src:
        sys.exit("give a video/image or --hex")
    imgs = frames(a.src) if Path(a.src).suffix.lower() not in {".jpg", ".png", ".jpeg"} else [np.asarray(Image.open(a.src).convert("RGB").resize((320, 568)))]
    px = np.concatenate([i.reshape(-1, 3) for i in imgs])[::3]
    c, n = kmeans(px, a.k)
    cands = []
    for rgb, cnt in zip(c, n):
        h, s, v = colorsys.rgb_to_hsv(*(rgb / 255))
        cands.append({"hex": hx(rgb), "share": round(float(cnt / n.sum()), 3), "saturation": round(float(s), 2), "value": round(float(v), 2),
                      "usable_accent": bool(s > .25 and .25 < v)})
    cands.sort(key=lambda x: (-x["usable_accent"], -x["saturation"] * (x["share"] ** .3)))
    if a.pick is not None:
        print(json.dumps(build(from_hex(cands[a.pick]["hex"])), indent=2)); return
    sw = Image.new("RGB", (110 * len(cands), 150), "white"); d = ImageDraw.Draw(sw)
    for i, cd in enumerate(cands):
        d.rectangle([i * 110, 0, i * 110 + 105, 110], fill=cd["hex"]); d.text((i * 110 + 4, 118), f"{i} {cd['hex']}", fill="black")
    out = Path(a.src).with_name("palette_candidates.png"); sw.save(out)
    for i, cd in enumerate(cands):
        print(i, cd)
    print(f"swatches: {out}\nPick the accent that comes from a real object in frame (shirt, lamp, window), then: --pick N")


if __name__ == "__main__":
    main()
