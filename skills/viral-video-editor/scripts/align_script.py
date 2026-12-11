#!/usr/bin/env python3
"""Time a KNOWN script to the audio without a speech-recognition model (offline fallback for transcribe.py).

  python align_script.py raw.mp4 script.txt [-o raw.words.json]

How: detects syllable nuclei (energy peaks in the 300-2500 Hz speech band) in the audio, counts the expected
syllables of every script word (numbers are expanded the way they are spoken), and maps the k-th syllable of
the script onto the k-th detected nucleus (rate-normalised). Pauses and fast/slow passages are absorbed because
the nuclei follow the real speech. Accuracy is typically ±0.3-0.5 s: fine for scene beats and titles; for
word-exact captions prefer transcribe.py when a Whisper model is available.
Writes the same files as transcribe.py (.words.json with words/segments/phrases, .txt, .srt).
"""
import argparse, json, re, subprocess, sys, wave
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from transcribe import phrases_from_words, ts, srt_ts  # noqa: E402

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words(n):
    n = int(n)
    if n < 20: return ONES[n]
    if n < 100: return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    if n < 1000: return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + num_words(n % 100))
    if n < 100000: return num_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + num_words(n % 1000))
    if n < 10000000: return num_words(n // 100000) + " lakh" + ("" if n % 100000 == 0 else " " + num_words(n % 100000))
    return num_words(n // 10000000) + " crore" + ("" if n % 10000000 == 0 else " " + num_words(n % 10000000))


def syllables(word):
    w = word.lower()
    if re.fullmatch(r"\d+(st|nd|rd|th)?", w):
        return syllables_text(num_words(re.sub(r"\D", "", w)))
    if re.fullmatch(r"\d+[.:]\d+", w):  # 7.30 / 7:30 -> seven thirty
        a, b = re.split(r"[.:]", w); return syllables_text(num_words(a) + " " + num_words(b))
    w = re.sub(r"[^a-z]", "", w)
    if not w: return 1
    if len(w) <= 3: return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w); w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]{1,2}", w)))


def syllables_text(t):
    return sum(syllables(x) for x in t.split())


def nuclei(wav_path):
    w = wave.open(str(wav_path)); sr = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    hop, win = int(sr * .01), int(sr * .025)
    n = (len(x) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(win), axis=1))
    f = np.fft.rfftfreq(win, 1 / sr); band = (f > 300) & (f < 2500)
    e = np.log(spec[:, band].sum(1) + 1e-6)
    k = np.ones(5) / 5; e = np.convolve(e, k, "same")
    floor = np.percentile(e, 20); top = np.percentile(e, 95)
    thr = floor + (top - floor) * .35
    peaks = []
    for i in range(3, n - 3):
        if e[i] >= thr and e[i] == e[i - 3:i + 4].max():
            lo = min(e[max(0, i - 12):i].min(), e[i + 1:i + 13].min())
            if e[i] - lo > .25 and (not peaks or i - peaks[-1] >= 8):
                peaks.append(i)
    return np.array(peaks) * .01, e, thr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media"); ap.add_argument("script"); ap.add_argument("-o", "--out")
    ap.add_argument("--words-per-phrase", type=int, default=7)
    a = ap.parse_args()
    src = Path(a.media); wav = src.with_suffix(".align.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)], check=True)
    nuc, e, thr = nuclei(wav)
    text = Path(a.script).read_text() if Path(a.script).exists() else a.script
    toks = [t for t in re.split(r"\s+", text.strip()) if t]
    syl = np.array([syllables(t) for t in toks]); cum = np.concatenate([[0], np.cumsum(syl)])
    S, N = cum[-1], len(nuc)
    print(f"[align] {len(toks)} words, {S} expected syllables, {N} detected nuclei", flush=True)
    pos = lambda k: np.interp(k * (N - 1) / max(1, S - 1), np.arange(N), nuc)
    words = []
    for i, t in enumerate(toks):
        s = float(pos(cum[i])) - .06; e_ = float(pos(max(cum[i], cum[i + 1] - 1))) + .12
        words.append({"w": t, "s": round(max(0, s), 3), "e": round(e_, 3)})
    for i in range(len(words) - 1):
        words[i]["e"] = min(words[i]["e"], words[i + 1]["s"])
    phrases = phrases_from_words(words, a.words_per_phrase)
    out = Path(a.out) if a.out else src.with_suffix(".words.json")
    out.write_text(json.dumps({"language": "aligned", "method": "syllable-nuclei", "words": words, "segments": phrases, "phrases": phrases}, indent=1))
    src.with_suffix(".txt").write_text("\n".join(f"[{ts(p['s'])}-{ts(p['e'])}] {p['text']}" for p in phrases))
    src.with_suffix(".srt").write_text("\n".join(f"{i+1}\n{srt_ts(p['s'])} --> {srt_ts(p['e'])}\n{p['text']}\n" for i, p in enumerate(phrases)))
    wav.unlink(missing_ok=True)
    print(out)


if __name__ == "__main__":
    main()
