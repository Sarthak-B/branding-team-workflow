"""Break reference videos down for style training.

For every video given, writes into <out>/<name>/:
  transcript.txt        segment-timed transcript
  words.json            word-level timestamps
  cuts.txt              scene-cut times + pacing stats (avg/median shot length)
  sheets/sheet_NN.jpg   timestamped contact sheets (4x3 tiles)
  cuts/cut_NNN.jpg      one frame at every detected cut
  summary.json          duration, resolution, fps, cut stats

Usage:
  python -I analyze_refs.py <out_dir> <video1> [video2 ...] [--step 3] [--scene 0.2] [--model small] [--lang hi] [--no-vad]
  Hindi/Hinglish or noisy audio: --model large-v3 --lang hi --no-vad

Needs ffmpeg/ffprobe on PATH and `pip install faster-whisper`.
"""
import argparse, json, os, re, statistics, subprocess, sys
from pathlib import Path


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe(video):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate:format=duration", "-of", "json", video])
    d = json.loads(r.stdout)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"width": s["width"], "height": s["height"],
            "fps": round(int(num) / int(den), 2), "duration": float(d["format"]["duration"])}


def font_path():
    for p in ["C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(p):
            return p.replace(":", "\\:")
    return None


def contact_sheets(video, out, step):
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    fp = font_path()
    label = (f",drawtext=fontfile='{fp}':text='%{{pts\\:hms}}':x=8:y=8:fontsize=26:"
             "fontcolor=yellow:box=1:boxcolor=black@0.7") if fp else ""
    vf = f"fps=1/{step},scale=480:-1{label},tile=4x3:padding=4"
    run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vf", vf, "-q:v", "3",
         str(out / "sheets" / "sheet_%02d.jpg")])


def scene_cuts(video, out, thresh):
    (out / "cuts").mkdir(parents=True, exist_ok=True)
    r = run(["ffmpeg", "-v", "info", "-y", "-i", video, "-vf",
             f"select='gt(scene,{thresh})',showinfo,scale=640:-1", "-fps_mode", "vfr",
             "-q:v", "4", str(out / "cuts" / "cut_%03d.jpg")])
    times = [float(t) for t in re.findall(r"pts_time:([0-9.]+)", r.stderr)]
    # collapse bursts (animated transitions fire many cuts within 0.3 s)
    merged = []
    for t in times:
        if not merged or t - merged[-1] > 0.3:
            merged.append(t)
    return merged


def transcribe(video, out, model_name, lang=None, vad=True):
    from faster_whisper import WhisperModel
    wav = out / "audio.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", str(wav)])
    try:
        model = WhisperModel(model_name, device="cuda", compute_type="float16")
        segs, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=vad, language=lang, condition_on_previous_text=False)
        segs = list(segs)
    except Exception:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        segs, info = model.transcribe(str(wav), word_timestamps=True, vad_filter=vad, language=lang, condition_on_previous_text=False)
        segs = list(segs)
    with open(out / "transcript.txt", "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"[{s.start:7.2f}-{s.end:7.2f}] {s.text.strip()}\n")
    words = [{"s": round(w.start, 2), "e": round(w.end, 2), "w": w.word.strip()}
             for s in segs for w in (s.words or [])]
    with open(out / "words.json", "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)
    wav.unlink(missing_ok=True)
    return info.language, len(words)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--step", type=float, default=3, help="seconds between contact-sheet tiles")
    ap.add_argument("--scene", type=float, default=0.2, help="ffmpeg scene-change threshold")
    ap.add_argument("--model", default="small", help="faster-whisper model size")
    ap.add_argument("--no-transcript", action="store_true")
    ap.add_argument("--lang", default=None, help="force language, e.g. hi, en (Hinglish: hi)")
    ap.add_argument("--no-vad", action="store_true", help="keep speech over music/noise")
    a = ap.parse_args()

    for v in a.videos:
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(v).stem).strip("_")
        out = Path(a.out) / name
        out.mkdir(parents=True, exist_ok=True)
        info = probe(v)
        print(f"[{name}] {info}", flush=True)
        contact_sheets(v, out, a.step)
        cuts = scene_cuts(v, out, a.scene)
        shots = [b - a_ for a_, b in zip([0.0] + cuts, cuts + [info["duration"]]) if b - a_ > 0.05]
        stats = {"cuts": len(cuts),
                 "avg_shot_s": round(statistics.mean(shots), 2) if shots else None,
                 "median_shot_s": round(statistics.median(shots), 2) if shots else None,
                 "cuts_per_min": round(len(cuts) / info["duration"] * 60, 1)}
        with open(out / "cuts.txt", "w") as f:
            f.write(json.dumps(stats) + "\n" + " ".join(f"{t:.2f}" for t in cuts) + "\n")
        if not a.no_transcript:
            lang, nwords = transcribe(v, out, a.model, a.lang, not a.no_vad)
            stats.update(language=lang, words=nwords,
                         words_per_min=round(nwords / info["duration"] * 60))
        with open(out / "summary.json", "w") as f:
            json.dump({**info, **stats}, f, indent=2)
        print(f"[{name}] done: {stats}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
