#!/usr/bin/env python3
"""Podcast clipper: turn a clip EDL (chosen by Claude from the transcript) into a multi-angle 9:16 raw clip.

  python podcast_cut.py faces <video>                 # detect people -> prints left/right face centres (for virtual angles)
  python podcast_cut.py cut clip.edl.json -o clip.mp4 # assemble the clip

EDL format (see references/podcast-clipper.md):
{
  "sources": {"wide": "cam_wide.mp4", "host": "cam_host.mp4", "guest": "cam_guest.mp4"},  # any names; 1..n cameras
  "offsets": {"host": 0.0, "guest": -0.42},    # seconds to ADD to timeline time for each source (sync)
  "audio": "wide",                              # which source carries the master audio
  "virtual": {"host_cu": {"from": "wide", "cx": 0.27, "cy": 0.38, "zoom": 2.2},   # optional crops of one wide cam
              "guest_cu": {"from": "wide", "cx": 0.73, "cy": 0.38, "zoom": 2.2}},
  "segments": [ {"in": 1312.4, "out": 1318.9, "angle": "host", "role": "question"},
                {"in": 1320.1, "out": 1331.0, "angle": "guest", "role": "answer"},
                {"in": 1331.0, "out": 1338.2, "angle": "split"} ]
}
Angles: any source name, any virtual name, "split" (host top / guest bottom), "wide" letterboxed on a blurred fill
when the source is landscape, or add "punch": 1.15 to a segment for an emphasis punch-in.
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path

W, H = 1080, 1920



def face_cascade(cv2):
    """Haar face detector: from OpenCV's data dir, else the copy bundled in the skill's models/ folder."""
    from pathlib import Path as _P
    for c in [_P(getattr(getattr(cv2, "data", None), "haarcascades", "") or "/nonexistent") / "haarcascade_frontalface_default.xml",
              _P(__file__).resolve().parent.parent / "models" / "haarcascade_frontalface_default.xml"]:
        if c.exists():
            return cv2.CascadeClassifier(str(c))
    raise RuntimeError("haarcascade_frontalface_default.xml not found")

def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg failed:\n{' '.join(cmd)}\n{r.stderr[-1500:]}")


def dims(p):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", p], capture_output=True, text=True).stdout
    w, h = o.strip().split(",")[:2]
    return int(w), int(h)


def faces(video, samples=24):
    import cv2, numpy as np
    cap = cv2.VideoCapture(video); n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    casc = face_cascade(cv2)
    pts = []
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (i + .5) / samples)); ok, f = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY); hh, ww = g.shape
        for (x, y, w, h) in casc.detectMultiScale(g, 1.1, 6, minSize=(ww // 25, ww // 25)):
            pts.append(((x + w / 2) / ww, (y + h / 2) / hh, w / ww))
    if not pts:
        print("no faces found — set cx/cy by eye"); return
    import numpy as np
    a = np.array(pts); xs = np.sort(a[:, 0])
    gap = np.argmax(np.diff(xs)) if len(xs) > 1 else 0
    groups = [a[a[:, 0] <= xs[gap]], a[a[:, 0] > xs[gap]]] if len(xs) > 1 and np.diff(xs).max() > .15 else [a]
    for g, name in zip(groups, ["left", "right"]):
        cx, cy, fw = np.median(g, 0)
        print(json.dumps({"person": name, "cx": round(float(cx), 3), "cy": round(float(cy), 3), "suggested_zoom": round(float(min(3.0, .28 / fw)), 2), "hits": len(g)}))


def seg_filter(src, angle, virt, punch=1.0):
    sw, sh = dims(src)
    if angle in virt:
        v = virt[angle]; z = v.get("zoom", 2.0) * punch
        ch = sh / z * 1.0; cw = ch * W / H
        if cw > sw:
            cw = sw; ch = cw * H / W
        x = max(0, min(sw - cw, v["cx"] * sw - cw / 2)); y = max(0, min(sh - ch, v["cy"] * sh - ch * .38))
        return f"crop={int(cw)}:{int(ch)}:{int(x)}:{int(y)},scale={W}:{H}"
    if sw / sh > 1.0 and angle.endswith("wide"):
        return (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-.12[bg];"
                f"[b]scale={W}:-2[fg];[bg][fg]overlay=0:(H-h)/2")
    zf = f",scale=iw*{punch}:ih*{punch},crop={W}:{H}" if punch != 1 else ""
    return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{zf}"


def cut(edl_path, out):
    edl = json.loads(Path(edl_path).read_text()); base = Path(edl_path).parent
    src = {k: str((base / v).resolve()) for k, v in edl["sources"].items()}
    off = edl.get("offsets", {}); virt = edl.get("virtual", {}); aud = edl.get("audio", next(iter(src)))
    tmp = Path(tempfile.mkdtemp()); parts = []
    for i, s in enumerate(edl["segments"]):
        ang = s.get("angle", next(iter(src))); dur = s["out"] - s["in"]; p = tmp / f"{i:03d}.mp4"
        a_in = s["in"] + off.get(aud, 0)
        if ang == "split":
            top, bot = edl.get("split", ["host", "guest"])
            ins = []
            for name in (top, bot):
                srcname = virt[name]["from"] if name in virt else name
                ins += ["-ss", str(s["in"] + off.get(srcname, 0)), "-t", str(dur), "-i", src[srcname]]
            ftop = seg_filter(src[virt[top]["from"] if top in virt else top], top, virt).replace(f"scale={W}:{H}", f"scale={W}:{H//2}").replace(f"crop={W}:{H}", f"crop={W}:{H//2}")
            fbot = seg_filter(src[virt[bot]["from"] if bot in virt else bot], bot, virt).replace(f"scale={W}:{H}", f"scale={W}:{H//2}").replace(f"crop={W}:{H}", f"crop={W}:{H//2}")
            fc = f"[0:v]{ftop}[t];[1:v]{fbot}[b];[t][b]vstack[v]"
            cmd = ["ffmpeg", "-v", "error", "-y", *ins, "-ss", str(a_in), "-t", str(dur), "-i", src[aud], "-filter_complex", fc + f";[2:a]afade=t=in:d=0.01,afade=t=out:st={dur-0.012:.3f}:d=0.012[a]", "-map", "[v]", "-map", "[a]"]
        else:
            srcname = virt[ang]["from"] if ang in virt else ang
            vf = seg_filter(src[srcname], ang, virt, s.get("punch", 1.0))
            cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(s["in"] + off.get(srcname, 0)), "-t", str(dur), "-i", src[srcname], "-ss", str(a_in), "-t", str(dur), "-i", src[aud],
                   "-filter_complex", f"[0:v]{vf}[v];[1:a]afade=t=in:d=0.01,afade=t=out:st={dur-0.012:.3f}:d=0.012[a]", "-map", "[v]", "-map", "[a]"]
        cmd += ["-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "192k", str(p)]
        run(cmd); parts.append(p)
        print(f"[clip] seg {i+1}/{len(edl['segments'])} {ang} {dur:.1f}s", flush=True)
    lst = tmp / "list.txt"; lst.write_text("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)])
    print(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("faces"); f.add_argument("video")
    c = sp.add_parser("cut"); c.add_argument("edl"); c.add_argument("-o", "--out", default="clip.mp4")
    a = ap.parse_args()
    faces(a.video) if a.cmd == "faces" else cut(a.edl, a.out)
