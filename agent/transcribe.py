"""Caption transcriber — video or audio → full transcript + SRT / VTT / TXT, on GitHub's cloud machines.

The dashboard starts the `transcribe.yml` workflow with:
  source    Google Drive link(s) to videos/audio or a folder, and/or `ghup:` lines for files uploaded from the
            dashboard (same no-setup upload path as the Compressor), one per line
  settings  JSON: {language: auto|hi|en|…, style: subtitles|reels, hindi: native|roman, model: accurate|fast}
  progress_channel  private ntfy.sh topic for live progress

Per file: download → FFmpeg pulls a small mono MP3 of the speech → cut into ~20-minute pieces at pauses (no word is
split) → Groq Whisper (word + segment timestamps) → pieces stitched back on one timeline → captions built →
optional Hinglish pass (Hindi written in English letters, timings unchanged) → the result JSON is stored as a git
blob and the dashboard builds the downloads from it.

File names and text only go to the private progress channel, never to the public GitHub log.

Local test:  python -m agent.transcribe --file talk.mp4 --settings '{"style":"reels"}'
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

from .compress import (CompressError, download, gh_store, list_sources, split_sources, work_dir, fmt_dur, fmt_size, _drive,
                       _event_inputs)
from .progress import Relay

AUDIO_URL = os.environ.get("GROQ_AUDIO_URL", "https://api.groq.com/openai/v1/audio/transcriptions")
CHAT_URL = os.environ.get("GROQ_CHAT_URL", "https://api.groq.com/openai/v1/chat/completions")
MODELS = {"accurate": "whisper-large-v3", "fast": "whisper-large-v3-turbo"}
PIECE_S = 20 * 60          # aim for ~20-minute audio pieces (about 7 MB each — under Groq's 25 MB upload limit)
SEARCH_S = 90              # look this far either side of a cut for a pause
MP3_KBPS = 48              # mono speech: small and still clear for Whisper
LANGS = {"auto", "hi", "en", "ur", "pa", "bn", "mr", "gu", "ta", "te", "kn", "ml", "es", "fr", "de", "ar", "pt", "ru", "ja", "zh"}


class TranscribeError(CompressError):
    pass


def norm_settings(raw) -> dict:
    try:
        s = json.loads(raw) if isinstance(raw, str) and raw.strip() else dict(raw or {})
    except Exception:
        s = {}
    lang = str(s.get("language") or "auto").lower()
    return {"language": lang if lang in LANGS else "auto",
            "style": "reels" if s.get("style") == "reels" else "subtitles",
            "hindi": "roman" if s.get("hindi") == "roman" else "native",
            "model": "fast" if s.get("model") == "fast" else "accurate",
            "prompt": str(s.get("prompt") or "")[:400]}


# ---------------------------------------------------------------- audio

def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def duration_of(path: Path) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise TranscribeError("Couldn't read this file — is it a video or audio file?")


def extract_audio(src: Path, dst: Path):
    r = run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(src), "-vn", "-map", "0:a:0",
             "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", f"{MP3_KBPS}k", str(dst)])
    if r.returncode != 0:
        if "matches no streams" in r.stderr or "Stream map" in r.stderr:
            raise TranscribeError("This file has no sound track, so there's nothing to transcribe.")
        raise TranscribeError("Couldn't read the sound: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])


def silences(path: Path) -> list[tuple[float, float]]:
    r = run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-af", "silencedetect=noise=-32dB:d=0.35", "-f", "null", "-"])
    out, start = [], None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            out.append((start, float(m.group(1))))
            start = None
    return out


def cut_points(total: float, quiet: list[tuple[float, float]]) -> list[float]:
    """Where to split the audio: every ~20 minutes, moved to the middle of the nearest pause."""
    cuts, t = [], PIECE_S
    while t < total - 60:
        near = [(a + b) / 2 for a, b in quiet if abs((a + b) / 2 - t) <= SEARCH_S]
        c = min(near, key=lambda x: abs(x - t)) if near else t
        if not cuts or c > cuts[-1] + 60:
            cuts.append(c)
        t = c + PIECE_S
    return cuts


def split_audio(path: Path, cuts: list[float], work: Path) -> list[tuple[Path, float]]:
    bounds = [0.0] + cuts + [None]
    pieces = []
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        dst = work / f"piece-{k:03d}.mp3"
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-i", str(path)]
        if b is not None:
            cmd += ["-t", f"{b - a:.3f}"]
        r = run(cmd + ["-c:a", "libmp3lame", "-b:a", f"{MP3_KBPS}k", str(dst)])
        if r.returncode != 0:
            raise TranscribeError("Couldn't cut the sound into pieces.")
        pieces.append((dst, a))
    return pieces


# ---------------------------------------------------------------- Groq Whisper

def groq_key() -> str:
    k = os.environ.get("GROQ_API_KEY", "")
    if not k:
        raise TranscribeError("The cloud has no Groq key — add the GROQ_API_KEY repository secret (README → Groq).")
    return k


def whisper(piece: Path, s: dict, log) -> dict:
    data = [("model", MODELS[s["model"]]), ("response_format", "verbose_json"), ("temperature", "0"),
            ("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
    if s["language"] != "auto":
        data.append(("language", s["language"]))
    if s["prompt"]:
        data.append(("prompt", s["prompt"]))
    waited = 0
    for attempt in range(12):
        try:
            with open(piece, "rb") as fh:
                r = requests.post(AUDIO_URL, headers={"Authorization": f"Bearer {groq_key()}"}, data=data,
                                  files={"file": (piece.name, fh, "audio/mpeg")}, timeout=(20, 600))
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code == 429:      # free plan: about 2 hours of audio per hour — wait it out
            wait = min(600.0, float(r.headers.get("retry-after") or 30) + 2)
            if waited + wait > 3 * 3600:
                break
            log(f"Groq's speech limit reached — waiting {fmt_dur(wait)} and going on")
            time.sleep(wait)
            waited += wait
            continue
        if r.status_code in (401, 403):
            raise TranscribeError("Groq refused the key (check the GROQ_API_KEY secret).")
        if r.status_code == 413:
            raise TranscribeError("A sound piece was too big for Groq.")
        if r.status_code >= 500:
            time.sleep(8 * (attempt + 1))
            continue
        try:
            msg = r.json().get("error", {}).get("message", "")
        except Exception:
            msg = r.text[:200]
        raise TranscribeError(f"Groq couldn't transcribe this ({r.status_code}): {msg[:200]}")
    raise TranscribeError("Groq kept refusing (busy or over the free limit). Try again in an hour.")


def merge(results: list[tuple[dict, float]]) -> dict:
    """Pieces → one timeline (each piece's times shifted by where it starts)."""
    segs, words, langs = [], [], []
    for res, off in results:
        if res.get("language"):
            langs.append(str(res["language"]).lower())
        for sg in res.get("segments") or []:
            t = str(sg.get("text") or "").strip()
            if t:
                segs.append({"start": round(float(sg["start"]) + off, 3), "end": round(float(sg["end"]) + off, 3), "text": t})
        for w in res.get("words") or []:
            t = str(w.get("word") or "").strip()
            if t:
                words.append({"start": round(float(w["start"]) + off, 3), "end": round(float(w["end"]) + off, 3), "w": t})
    lang = max(set(langs), key=langs.count) if langs else ""
    return {"segments": segs, "words": words, "language": lang}


# ---------------------------------------------------------------- captions

END_P = re.compile(r"[.!?।॥…]$")
SOFT_P = re.compile(r"[,;:—–]$")


def cues_from_words(words: list[dict], max_chars: int, max_secs: float, max_words: int) -> list[dict]:
    cues, cur = [], []

    def flush():
        if cur:
            cues.append({"start": cur[0]["start"], "end": cur[-1]["end"], "text": " ".join(x["w"] for x in cur)})
            cur.clear()
    for w in words:
        if cur:
            text = " ".join(x["w"] for x in cur) + " " + w["w"]
            gap = w["start"] - cur[-1]["end"]
            if len(text) > max_chars or w["end"] - cur[0]["start"] > max_secs or len(cur) >= max_words or gap > 0.8:
                flush()
        cur.append(w)
        if END_P.search(w["w"]) or (SOFT_P.search(w["w"]) and len(cur) >= max(2, max_words // 2)):
            flush()
    flush()
    return cues


def build_cues(m: dict, style: str) -> list[dict]:
    if m["words"]:
        if style == "reels":
            cues = cues_from_words(m["words"], 24, 2.2, 4)       # 2–4 punchy words on screen at a time
        else:
            cues = cues_from_words(m["words"], 84, 6.0, 16)      # up to two 42-character lines
            for c in cues:
                c["text"] = wrap2(c["text"], 42)
    else:  # Whisper gave no word times: fall back to its sentences
        cues = [{"start": s["start"], "end": s["end"], "text": wrap2(s["text"], 42)} for s in m["segments"]]
    for a, b in zip(cues, cues[1:]):   # never overlap; stay up a moment longer when there's room
        a["end"] = min(max(a["end"], a["start"] + 0.5), b["start"]) if b["start"] > a["start"] else a["end"]
    return [c for c in cues if c["text"].strip()]


def wrap2(text: str, width: int) -> str:
    """At most two lines, split near the middle at a space."""
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    mid, best = len(text) // 2, None
    for i, ch in enumerate(text):
        if ch == " " and (best is None or abs(i - mid) < abs(best - mid)):
            best = i
    return text if best is None else text[:best] + "\n" + text[best + 1:]


def ts(t: float, sep: str = ",") -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues) -> str:
    return "\n".join(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n" for i, c in enumerate(cues, 1))


def to_vtt(cues) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{ts(c['start'], '.')} --> {ts(c['end'], '.')}\n{c['text']}\n" for c in cues)


def to_text(m: dict) -> str:
    """Readable paragraphs: a new paragraph after a pause of 1.5 s or more."""
    paras, cur, last = [], [], None
    for s in m["segments"]:
        if last is not None and s["start"] - last > 1.5 and cur:
            paras.append(" ".join(cur)); cur = []
        cur.append(s["text"]); last = s["end"]
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(" ".join(p.split()) for p in paras).strip() + "\n"


# ---------------------------------------------------------------- Hinglish (Hindi in English letters)

DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def romanize(lines: list[str], log) -> list[str]:
    """Hindi written in Devanagari → Hinglish in English letters, line for line (timings stay exactly the same).
    Lines without Devanagari are left alone; any batch the AI gets wrong keeps the original."""
    key = os.environ.get("GROQ_API_KEY", "")
    model = os.environ.get("GROQ_TEXT_MODEL") or "llama-3.3-70b-versatile"
    idx = [i for i, l in enumerate(lines) if DEVANAGARI.search(l)]
    if not idx or not key:
        return lines
    out = list(lines)
    for b in range(0, len(idx), 60):
        batch = idx[b:b + 60]
        ask = {str(k): lines[i] for k, i in enumerate(batch)}
        prompt = ("Rewrite each Hindi line in Hinglish: the same words written in English letters the way Indians type on "
                  "WhatsApp (e.g. 'मैं आपको बताता हूँ' → 'main aapko batata hoon'). Keep English words as they are, do not "
                  "translate, keep line breaks (\\n) where they are. Reply with JSON only: an object with the same keys.\n\n"
                  + json.dumps(ask, ensure_ascii=False))
        try:
            r = requests.post(CHAT_URL, headers={"Authorization": f"Bearer {key}"}, timeout=120,
                              json={"model": model, "temperature": 0, "response_format": {"type": "json_object"},
                                    "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            got = json.loads(r.json()["choices"][0]["message"]["content"])
            if not isinstance(got, dict) or set(got) != set(ask):
                raise ValueError("lines don't match")
            for k, i in enumerate(batch):
                v = str(got[str(k)]).strip()
                if v and not DEVANAGARI.search(v):
                    out[i] = v
        except Exception as e:
            log(f"Hinglish pass skipped for {len(batch)} lines ({type(e).__name__}) — kept the Hindi letters")
    return out


# ---------------------------------------------------------------- one file

def transcribe_one(i: int, f: dict, s: dict, relay: Relay, drive=None, keep: Path | None = None) -> dict:
    t0, name = time.time(), f["name"]
    work = Path(tempfile.mkdtemp(prefix=f"tr{i}-", dir=work_dir()))

    def prog(phase, pct, **kw):
        relay.event({"t": "tr", "k": "prog", "i": i, "phase": phase, "pct": round(pct, 1), **kw})

    def log(msg):
        relay.log(f"[{i + 1}] {msg}")

    try:
        src = Path(f["local"]) if f.get("local") else work / ("src" + (Path(name).suffix.lower() or ".mp4"))
        if not f.get("local"):
            relay.log(f"[{i + 1}] downloading the {'upload' if f.get('upload') else 'file from Drive'}", public=True)
            prog("download", 0)
            download(drive, f, src, lambda fr: prog("download", fr * 15))
        prog("audio", 15)
        aud = work / "speech.mp3"
        extract_audio(src, aud)
        if not f.get("local"):
            src.unlink(missing_ok=True)          # the video isn't needed any more — free the disk
        total = duration_of(aud)
        cuts = cut_points(total, silences(aud)) if total > PIECE_S + 60 else []
        pieces = split_audio(aud, cuts, work) if cuts else [(aud, 0.0)]
        log(f"{fmt_dur(total)} of sound · {len(pieces)} piece{'s' if len(pieces) > 1 else ''} · Whisper {MODELS[s['model']]}"
            + ("" if s["language"] == "auto" else f" · language {s['language']}"))
        results = []
        for k, (pc, off) in enumerate(pieces):
            prog("transcribe", 20 + 70 * k / len(pieces), piece=k + 1, pieces=len(pieces))
            results.append((whisper(pc, s, log), off))
        m = merge(results)
        if not m["segments"] and not m["words"]:
            raise TranscribeError("No speech was heard in this file.")
        prog("captions", 92)
        cues = build_cues(m, s["style"])
        lang = m["language"]
        if s["hindi"] == "roman" and (lang.startswith("hi") or any(DEVANAGARI.search(c["text"]) for c in cues[:50])):
            log("writing the Hindi in English letters (Hinglish)")
            for c, t in zip(cues, romanize([c["text"] for c in cues], log)):
                c["text"] = t
            for sg, t in zip(m["segments"], romanize([x["text"] for x in m["segments"]], log)):
                sg["text"] = t
        text = to_text(m)
        stem = Path(name).stem
        result = {"name": name, "stem": stem, "duration": round(total, 2), "language": lang, "style": s["style"],
                  "text": text, "srt": to_srt(cues), "vtt": to_vtt(cues), "cues": len(cues),
                  "words": len(text.split()), "secs": round(time.time() - t0)}
        prog("save", 96)
        if keep:   # local test: write the files next to each other
            keep.mkdir(parents=True, exist_ok=True)
            for ext in ("srt", "vtt"):
                (keep / f"{stem}.{ext}").write_text(result[ext], encoding="utf-8")
            (keep / f"{stem}.txt").write_text(text, encoding="utf-8")
            ref = None
        else:
            blob = work / "result.json"
            blob.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            ref = gh_store(blob, lambda fr: None)
        relay.event({"t": "tr", "k": "file_done", "i": i, "gh": ref, "name": name, "duration": result["duration"],
                     "language": lang, "cues": result["cues"], "words": result["words"], "secs": result["secs"],
                     "preview": text[:600]})
        relay.log(f"[{i + 1}] ✓ {result['words']} words · {result['cues']} captions · {lang or 'language ?'} · done in {fmt_dur(result['secs'])}")
        return result
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else f"{type(e).__name__}: {e}"
        relay.event({"t": "tr", "k": "file_err", "i": i, "msg": msg[:300]})
        relay.log(f"[{i + 1}] ✗ {msg[:200]}")
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- entry point

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-event", action="store_true")
    ap.add_argument("--file", help="local test: transcribe this file")
    ap.add_argument("--out-dir", default="/tmp/captions")
    ap.add_argument("--settings", default="")
    a = ap.parse_args()
    inp = _event_inputs() if a.from_event else {}
    relay = Relay(inp.get("progress_channel"))
    s = norm_settings(inp.get("settings") or a.settings)
    code = 0
    try:
        if a.file:
            f = {"id": "local", "name": Path(a.file).name, "local": a.file, "size": Path(a.file).stat().st_size}
            r = transcribe_one(0, f, s, relay, keep=Path(a.out_dir))
            print(json.dumps({k: v for k, v in r.items() if k not in ("srt", "vtt")}, ensure_ascii=False, indent=1)[:2000])
            return
        groq_key()
        ups, drive_src = split_sources(inp.get("source", ""))
        drive = _drive() if drive_src else None
        files = ups + (list_sources(drive, drive_src, audio=True) if drive_src else [])
        if not files:
            raise TranscribeError("Add a Google Drive link or upload a video.")
        if len(files) > 25:
            raise TranscribeError("That's more than 25 files — split it into smaller batches.")
        relay.event({"t": "tr", "k": "files", "files": [{"i": i, "name": f["name"], "size": int(f.get("size") or 0)} for i, f in enumerate(files)]})
        relay.log(f"Found {len(files)} file{'s' if len(files) != 1 else ''} to transcribe")
        failed = 0
        for i, f in enumerate(files):
            try:
                transcribe_one(i, f, s, relay, drive)
            except Exception:
                failed += 1
        relay.done(count=len(files), failed=failed)
        if failed:
            print(f"::error::{failed} file(s) couldn't be transcribed — see the dashboard for details")
            code = 1
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else f"{type(e).__name__}: {e}"
        print(f"::error::{msg[:300] if isinstance(e, CompressError) else 'Transcription failed — see the dashboard for details'}")
        relay.error(msg)
        code = 1
    finally:
        relay.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
