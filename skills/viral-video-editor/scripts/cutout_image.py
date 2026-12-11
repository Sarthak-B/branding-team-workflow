#!/usr/bin/env python3
"""Cut the subject out of a still image (for "text behind subject", product/object shots, avatars).

  python cutout_image.py photo.jpg [more.jpg ...] [--model isnet-general-use|u2net_human_seg|birefnet-portrait]

Writes <name>_cutout.png (RGBA, same size). People → u2net_human_seg; products/objects → isnet-general-use (default);
best hair on portraits (slow) → birefnet-portrait. Models download once to ~/.u2net via rembg.
"""
import argparse
from pathlib import Path
from PIL import Image, ImageFilter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+"); ap.add_argument("--model", default="isnet-general-use")
    a = ap.parse_args()
    from rembg import new_session, remove
    s = new_session(a.model)
    for p in a.images:
        im = Image.open(p).convert("RGB")
        m = remove(im, session=s, only_mask=True, post_process_mask=True).filter(ImageFilter.GaussianBlur(0.8))
        out = Path(p).with_name(Path(p).stem + "_cutout.png")
        rgba = im.copy(); rgba.putalpha(m); rgba.save(out)
        print(out)


if __name__ == "__main__":
    main()
