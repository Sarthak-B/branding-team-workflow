#!/usr/bin/env python3
"""Track an object in a B-roll clip so a label / selector box follows it.

  python track_object.py broll/s05_px-v123.mp4 --box 420,880,220,220 [--at 0] [--rate 10] [--still]

--box is x,y,w,h on the 1080x1920 FRAME (what you see in a render still, i.e. after cover-fit). Find it by
rendering a still of the scene (plan_to_hf.py --snapshot T) or with --still, which saves the clip's first frame
cover-fitted to 1080x1920 as <clip>_frame.jpg so you can read coordinates.
Prints a keyframe list [[t, x, y, w, h], ...] (scene seconds, frame coords): paste it as the scene's "track"
(fx "select") or as a label's "track" (fx "label"). Uses OpenCV CSRT (robust, CPU).
"""
import argparse, json, sys
import cv2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("--box"); ap.add_argument("--at", type=float, default=0)
    ap.add_argument("--rate", type=float, default=10); ap.add_argument("--still", action="store_true")
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.clip)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)); fps = cap.get(cv2.CAP_PROP_FPS) or 30
    s = max(1080 / W, 1920 / H); ox, oy = (1080 - W * s) / 2, (1920 - H * s) / 2
    to_src = lambda x, y, w, h: (int((x - ox) / s), int((y - oy) / s), max(4, int(w / s)), max(4, int(h / s)))
    to_frm = lambda x, y, w, h: [round(x * s + ox), round(y * s + oy), round(w * s), round(h * s)]
    cap.set(cv2.CAP_PROP_POS_MSEC, a.at * 1000); ok, fr = cap.read()
    if not ok:
        sys.exit("cannot read clip")
    if a.still:
        big = cv2.resize(fr, (round(W * s), round(H * s)))
        x0, y0 = int(-ox), int(-oy)
        out = a.clip.rsplit(".", 1)[0] + "_frame.jpg"
        cv2.imwrite(out, big[y0:y0 + 1920, x0:x0 + 1080]); print(out)
        if not a.box:
            return
    x, y, w, h = map(float, a.box.split(","))
    tr = cv2.TrackerCSRT_create(); tr.init(fr, to_src(x, y, w, h))
    keys = [[round(a.at, 2)] + [round(x), round(y), round(w), round(h)]]
    step = max(1, int(fps / a.rate)); k = 0; last = keys[0][1:]
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        k += 1
        good, bb = tr.update(fr)
        if k % step == 0:
            if good:
                cand = to_frm(*bb)
                jump = abs(cand[0] + cand[2] / 2 - last[0] - last[2] / 2) + abs(cand[1] + cand[3] / 2 - last[1] - last[3] / 2)
                if jump < 0.12 * 1920 * max(1, step / fps * 10):   # reject tracker glitches / lost target
                    last = cand
            keys.append([round(a.at + k / fps, 2)] + last)
    print(json.dumps(keys))


if __name__ == "__main__":
    main()
