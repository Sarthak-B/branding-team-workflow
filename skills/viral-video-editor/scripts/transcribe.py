#!/usr/bin/env python3
"""Word-level transcript for editing decisions and caption timing.

  python transcribe.py raw.mp4 [-o raw.words.json] [--model small] [--lang en] [--words-per-phrase 7]

Writes:
  <name>.words.json   {"words":[{"w","s","e"}], "segments":[{"text","s","e"}], "phrases":[{"text","s","e"}]}
  <name>.txt          readable transcript with [mm:ss.s] timestamps per segment (read this to plan the edit)
  <name>.srt          phrase-level subtitles (6-8 words / phrase, the premium-caption rule)
Models (faster-whisper, CPU int8): tiny | base | small (default, good) | medium | large-v3 (best, slow).
"""
import argparse, json, re, sys
from pathlib import Path


def ts(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:04.1f}"


def srt_ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def phrases_from_words(words, n=7):
    """Group words into 6-8 word phrases, breaking early on punctuation or pauses > 0.35s."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        gap = (words[i + 1]["s"] - w["e"]) if i + 1 < len(words) else 9
        end_punct = re.search(r"[.!?,;:]$", w["w"])
        nxt_ends = i + 1 < len(words) and re.search(r"[.!?,;:]$", words[i + 1]["w"]) and gap < .35
        if (len(cur) >= n + 1 and not (nxt_ends and len(cur) < n + 2)) or (len(cur) >= max(3, n - 2) and (end_punct or gap > .35)) or gap > .8:
            out.append({"text": " ".join(x["w"] for x in cur), "s": cur[0]["s"], "e": cur[-1]["e"]}); cur = []
    if cur:
        out.append({"text": " ".join(x["w"] for x in cur), "s": cur[0]["s"], "e": cur[-1]["e"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("-o", "--out")
    ap.add_argument("--model", default="small")
    ap.add_argument("--lang", default=None)
    ap.add_argument("--words-per-phrase", type=int, default=7)
    a = ap.parse_args()
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper missing: run scripts/setup.sh")
    model = WhisperModel(a.model, device="auto", compute_type="int8")
    segs, info = model.transcribe(a.src, language=a.lang, word_timestamps=True, vad_filter=True)
    words, segments = [], []
    for s in segs:
        segments.append({"text": s.text.strip(), "s": round(s.start, 3), "e": round(s.end, 3)})
        for w in s.words or []:
            words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)})
    phrases = phrases_from_words(words, a.words_per_phrase)
    src = Path(a.src)
    out = Path(a.out) if a.out else src.with_suffix(".words.json")
    out.write_text(json.dumps({"language": info.language, "duration": info.duration, "words": words, "segments": segments, "phrases": phrases}, indent=1))
    src.with_suffix(".txt").write_text("\n".join(f"[{ts(s['s'])}-{ts(s['e'])}] {s['text']}" for s in segments))
    src.with_suffix(".srt").write_text("\n".join(f"{i+1}\n{srt_ts(p['s'])} --> {srt_ts(p['e'])}\n{p['text']}\n" for i, p in enumerate(phrases)))
    print(out)


if __name__ == "__main__":
    main()
