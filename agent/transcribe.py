"""Caption transcriber — video or audio → full transcript + SRT / VTT / TXT, on the Studio device (office Mac).

Runs inside the local runner, on a computer whose Claude Code has the **Captik** transcription connector (MCP):
  1. get the file   — an upload from the dashboard (git blob pieces) or a Google Drive link (this computer's Drive)
  2. FFmpeg         — a small mono MP3 of the speech (what Captik listens to)
  3. Captik         — Claude Code calls Captik and saves its timed transcript exactly as Captik returned it
  4. Claude checks  — fixes misheard / misspelled words, names and product terms using the context from the
                      dashboard and the brand tone; writes it in English or Hinglish. Line by line, so
                      every caption keeps its timing.
  5. captions       — Subtitles (up to two 42-character lines) or Reel captions (2–4 words at a time)

The result (text, srt, vtt, list of fixes) goes back to the dashboard as the job's result.

Local test with a stand-in Captik file:
  python -m agent.transcribe --file talk.mp4 --captic-json captic.json --settings '{"output":"hinglish","style":"reels"}'
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests

from . import cli_ai

OUTPUTS = ("auto", "hinglish", "english")   # auto: the exact words in the language spoken (Hindi in English letters)
ENGINES = ("captik", "claude")     # who listens: the Captik connector, or a speech model on this computer (then Claude checks)
ASR_MODEL = os.environ.get("STUDIO_ASR_MODEL", "large-v3-turbo")
_ASR: dict = {}
CAPTIC_TIMEOUT = 45 * 60      # transcribing a long recording can take a while
FIX_BATCH = 120               # lines per Claude check call — big enough to see the context, small enough to stay quick


class TranscribeError(RuntimeError):
    pass


def norm_settings(raw) -> dict:
    try:
        s = json.loads(raw) if isinstance(raw, str) and raw.strip() else dict(raw or {})
    except Exception:
        s = {}
    return {"output": s.get("output") if s.get("output") in OUTPUTS else "hinglish",
            "engine": s.get("engine") if s.get("engine") in ENGINES else "captik",
            "style": "reels" if s.get("style") == "reels" else "subtitles",
            "context": str(s.get("context") or "")[:2000],
            "verify": s.get("verify") is not False}      # Claude verifies the finished transcript before it is shown (default on)


def fmt_dur(s: float) -> str:
    s = int(round(s or 0)); h, m = divmod(s, 3600); m, s = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------------------------------------------------------------- the file

def fetch_upload(blobs: list[str], repo: str, dest: Path, log):
    """Join the pieces the dashboard uploaded (public repo: readable without a key)."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise TranscribeError("The upload's repository is missing.")
    hdr = {"Accept": "application/vnd.github.raw+json", "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if not tok:   # the team key this computer's own dashboard handed over: 5,000 downloads an hour instead of 60 per network
        try:
            tok = (Path.home() / ".creator-studio" / "github.key").read_text().strip()
        except Exception:
            tok = ""
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    with open(dest, "wb") as fh:
        for k, sha in enumerate(blobs):
            if not re.fullmatch(r"[0-9a-f]{40}", sha):
                raise TranscribeError("The upload's details were damaged — upload it again.")
            start = fh.tell()
            for attempt in range(5):
                try:
                    with requests.get(f"{api}/repos/{repo}/git/blobs/{sha}", headers=hdr, stream=True, timeout=(15, 120)) as r:
                        if r.status_code == 404:
                            raise TranscribeError("A piece of the upload is missing — upload it again.")
                        if r.status_code in (403, 429) and (r.headers.get("x-ratelimit-remaining") == "0" or r.headers.get("retry-after")):
                            reset = int(r.headers.get("x-ratelimit-reset") or 0)
                            wait = int(r.headers.get("retry-after") or 0) or max(0, reset - int(time.time()))
                            if wait <= 75 and attempt < 4:
                                log(f"GitHub asked to slow down — waiting {wait + 2}s")
                                time.sleep(wait + 2)
                                continue
                            when = time.strftime("%H:%M", time.localtime(reset)) if reset else "in a while"
                            raise TranscribeError(
                                f"GitHub's rate limit for downloads was reached on this network (it resets at {when})"
                                + ("" if tok else " — open the dashboard on this computer once so the runner gets the team key (5,000 an hour instead of 60), then press Retry")
                                + ".")
                        r.raise_for_status()
                        for chunk in r.iter_content(1024 * 1024):
                            fh.write(chunk)
                    break
                except TranscribeError:
                    raise
                except Exception as e:
                    fh.seek(start); fh.truncate()
                    if attempt == 4:
                        st = getattr(getattr(e, "response", None), "status_code", None)
                        raise TranscribeError(f"GitHub refused the download ({st}) — press Retry; if it repeats, the team key may need “Contents: Read”." if st
                                              else f"Couldn't download the upload from GitHub — this computer's internet dropped or a firewall blocked it ({type(e).__name__}).")
                    time.sleep(3 * (attempt + 1))
            log(f"downloaded piece {k + 1} of {len(blobs)}")


def fetch_drive(link: str, dest: Path, log) -> str:
    from .compress import drive_id
    from .drive import Drive
    try:
        d = Drive()
    except Exception:
        raise TranscribeError("Google Drive isn't connected on this computer — upload the file instead, or connect Drive in Settings.")
    fid = drive_id(link)
    meta = d.svc.files().get(fileId=fid, fields="id, name, mimeType, size", supportsAllDrives=True).execute()
    if meta["mimeType"] == "application/vnd.google-apps.folder":
        raise TranscribeError("That's a folder — paste the link to one video (or upload it).")
    from .compress import download
    download(d, meta, dest, lambda fr: None)
    log("downloaded from Drive")
    return meta["name"]


def drive_audio(link: str, dst: Path, log) -> str:
    """Pull only the sound of a Drive video, streamed straight into FFmpeg (it reads just what it needs and seeks
    with HTTP ranges) — no waiting for the whole video to download first. Returns the file's name."""
    from . import drive_live
    t0 = time.time()
    fid = drive_live.file_id(link)
    meta = drive_live._get(fid)
    if meta.get("mimeType") == "application/vnd.google-apps.folder":
        raise TranscribeError("That's a folder — pick the videos from the list instead.")
    r = run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
             "-headers", f"Authorization: Bearer {drive_live.token()}\r\n", "-reconnect", "1", "-reconnect_streamed", "1",
             "-i", drive_live.media_url(fid), "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "48k", str(dst)])
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        if "matches no streams" in r.stderr or "Stream map" in r.stderr:
            raise TranscribeError("This file has no sound track, so there's nothing to transcribe.")
        raise TranscribeError("stream:" + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
    log(f"pulled the sound from Drive in {fmt_dur(time.time() - t0)} (no full download)")
    return meta["name"]


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def duration_of(path: Path) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)])
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise TranscribeError("Couldn't read this file — is it a video or audio file?")


def extract_audio(src: Path, dst: Path):
    if not shutil.which("ffmpeg"):
        raise TranscribeError("FFmpeg isn't installed on this computer (Mac: brew install ffmpeg).")
    r = run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(src), "-vn", "-map", "0:a:0",
             "-ac", "1", "-ar", "16000", "-c:a", "libmp3lame", "-b:a", "48k", str(dst)])
    if r.returncode != 0:
        if "matches no streams" in r.stderr or "Stream map" in r.stderr:
            raise TranscribeError("This file has no sound track, so there's nothing to transcribe.")
        raise TranscribeError("Couldn't read the sound: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])


# ---------------------------------------------------------------- step 1 (Claude Code option): speech model on this computer

def asr_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("faster_whisper") is not None


def pcm16k(audio: Path):
    """The speech as 16 kHz mono float samples, decoded by FFmpeg. faster-whisper's own decoder uses PyAV, whose newer
    versions reject an option it passes (open() got an unexpected keyword argument 'metadata_errors') — giving it the
    samples directly avoids PyAV completely."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000",
                        "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise TranscribeError("Couldn't read the sound for the speech model: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["?"])[-1][:200])
    return np.frombuffer(r.stdout, dtype=np.float32)


def local_transcribe(audio: Path, total: float, s: dict, log) -> dict:
    """Claude can't hear audio, so a free Whisper model runs right here (offline, nothing uploaded); Claude checks next."""
    if not asr_available():
        raise TranscribeError("The on-device speech model isn't installed yet — restart the runner once so it updates.")
    from faster_whisper import WhisperModel
    if ASR_MODEL not in _ASR:
        log(f"loading the speech model ({ASR_MODEL}) — the very first time it downloads about 1.6 GB")
        try:
            _ASR[ASR_MODEL] = WhisperModel(ASR_MODEL, device="cpu", compute_type="int8")
        except Exception as e:
            raise TranscribeError(f"Couldn't load the speech model ({str(e)[:160]}) — check this computer's internet for the first download.")
    t0, last, segs = time.time(), 0.0, []
    pcm = pcm16k(audio)
    lang = speech_language(_ASR[ASR_MODEL], pcm, s["output"], log)
    it, info = _ASR[ASR_MODEL].transcribe(pcm, beam_size=5, vad_filter=True, word_timestamps=True, language=lang,
                                          initial_prompt=(s["context"][:220] or None))
    for sg in it:
        cli_ai.check_cancel()
        t = " ".join(str(sg.text).split())
        if t:
            words = [[round(float(w.start), 3), round(float(w.end), 3), str(w.word).strip()] for w in (getattr(sg, "words", None) or []) if str(w.word).strip()]
            segs.append({"start": round(float(sg.start), 3), "end": round(float(sg.end), 3), "text": t, **({"words": words} if words else {})})
        if sg.end - last >= 60 or sg.end >= total - 1:
            last = sg.end
            log(f"listened to {fmt_dur(sg.end)} of {fmt_dur(total)}")
    log(f"speech model: {len(segs)} lines in {fmt_dur(time.time() - t0)} · language {getattr(info, 'language', '?')}")
    reheard = 0
    if s.get("verify") and lang is None and s["output"] in ("auto", "hinglish"):
        segs, reheard = rehear_hindi(_ASR[ASR_MODEL], pcm, segs, s, log)
    return {"segments": segs, "language": getattr(info, "language", "") or "", "reheard": reheard}


def rehear_hindi(model, pcm, segs: list[dict], s: dict, log, win: int = 30) -> tuple[list[dict], int]:
    """Verification by ear, for Auto / Hinglish: the speech model may have heard a stretch of Hindi as English and
    translated it. Every 30 seconds written in English letters is checked for Hindi speech; where it is Hindi, that
    stretch is listened to again as Hindi (written as heard), so Claude gets the speaker's real words to put in English letters."""
    SR = 16000
    groups, i = [], 0
    while i < len(segs):                                 # ~30-second groups of whole lines
        j, a = i, segs[i]["start"]
        while j < len(segs) and segs[j]["end"] - a <= win:
            j += 1
        j = max(j, i + 1)
        groups.append((i, j)); i = j
    redo = []
    for i, j in groups:
        if any(DEVANAGARI.search(x["text"]) for x in segs[i:j]):
            continue                                     # already written as heard
        a, b = max(0.0, segs[i]["start"] - 0.2), segs[j - 1]["end"] + 0.2
        chunk = pcm[int(a * SR):int(b * SR)]
        if len(chunk) < SR:
            continue
        try:
            top, _, probs = model.detect_language(chunk)
            d = dict(probs or [])
            hi = float(d.get("hi", 0)) + float(d.get("ur", 0))
        except Exception:
            continue
        if top in ("hi", "ur") or hi >= 0.35:
            redo.append((i, j, a, b))
    if not redo:
        log("checked by ear: no part was translated — every line is as spoken")
        return segs, 0
    log(f"checked by ear: {len(redo)} part{'s' if len(redo) != 1 else ''} sounded Hindi but came out in English — listening again as Hindi")
    out, done = list(segs), 0
    for i, j, a, b in reversed(redo):
        cli_ai.check_cancel()
        try:
            it, _ = model.transcribe(pcm[int(a * SR):int(b * SR)], beam_size=5, vad_filter=True, word_timestamps=True, language="hi",
                                     initial_prompt=(s["context"][:220] or None))
            new = []
            for sg in it:
                t = " ".join(str(sg.text).split())
                if t:
                    words = [[round(a + float(w.start), 3), round(a + float(w.end), 3), str(w.word).strip()]
                             for w in (getattr(sg, "words", None) or []) if str(w.word).strip()]
                    new.append({"start": round(a + float(sg.start), 3), "end": round(a + float(sg.end), 3), "text": t, **({"words": words} if words else {})})
            if new:
                out[i:j] = new; done += 1
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ couldn't listen again at {fmt_dur(a)} ({str(e)[:80]}) — kept that part as it was")
    return out, done


# ---------------------------------------------------------------- step 1: Captik (through Claude Code)

def public_audio_link(audio: Path, total: float, work: Path, log) -> str:
    """A temporary web link to the speech audio, for a Captik that runs on its own servers (it can't open files on this
    computer). Kept on the relay for a few hours at a long random address; small mono MP3, under the relay's 15 MB."""
    import secrets
    kbps = min(48, int(14e6 * 8 / max(total, 1) / 1000))
    if kbps < 16:
        log("⚠ too long for a temporary audio link (over ~2 hours) — Captik gets the file path only")
        return ""
    src = audio
    if kbps < 48:
        src = work / "speech-link.mp3"
        r = run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(audio), "-c:a", "libmp3lame", "-b:a", f"{kbps}k", str(src)])
        if r.returncode != 0:
            return ""
    relay = os.environ.get("STUDIO_RELAY", "https://ntfy.sh").rstrip("/")
    from agent import relay as _relay
    if _relay.is_fb(relay):   # the team relay is Firebase: it gives no plain file links, so Captik gets the file path
        log("no temporary web link for Captik (the team relay is Firebase) — it gets the file path; the on-device speech model needs none")
        return ""
    try:
        r = requests.put(f"{relay}/ffa{secrets.token_hex(14)}", data=src.read_bytes(), timeout=(15, 300),
                         headers={"Filename": "speech.mp3", "Firebase": "no", "Cache": "no"})
        url = ((r.json() or {}).get("attachment") or {}).get("url", "")
        if url:
            log("made a temporary private link to the audio for Captik")
        return url
    except Exception as e:
        log(f"⚠ couldn't make an audio link for Captik ({type(e).__name__}) — it gets the file path only")
        return ""


def captic_transcribe(audio: Path, original: Path, work: Path, server: str, log, link: str = "") -> dict:
    """Claude Code calls the Captik connector and saves its timed transcript, untouched, for us to read."""
    where = (f"  - web link to the speech audio (MP3, works for a few hours — use this if Captik takes a URL): {link}\n" if link else "")
    prompt = f"""Use the **Captik** transcription tools (the `{server}` MCP server) to transcribe this recording:
{where}  - speech audio on this computer (small MP3, use this one if Captik takes a file): {audio}
  - original file on this computer: {original}

Ask Captik for timestamps on every segment (and on every word if it offers word timings). Do NOT correct, translate
or rewrite anything — keep Captik's words exactly; checking comes later.

Save the result in this folder ({work}):
  - if Captik gives timed text/JSON: write `captic.json` as
    {{"language": "<code or name>", "segments": [{{"start": <seconds>, "end": <seconds>, "text": "..."}}, ...]}}
  - if Captik gives SRT or WebVTT: write it unchanged to `captic.srt` or `captic.vtt`.
Then reply with one line: DONE, or the error Captik gave."""
    t0 = time.time()
    reply = cli_ai.claude_tools(prompt, work, allowed=f"mcp__{server},Read,Write", max_turns=40, timeout=CAPTIC_TIMEOUT,
                                purpose="transcribing with Captik", own_login=True)   # Captik is connected in this computer's Claude Code
    for name in ("captic.json", "captic.srt", "captic.vtt"):
        f = work / name
        if f.exists() and f.stat().st_size:
            segs, lang = parse_captic(f)
            if segs:
                log(f"Captik: {len(segs)} lines in {fmt_dur(time.time() - t0)}")
                return {"segments": segs, "language": lang}
    raise TranscribeError("Captik didn't return a transcript" + (f": {reply.strip()[:200]}" if reply.strip() else "."))


TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def _secs(t: str) -> float:
    m = TS.search(t)
    if not m:
        raise ValueError(t)
    h, mi, s, ms = m.group(1), m.group(2), m.group(3), m.group(4)
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_captic(path: Path) -> tuple[list[dict], str]:
    raw = path.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    if path.suffix == ".json":
        d = json.loads(raw)
        items = d.get("segments") if isinstance(d, dict) else d
        lang = str(d.get("language") or "") if isinstance(d, dict) else ""
        segs = []
        for x in items or []:
            if not isinstance(x, dict):
                continue
            t = str(x.get("text") or x.get("transcript") or "").strip()
            a, b = x.get("start", x.get("start_time")), x.get("end", x.get("end_time"))
            if t and a is not None and b is not None:
                a = _secs(a) if isinstance(a, str) and ":" in a else float(a)
                b = _secs(b) if isinstance(b, str) and ":" in b else float(b)
                segs.append({"start": round(a, 3), "end": round(max(b, a + 0.2), 3), "text": " ".join(t.split())})
        return sorted(segs, key=lambda s: s["start"]), lang
    segs = []   # SRT / VTT
    for block in re.split(r"\n\s*\n", raw.replace("\r", "")):
        lines = [l for l in block.strip().splitlines() if l.strip()]
        arrow = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if arrow is None:
            continue
        a, b = lines[arrow].split("-->")[:2]
        t = " ".join(" ".join(lines[arrow + 1:]).split())
        t = re.sub(r"<[^>]+>", "", t)
        if t:
            segs.append({"start": round(_secs(a), 3), "end": round(_secs(b), 3), "text": t})
    return segs, ""


def speech_language(model, pcm, output: str, log) -> str | None:
    """Which language the speech model should write in.
    Whisper guesses one language for the whole file, and Hinglish talk is often guessed as English — then it quietly
    TRANSLATES every Hindi sentence into English, and the speaker's real words are lost before Claude ever sees them.
    So for Auto and Hinglish, any real sign of Hindi makes it write Hindi as heard (Hindi letters); Claude then puts
    those in English letters, and English words back in English. English output keeps Whisper's own guess."""
    if output not in ("auto", "hinglish"):
        return None
    try:
        top, _, probs = model.detect_language(pcm, vad_filter=True, language_detection_segments=6)
        d = dict(probs or [])
        hi = float(d.get("hi", 0)) + float(d.get("ur", 0))
    except Exception as e:
        log(f"⚠ couldn't check the spoken language ({str(e)[:80]}) — writing it as Hindi to keep every word as said")
        return "hi"
    if top in ("hi", "ur") or hi >= (0.08 if output == "hinglish" else 0.2):
        log(f"spoken language: Hindi / Hinglish (Hindi {hi:.0%}) — writing every word as said, nothing translated")
        return "hi"
    log(f"spoken language: {top} (Hindi {hi:.0%})")
    return None


# ---------------------------------------------------------------- step 2: Claude checks and fixes

def brand_context() -> str:
    try:
        from .script_style import PRODUCT
        return PRODUCT
    except Exception:
        return "An AI platform that builds complete online sales systems (funnels, pages, checkout, CRM, automation)."


DEVANAGARI = re.compile(r"[\u0900-\u097F\u0600-\u06FF\u0750-\u077F]")   # Hindi letters (and Urdu, which Whisper sometimes uses)


VERBATIM = """HARD RULE — WORD FOR WORD: write exactly what the speaker says, nothing else.
- Do NOT correct grammar, tense, word order or sentence structure — keep the speaker's own words even when they are "wrong".
- Do NOT add, remove, reorder, summarise, polish or rephrase anything. Keep repeats and filler words that were spoken.
- NO punctuation at all: no full stops, commas, question or exclamation marks, quotes, dashes or apostrophes
  (digits like 8:30 or 2.5 stay as they are). Normal capitalisation of names is fine."""
OUT_HOW = {
    "auto": ("AUTO (exact words in the language spoken): fix nothing — only write each word the way it was said. English stays "
             "English, Hindi stays Hindi written in English letters as people type on WhatsApp (\"main aapko batata hoon\"). "
             "Never translate. Never use Devanagari."),
    "hinglish": ("HINGLISH: Hindi words in English letters as people type on WhatsApp (\"main aapko batata hoon\"), English words "
                 "as English. Never use Devanagari. Never translate."),
    "english": ("ENGLISH: English words stay exactly as spoken (no grammar fixes). Only where the speaker uses Hindi, translate "
                "those Hindi words into plain English, word for word as closely as possible, keeping the speaker's order and tone. "
                "Never use Devanagari."),
}
SCRIPT_NOTE = ("The speech model may write the WHOLE line in Hindi (or Urdu) letters, including the English words the speaker used. "
               "Write each Hindi word in English letters, and each English word back as the normal English word "
               "(वेबिनार → webinar, बिज़नेस → business, सेल्स → sales, एजेंटिक → agentic). Do not translate anything into English.")


def _same_words(a: str, b: str) -> float:
    import difflib
    wa, wb = [x for x in map(_norm, a.split()) if x], [x for x in map(_norm, b.split()) if x]
    return difflib.SequenceMatcher(None, wa, wb).ratio() if wa and wb else (1.0 if wa == wb else 0.0)


def fix_lines(lines: list[str], s: dict, log, strict: bool = False) -> tuple[list[str], list[str]]:
    """Claude checks the transcript line by line (same number of lines → timings stay exactly right).
    Every option is word for word: no grammar fixes, no rephrasing, no punctuation. Auto fixes nothing at all —
    it only writes Hindi in English letters; Hinglish and English may also fix misheard words and brand names."""
    out, changes = list(lines), []
    mode = s["output"]
    if mode == "auto":
        task = ("Your ONLY job: lines written in Devanagari (Hindi letters) must be rewritten in English letters — Hindi words sound "
                "for sound, English words as the English word. "
                "Lines already in English letters must come back EXACTLY unchanged, character for character, except removing punctuation.")
    else:
        task = ("Fix ONLY words the speech-to-text clearly misheard (a different word that sounds alike) and the spelling of names, "
                "brand and product terms (e.g. AiSensy, funnel, upsell, CRM, and any name in the context). Everything else stays exactly as spoken.")
    for b in range(0, len(lines), FIX_BATCH):
        part = {str(i): lines[i] for i in range(b, min(len(lines), b + FIX_BATCH))}
        prompt = f"""You are the transcript checker for the team's videos. Below is a machine transcript (speech-to-text), one numbered
line per caption.

{VERBATIM}

- {task}
- {OUT_HOW[mode]}
{"- " + SCRIPT_NOTE if mode != "english" else "- English words the speech model wrote in Hindi letters go back to the normal English word (वेबिनार → webinar)."}{chr(10) + "- THESE LINES STILL CONTAIN DEVANAGARI: write every Hindi word in English letters" + (" (or plain English for the English option)" if mode == "english" else "") + ". No Devanagari characters may remain." if strict else ""}

Brand and product names (only to spell them right — do not change the speaker's words to sound more on-brand):
{brand_context()[:1200]}

Context about this video from the team (trust it for names and terms):
{s['context'] or '(none given)'}

Reply with JSON only: {{"lines": {{"<number>": "<line>", ... every number below, exactly once}},
"changes": ["<heard> → <written>", ... up to 12 notable fixes, or none]}}

{json.dumps(part, ensure_ascii=False)}"""
        try:
            got = cli_ai.chat_json(prompt)   # the run's own AI (only the one picked)
            fixed = got.get("lines") if isinstance(got, dict) else None
            if not isinstance(fixed, dict) or set(fixed) != set(part):
                raise ValueError("lines didn't come back one for one")
            kept = 0
            for k, v in fixed.items():
                v = " ".join(str(v).split())
                if not v:
                    continue
                orig = lines[int(k)]
                # guard the hard rule: a line already in English letters may only change a word or two — never be rewritten
                if not DEVANAGARI.search(orig) and mode in ("auto", "hinglish") and _same_words(orig, v) < (0.999 if mode == "auto" else 0.7):
                    kept += 1
                    continue
                out[int(k)] = v
            if kept:
                log(f"kept the speaker's own words on {kept} line{'s' if kept != 1 else ''} Claude tried to reword")
            if mode != "auto":
                changes += [str(c)[:120] for c in (got.get("changes") or []) if str(c).strip()][:12]
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ Claude couldn't check lines {b + 1}–{b + len(part)} ({str(e)[:120]}) — kept the original words there")
        log(f"checked {min(len(lines), b + FIX_BATCH)} of {len(lines)} lines")
    return out, changes


VERIFY_BATCH = 80
VERIFY_RULES = {
    "auto": ("- Any Hindi or Urdu letters left → the same words in English letters (Hindi sound for sound, English words as English).\n"
             "- An English word spelled the Hindi way (\"webinaar\", \"bijness\") → its normal English spelling.\n"
             "- A brand, product or person's name spelled wrong → the right spelling.\n"
             "- Nothing else: Auto keeps every word exactly as said."),
    "hinglish": ("- Any Hindi or Urdu letters left → Hindi words in English letters as people type on WhatsApp, English words as English.\n"
                 "- An English word spelled the Hindi way (\"webinaar\", \"bijness\") → its normal English spelling.\n"
                 "- A word the speech-to-text clearly misheard (sounds alike, makes no sense here) → the word that was said.\n"
                 "- A brand, product or person's name spelled wrong → the right spelling.\n"
                 "- Never translate Hindi into English and never translate English into Hindi."),
    "english": ("- Any Hindi words — in Hindi letters or in English letters (\"main aapko batata hoon\") → translated into plain English, "
                "word for word as closely as possible, keeping the speaker's order and tone.\n"
                "- A word the speech-to-text clearly misheard (sounds alike, makes no sense here) → the word that was said.\n"
                "- A brand, product or person's name spelled wrong → the right spelling.\n"
                "- English the speaker said stays exactly as said — no grammar fixes."),
}


def verify_lines(lines: list[str], s: dict, log) -> tuple[list[str], list[str], int]:
    """The last check before the captions are shown: Claude reads the finished transcript against the option that was
    chosen (Auto / Hinglish / English) and fixes only the lines that break it — a selection that didn't work (Hindi left
    in Hindi letters, Hindi left untranslated in English), misheard words, misspelled names. Same number of lines, so
    every timing stays exact."""
    mode, out, notes, fixed = s["output"], list(lines), [], 0
    label = {"auto": "Auto · exact words in the language spoken", "hinglish": "Hinglish", "english": "English"}[mode]
    for b in range(0, len(lines), VERIFY_BATCH):
        part = {str(i): out[i] for i in range(b, min(len(lines), b + VERIFY_BATCH))}
        prompt = f"""You are the final checker of a video transcript before its captions are shown to the team.
The team chose: {label}.
{OUT_HOW[mode]}

{VERBATIM}

Go through every line and find ONLY the lines that are wrong for this choice:
{VERIFY_RULES[mode]}
- Any punctuation left → remove it.
Lines that are already right must NOT be listed. Do not reword, polish or "improve" anything.

Brand and product names (for spelling only):
{brand_context()[:1000]}

Context from the team (trust it for names and terms):
{s['context'] or '(none given)'}

Reply with JSON only: {{"fixes": [{{"n": "<line number>", "line": "<the corrected line>", "why": "<a few words>"}}, ...]}}
— an empty list if every line is right.

{json.dumps(part, ensure_ascii=False)}"""
        try:
            got = cli_ai.chat_json(prompt)   # the run's own AI (only the one picked)
            for fx in (got.get("fixes") if isinstance(got, dict) else None) or []:
                k, v = str(fx.get("n", "")).strip(), " ".join(str(fx.get("line") or "").split())
                if k not in part or not v or v == part[k]:
                    continue
                orig = part[k]
                if mode in ("auto", "hinglish") and not DEVANAGARI.search(orig) and _same_words(orig, v) < 0.5:
                    continue                           # the word-for-word rule wins: never rewrite a whole line
                out[int(k)] = no_punct(v) if not DEVANAGARI.search(v) else v
                fixed += 1
                why = str(fx.get("why") or "").strip()
                notes.append(f"{orig[:50]} → {out[int(k)][:50]}" + (f" ({why[:40]})" if why else ""))
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ Claude couldn't verify lines {b + 1}–{b + len(part)} ({str(e)[:120]}) — kept them as they were")
        log(f"verified {min(len(lines), b + VERIFY_BATCH)} of {len(lines)} lines")
    return out, notes, fixed


# ---------------------------------------------------------------- captions

def wrap2(text: str, width: int = 42) -> str:
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    mid, best = len(text) // 2, None
    for i, ch in enumerate(text):
        if ch == " " and (best is None or abs(i - mid) < abs(best - mid)):
            best = i
    return text if best is None else text[:best] + "\n" + text[best + 1:]


def _norm(w: str) -> str:
    return re.sub(r"[^\w]", "", w.lower())


def timed_words(seg: dict) -> list[tuple[float, float, str]]:
    """When each word of a (checked) line is spoken. With the speech model's word timings, Claude's words are matched
    to the heard words by spelling (difflib): unchanged words keep their exact time, a corrected or merged word
    ("ai sensy" → "AiSensy") spans the words it replaced, an added word borrows its neighbour's time.
    Without word timings the line's time is shared out by word length."""
    import difflib
    fw = seg["text"].split()
    if not fw:
        return []
    ow = [w for w in (seg.get("words") or []) if len(w) >= 2]
    if ow and len(ow) == len(fw) and any(DEVANAGARI.search(str(w[2])) for w in ow if len(w) > 2):
        # the line was heard in Hindi letters and written in English letters word for word: same words, same times
        return [(w[0], max(w[1], w[0] + 0.05), t) for w, t in zip(ow, fw)]
    if ow:
        heard = [_norm(w[2]) if len(w) > 2 else "" for w in ow]
        times: list = [None] * len(fw)
        sm = difflib.SequenceMatcher(None, heard, [_norm(w) for w in fw], autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for k in range(j2 - j1):
                    times[j1 + k] = (ow[i1 + k][0], ow[i1 + k][1])
            elif op == "replace":
                a, b = ow[i1][0], ow[i2 - 1][1]
                n = j2 - j1
                for k in range(n):        # share the replaced span between the new words
                    times[j1 + k] = (a + (b - a) * k / n, a + (b - a) * (k + 1) / n)
        for j in range(len(fw)):          # words Claude added: stick to the word before (or after)
            if times[j] is None:
                prev = next((times[k] for k in range(j - 1, -1, -1) if times[k]), None)
                nxt = next((times[k] for k in range(j + 1, len(fw)) if times[k]), None)
                t = prev[1] if prev else (nxt[0] if nxt else seg["start"])
                times[j] = (t, t + 0.05)
        return [(a, max(b, a + 0.05), w) for (a, b), w in zip(times, fw)]
    out, total = [], sum(len(w) + 1 for w in fw)
    t, dur = seg["start"], max(0.2, seg["end"] - seg["start"])
    for w in fw:
        d = dur * (len(w) + 1) / total
        out.append((t, t + d, w)); t += d
    return out


def chunk_words(tw, max_chars: int, max_words: int, max_secs: float) -> list[dict]:
    """Group timed words into captions: break at sentence ends, at commas once the line is long enough, at pauses,
    and at the size limits — never leaving a single word on its own at the end."""
    cues, cur = [], []

    def flush():
        if cur:
            cues.append({"start": cur[0][0], "end": cur[-1][1], "words": list(cur)})
            cur.clear()
    for a, b, w in tw:
        if cur:
            text = " ".join(x[2] for x in cur) + " " + w
            if len(text) > max_chars or len(cur) >= max_words or b - cur[0][0] > max_secs or a - cur[-1][1] > 0.7:
                flush()
        cur.append((a, b, w))
        line = " ".join(x[2] for x in cur)
        if (re.search(r"[.!?…]$", w) and len(cur) >= 2) or (re.search(r"[,;:]$", w) and len(line) >= max_chars * 0.55):
            flush()
    flush()
    if len(cues) > 1 and len(cues[-1]["words"]) == 1:       # no lonely last word
        prev, last = cues[-2], cues[-1]
        if len(" ".join(x[2] for x in prev["words"] + last["words"])) <= max_chars + 8:
            prev["words"] += last["words"]; prev["end"] = last["end"]; cues.pop()
    return [{"start": c["start"], "end": c["end"], "text": " ".join(x[2] for x in c["words"]),
             "w": [[round(a, 3), round(b, 3), w] for a, b, w in c["words"]]} for c in cues]


PUNCT = re.compile(r"(?<!\d)[.:,](?!\d)|[!?;\"“”‘’'`…¿¡()\[\]{}«»|*~^]|[—–-](?=\s|$)|(?<=\s)[—–-]")


def no_punct(text: str) -> str:
    """No punctuation in anything we hand out (house rule). Digit separators stay (8:30, 2.5, 1,000)."""
    t = PUNCT.sub("", text)
    t = re.sub(r"(?<=\w)[—–-](?=\w)", " ", t)          # five-day → five day
    return "\n".join(" ".join(l.split()) for l in t.split("\n")).strip()


def build_cues(segs: list[dict], style: str) -> list[dict]:
    cues = []
    for s in segs:
        tw = timed_words(s)
        if style == "reels":
            cues += chunk_words(tw, 24, 4, 2.5)            # 2–4 punchy words on screen at a time
        else:
            cues += [{**c, "text": wrap2(c["text"])} for c in chunk_words(tw, 84, 16, 6.0)]   # up to two 42-char lines
    for c in cues:                                     # punctuation helped find the breaks; now it goes (house rule)
        c["text"] = no_punct(c["text"])
        c["w"] = [[a, b, no_punct(w)] for a, b, w in c.get("w", []) if no_punct(w)]
    cues = sorted((c for c in cues if c["text"].strip()), key=lambda c: c["start"])
    for i, c in enumerate(cues):                       # readable timing: linger a moment, at least ~0.7 s, never overlap
        nxt = cues[i + 1]["start"] if i + 1 < len(cues) else c["end"] + 2.0
        room = max(c["end"], nxt - 0.04)
        c["end"] = min(room, max(c["end"] + 0.15, c["start"] + 0.7))
        c["start"], c["end"] = round(c["start"], 3), round(max(c["end"], c["start"] + 0.05), 3)
    return cues


def ts(t: float, sep: str = ",") -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues) -> str:
    return "\n".join(f"{i}\n{ts(c['start'])} --> {ts(c['end'])}\n{c['text']}\n" for i, c in enumerate(cues, 1))


def to_vtt(cues) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{ts(c['start'], '.')} --> {ts(c['end'], '.')}\n{c['text']}\n" for c in cues)


def to_text(segs) -> str:
    """Readable paragraphs: a new paragraph after a pause of 1.5 s or more."""
    paras, cur, last = [], [], None
    for s in segs:
        if last is not None and s["start"] - last > 1.5 and cur:
            paras.append(" ".join(cur)); cur = []
        cur.append(s["text"]); last = s["end"]
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(no_punct(" ".join(p.split())) for p in paras).strip() + "\n"


# ---------------------------------------------------------------- the whole job (called by the local runner)

def transcribe(body: dict, log, set_step, server: str, captic_file: Path | None = None) -> dict:
    s = norm_settings(body.get("settings"))
    work = Path(tempfile.mkdtemp(prefix="studio_captions_"))
    try:
        set_step(0)
        name = str(body.get("name") or "video.mp4")[:180]
        src = work / ("source" + (Path(name).suffix.lower() or ".mp4"))
        if body.get("file"):                       # local test
            shutil.copy(body["file"], src)
        elif body.get("blobs"):
            log(f"getting the upload ({len(body['blobs'])} piece{'s' if len(body['blobs']) > 1 else ''})")
            fetch_upload(list(body["blobs"]), str(body.get("repo") or ""), src, log)
        elif body.get("drive"):
            pass
        else:
            raise TranscribeError("Add a video: upload it or paste a Google Drive link.")
        audio = work / "speech.mp3"
        if body.get("drive") and not body.get("file"):
            try:
                name = drive_audio(str(body["drive"]), audio, log)
                src = audio                       # the video itself is never downloaded
            except TranscribeError as e:
                if not str(e).startswith("stream:"):
                    raise
                log("streaming the sound didn't work — downloading the whole video instead")
                name = fetch_drive(str(body["drive"]), src, log)
                extract_audio(src, audio)
        else:
            extract_audio(src, audio)
        total = duration_of(audio)
        log(f"{fmt_dur(total)} of sound")

        set_step(1)
        r = None
        if captic_file:
            segs, lang = parse_captic(captic_file)
        elif s["engine"] == "claude":
            r = local_transcribe(audio, total, s, log)
            segs, lang = r["segments"], r["language"]
        else:
            link = public_audio_link(audio, total, work, log) if cli_ai.captic_remote() else ""
            r = captic_transcribe(audio, src, work, server, log, link)
            segs, lang = r["segments"], r["language"]
        if not segs:
            raise TranscribeError("No speech was heard in this file.")

        set_step(2)
        label = {"auto": "Auto · exact words", "hinglish": "Hinglish", "english": "English"}[s["output"]]
        raw = [x["text"] for x in segs]
        if s["output"] == "auto" and not any(DEVANAGARI.search(t) for t in raw):
            log(f"Auto · exact words: kept every word as spoken ({lang or 'language detected'}) — no corrections")
            fixed, changes = list(raw), []
        else:
            log(f"Claude is checking {len(segs)} lines word for word ({label})")
            fixed, changes = fix_lines(raw, s, log)
        left = [i for i, t in enumerate(fixed) if DEVANAGARI.search(t)]
        if left:   # English or Hinglish only: one stricter pass for lines still in Hindi letters
            log(f"{len(left)} line{'s' if len(left) != 1 else ''} still had Hindi letters — asking Claude again")
            again, more = fix_lines([fixed[i] for i in left], s, log, strict=True)
            for i, t in zip(left, again):
                fixed[i] = t
            changes += more
        n_fixed = sum(1 for a, b in zip(segs, fixed) if a["text"] != b)
        log(f"✓ Claude fixed {n_fixed} line{'s' if n_fixed != 1 else ''}" + (f" — e.g. {changes[0]}" if changes else ""))

        set_step(3)
        verified = None
        if s["verify"]:
            log(f"Claude is verifying all {len(fixed)} lines against “{label}” before showing the captions")
            fixed2, notes, n_ver = verify_lines(fixed, s, log)
            still = [i for i, t in enumerate(fixed2) if DEVANAGARI.search(t)]
            if still:   # verification found Hindi letters it couldn't clear: one strict conversion pass
                again, _ = fix_lines([fixed2[i] for i in still], s, log, strict=True)
                for i, t in zip(still, again):
                    if t != fixed2[i]:
                        fixed2[i] = t; n_ver += 1
            fixed = fixed2
            verified = {"lines": len(fixed), "fixed": n_ver, "reheard": int(r.get("reheard") or 0) if r else 0, "notes": notes[:20]}
            log(f"✓ verified by Claude — {n_ver} more line{'s' if n_ver != 1 else ''} fixed" if n_ver else "✓ verified by Claude — every line is right for " + label)
            changes += notes
            n_fixed = sum(1 for a, b in zip(segs, fixed) if a["text"] != b)
        segs = [{**x, "text": t} for x, t in zip(segs, fixed)]   # keeps each line's word timings for the captions

        set_step(4)
        cues = build_cues(segs, s["style"])
        text = to_text(segs)
        stem = Path(name).stem
        return {"name": name, "stem": stem, "duration": round(total, 2), "language": lang, "output": s["output"], "engine": s["engine"],
                "style": s["style"], "text": text, "srt": to_srt(cues), "vtt": to_vtt(cues), "cues": len(cues),
                "cue_data": [{"a": c["start"], "b": c["end"], "w": c.get("w") or []} for c in cues],
                "words": len(text.split()), "fixed": n_fixed, "changes": changes[:30], "verified": verified}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--captic-json", help="use this Captik result instead of calling Captik (testing)")
    ap.add_argument("--settings", default="")
    ap.add_argument("--out-dir", default="/tmp/captions")
    a = ap.parse_args()
    r = transcribe({"file": a.file, "name": Path(a.file).name, "settings": a.settings}, print, lambda i: None,
                   cli_ai.captic_server() or "captic", Path(a.captic_json) if a.captic_json else None)
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True)
    for ext in ("srt", "vtt"):
        (out / f"{r['stem']}.{ext}").write_text(r[ext], encoding="utf-8")
    (out / f"{r['stem']}.txt").write_text(r["text"], encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k not in ("srt", "vtt", "text")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
