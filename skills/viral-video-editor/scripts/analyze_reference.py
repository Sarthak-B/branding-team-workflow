#!/usr/bin/env python3
"""Frame-by-frame breakdown of REFERENCE videos — the method used to train this skill on a style.

  python analyze_reference.py ref1.mp4 [ref2.mp4 ...] -o analysis/ [--every 0.5] [--no-transcript]

For each video writes into analysis/<name>/:
  shots.json        every cut (scene change) with start/end/length + dominant colours of the shot
  sheet_XX.jpg      contact sheets: one frame every --every seconds, timestamped (READ THESE with the image viewer)
  shot_XXX.jpg      first frame of every shot
  transcript.txt    timestamped transcript (if faster-whisper is installed)
  report.md         stats: cuts/sec, average shot length, % of shots with a face (A-roll vs full-screen graphic),
                    brightness (dark vs light scenes), and the transcript aligned to shots
Then: open the sheets + report and fill references/style-template.md for the new style.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw



def face_cascade(cv2):
    """Haar face detector: from OpenCV's data dir, else the copy bundled in the skill's models/ folder."""
    from pathlib import Path as _P
    for c in [_P(getattr(getattr(cv2, "data", None), "haarcascades", "") or "/nonexistent") / "haarcascade_frontalface_default.xml",
              _P(__file__).resolve().parent.parent / "models" / "haarcascade_frontalface_default.xml"]:
        if c.exists():
            return cv2.CascadeClassifier(str(c))
    raise RuntimeError("haarcascade_frontalface_default.xml not found")

def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def duration(p):
    return float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).stdout.strip() or 0)


def cuts(p, thr=0.15, fps=15):
    """Cut detection on small greyscale frames: a cut = a spike in frame difference (also catches cuts
    between scenes that share the same background, which ffmpeg's scene score misses)."""
    w, h = 72, 128
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
    if len(f) < 3:
        return []
    d = np.abs(np.diff(f, axis=0)).mean((1, 2)) / 255.0           # 0..1
    base = np.convolve(d, np.ones(9) / 9, mode="same")
    lim = max(thr * 0.1, 0.012)
    out = []
    for k in range(len(d)):
        if d[k] > lim and d[k] > 2.5 * base[k] * 0.6 and d[k] == d[max(0, k - 2):k + 3].max():
            t = (k + 1) / fps
            if not out or t - out[-1] > 0.15:
                out.append(round(t, 3))
    return out


def frame_at(p, t, w=360):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", p, "-frames:v", "1", "-vf", f"scale={w}:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
    from io import BytesIO
    return Image.open(BytesIO(r.stdout)).convert("RGB") if r.stdout else None


def dom_colors(img, k=4):
    a = np.asarray(img.resize((64, 114))).reshape(-1, 3).astype(float)
    r = np.random.default_rng(0); c = a[r.choice(len(a), k, replace=False)]
    for _ in range(8):
        lab = ((a[:, None] - c[None]) ** 2).sum(-1).argmin(1)
        c = np.array([a[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(k)])
    cnt = np.bincount(lab, minlength=k)
    return ["#%02x%02x%02x" % tuple(int(x) for x in c[j]) for j in np.argsort(-cnt)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+")
    ap.add_argument("-o", "--out", default="analysis")
    ap.add_argument("--every", type=float, default=0.5)
    ap.add_argument("--no-transcript", action="store_true")
    ap.add_argument("--threshold", type=float, default=0.15, help="scene-change sensitivity (lower = more cuts)")
    a = ap.parse_args()
    try:
        import cv2
        casc = face_cascade(cv2)
    except Exception:
        casc = None
    for v in a.videos:
        name = Path(v).stem.replace(" ", "_"); od = Path(a.out) / name; od.mkdir(parents=True, exist_ok=True)
        D = duration(v); cs = [0.0] + cuts(v, a.threshold) + [D]
        shots = []
        for i in range(len(cs) - 1):
            s, e = cs[i], cs[i + 1]
            if e - s < 0.04:
                continue
            im = frame_at(v, s + min(.1, (e - s) / 2))
            if im is None:
                continue
            im.save(od / f"shot_{len(shots):03d}.jpg")
            g = np.asarray(im.convert("L"))
            face = False
            if casc is not None:
                face = len(casc.detectMultiScale(g, 1.1, 6, minSize=(30, 30))) > 0
            shots.append({"i": len(shots), "start": round(s, 2), "end": round(e, 2), "len": round(e - s, 2), "face": bool(face),
                          "brightness": round(float(g.mean()) / 255, 2), "colors": dom_colors(im)})
        # contact sheets
        times = np.arange(0, D, a.every); per = 24
        for si in range(0, len(times), per):
            chunk = times[si:si + per]; cols = 6; rows = int(np.ceil(len(chunk) / cols))
            sheet = Image.new("RGB", (cols * 240, rows * 450), "black"); d = ImageDraw.Draw(sheet)
            for j, t in enumerate(chunk):
                im = frame_at(v, float(t), 240)
                if im is None:
                    continue
                im = im.resize((240, int(240 * im.height / im.width)))
                sheet.paste(im.crop((0, 0, 240, min(426, im.height))), ((j % cols) * 240, (j // cols) * 450))
                d.rectangle([(j % cols) * 240, (j // cols) * 450 + 426, (j % cols) * 240 + 240, (j // cols) * 450 + 450], fill="black")
                d.text(((j % cols) * 240 + 6, (j // cols) * 450 + 430), f"{t:6.2f}s", fill="white")
            sheet.save(od / f"sheet_{si // per:02d}.jpg", quality=85)
        (od / "shots.json").write_text(json.dumps(shots, indent=1))
        tr = []
        if not a.no_transcript:
            try:
                from faster_whisper import WhisperModel
                m = WhisperModel("small", compute_type="int8")
                segs, _ = m.transcribe(v, word_timestamps=False, vad_filter=True)
                tr = [{"s": round(s.start, 2), "e": round(s.end, 2), "text": s.text.strip()} for s in segs]
                (od / "transcript.txt").write_text("\n".join(f"[{x['s']:7.2f}-{x['e']:7.2f}] {x['text']}" for x in tr))
            except Exception as e:
                print("transcript skipped:", e)
        L = [s["len"] for s in shots] or [0]
        face_share = sum(s["len"] for s in shots if s["face"]) / max(D, .01)
        rep = [f"# {name}", f"- duration: {D:.1f}s, shots: {len(shots)}, avg shot: {np.mean(L):.2f}s, median {np.median(L):.2f}s, cuts/sec: {len(shots)/max(D,.01):.2f}",
               f"- time with a visible face (A-roll-ish): {face_share*100:.0f}%  | full-screen graphics / b-roll: {(1-face_share)*100:.0f}%",
               f"- dark shots: {sum(s['brightness']<.35 for s in shots)}, light shots: {sum(s['brightness']>.65 for s in shots)}", "", "## Shots"]
        for s in shots:
            said = " ".join(x["text"] for x in tr if x["s"] < s["end"] and x["e"] > s["start"])[:160]
            rep.append(f"- #{s['i']:03d} {s['start']:6.2f}-{s['end']:6.2f} ({s['len']:.2f}s) face={s['face']} bright={s['brightness']} {' '.join(s['colors'][:3])} | {said}")
        (od / "report.md").write_text("\n".join(rep))
        print(od / "report.md")


if __name__ == "__main__":
    main()
