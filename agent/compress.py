"""Cloud video compressor — HandBrake-style compression with FFmpeg, run on GitHub's cloud machines.

Nothing is encoded on the user's computer. The dashboard starts the `compress.yml` workflow with:
  source    Google Drive link(s) to video files or to a folder of videos (one per line)
  output    optional Drive folder link for the results (default: a "Compressed" folder next to the source)
  settings  JSON: {mode: size|quality, target, unit: MB|GB|%, resolution, fps, codec, quality, audio_kbps, speed}
  progress_channel  private ntfy.sh topic for live progress

Per file: Drive download → ffprobe → bitrate plan → FFmpeg (two-pass for target size) → resumable upload to Drive
→ temp files deleted.

Speed: long videos are cut into parts (~25 min each, up to 12) that encode at the same time on separate cloud
machines, then `--merge` joins them (stream copy, no re-encode) with the audio track, which part 0 encodes once
for the whole video. Parts travel through a temporary Drive folder (private), deleted after the join.
Jobs: `--list` plans units "video.part.parts" → `--unit` per machine → `--merge`.

File names and links only go to the private progress channel, never to the public GitHub log.

Uploads (no Drive needed): the dashboard sends a video from the person's device to this repository's private-ish
git object store in 40 MB pieces ("git blobs", reachable only by their random ids, never listed), and passes
`ghup:<base64 JSON {n: name, s: size, c: [blob ids]}>` as a source line. The cloud machine joins the pieces,
compresses, and stores the result the same way; the dashboard's Download button puts it back together.

Local test (no Drive):  python -m agent.compress --file in.mp4 --out-dir /tmp/out --settings '{"mode":"size","target":20,"unit":"MB"}'
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .progress import Relay

AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".opus", ".flac", ".wma"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm", ".wmv", ".flv", ".mts", ".m2ts", ".ts", ".3gp", ".mpg", ".mpeg"}
FOLDER_MIME = "application/vnd.google-apps.folder"
CHUNK = 64 * 1024 * 1024
JOB_T0 = time.time()
LIMIT_S = 5.75 * 3600  # GitHub stops a cloud job at 6 hours

# ---------------------------------------------------------------- settings

DEFAULTS = {"mode": "quality", "target": 0, "unit": "MB", "resolution": "original", "fps": "original",
            "codec": "h264", "quality": 60, "audio_kbps": 128, "speed": "medium"}
SPEED = {  # encoder presets: faster = bigger/lower quality per bit, slower = better but takes longer
    "h264": {"fastest": "veryfast", "fast": "faster", "medium": "medium", "slow": "slow"},
    "h265": {"fastest": "superfast", "fast": "veryfast", "medium": "fast", "slow": "medium"},
    "av1": {"fastest": "12", "fast": "10", "medium": "8", "slow": "6"},
}
ENC = {"h264": "libx264", "h265": "libx265", "av1": "libsvtav1"}
AISENSY_MB = 15        # AiSensy / WhatsApp video limit is 16 MB; we stay under 15
AISENSY_FIT = 0.93     # aim a little lower so the file always lands under 15 MB
HEIGHTS = {"2160": 2160, "1440": 1440, "1080": 1080, "720": 720, "480": 480}


class CompressError(RuntimeError):
    pass


def norm_settings(raw) -> dict:
    s = dict(DEFAULTS)
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raise CompressError("The compression settings aren't valid JSON.")
    if isinstance(raw, dict):
        s.update({k: v for k, v in raw.items() if v not in (None, "")})
    s["codec"] = s["codec"] if s["codec"] in ENC else "h264"
    s["speed"] = s["speed"] if s["speed"] in SPEED["h264"] else "medium"
    s["mode"] = "size" if s["mode"] == "size" else "quality"
    s["unit"] = s["unit"] if s["unit"] in ("MB", "GB", "%") else "MB"
    s["quality"] = max(0, min(100, int(float(s["quality"]))))
    s["audio_kbps"] = max(32, min(320, int(float(s["audio_kbps"]))))
    s["target"] = max(0.0, float(s["target"] or 0))
    s["resolution"] = str(s["resolution"]).replace("p", "")
    s["fps"] = str(s["fps"])
    s["hw"] = "apple" if s.get("hw") == "apple" else "cpu"
    s["profile"] = "aisensy" if s.get("profile") == "aisensy" else ""
    s["public"] = s.get("public") is True      # set only by the public compressor gateway
    if s["profile"]:      # AiSensy / WhatsApp: H.264 + AAC MP4, never over 15 MB, best picture that fits
        s.update(mode="size", target=AISENSY_MB, unit="MB", codec="h264", speed="slow", hw="cpu", resolution="auto", fps="original",
                 audio_kbps=min(s["audio_kbps"], 96))
    return s


def crf_for(codec: str, quality: int) -> int:
    """quality 0–100 (higher = better). x264 18–30, x265 +4 (same look at a lower rate), SVT-AV1 24–42."""
    if codec == "av1":
        return round(42 - quality * 0.18)
    base = 30 - quality * 0.12
    return round(base + (4 if codec == "h265" else 0))


# ---------------------------------------------------------------- probe & plan

def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise CompressError("This file isn't a video FFmpeg can read.")
    j = json.loads(r.stdout or "{}")
    v = next((x for x in j.get("streams", []) if x.get("codec_type") == "video" and not (x.get("disposition") or {}).get("attached_pic")), None)
    a = next((x for x in j.get("streams", []) if x.get("codec_type") == "audio"), None)
    if not v:
        raise CompressError("No video track found in this file.")
    fmt = j.get("format", {})
    dur = float(fmt.get("duration") or v.get("duration") or 0)
    if dur <= 0:
        raise CompressError("Couldn't read the video's length.")
    num, _, den = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "25/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 25.0
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = abs(int(float(sd["rotation"])))
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    if rot in (90, 270):
        w, h = h, w
    size = int(fmt.get("size") or path.stat().st_size)
    return {"duration": dur, "width": w, "height": h, "fps": round(fps, 3), "size": size,
            "vcodec": v.get("codec_name"), "acodec": a.get("codec_name") if a else None,
            "abr": int(a.get("bit_rate") or 0) // 1000 if a else 0,
            "bitrate": int(fmt.get("bit_rate") or 0) // 1000, "has_audio": bool(a)}


def plan(info: dict, s: dict) -> dict:
    """Work out resolution, frame rate and bitrate/CRF for one file."""
    out_h = info["height"]
    if s["resolution"] in HEIGHTS:
        out_h = min(info["height"], HEIGHTS[s["resolution"]])  # never upscale
    out_w = round(info["width"] * out_h / info["height"] / 2) * 2 if info["height"] else info["width"]
    out_h -= out_h % 2
    out_fps = info["fps"]
    if s["fps"] not in ("original", "0") and float(s["fps"]) < info["fps"] - 0.01:
        out_fps = float(s["fps"])  # never invent frames
    audio = min(s["audio_kbps"], info["abr"] or s["audio_kbps"]) if info["has_audio"] else 0
    audio = max(audio, 48) if info["has_audio"] else 0
    p = {"width": out_w, "height": out_h, "fps": out_fps, "audio_kbps": audio, "codec": s["codec"], "hw": s.get("hw", "cpu"), "quality_raw": s["quality"],
         "preset": SPEED[s["codec"]][s["speed"]], "mode": s["mode"], "notes": []}
    dur = info["duration"]
    if s.get("profile") == "aisensy":
        return plan_aisensy(info, s, p, out_fps)
    if s["mode"] == "size":
        if s["unit"] == "%":
            target = info["size"] * s["target"] / 100
        else:
            target = s["target"] * (1024 ** 3 if s["unit"] == "GB" else 1024 ** 2)
        if target <= 0:
            raise CompressError("Set a target size above zero.")
        p["target_bytes"] = int(target)
        if target >= info["size"] * 0.97:
            p["skip"] = True
            p["notes"].append("Already under the target size — kept as it is.")
            return p
        # container overhead allowance: ~1.5% + 1 MB of MP4 headers/index
        usable_bits = max(target * 0.985 - 1024 * 1024, target * 0.9) * 8
        total_kbps = usable_bits / dur / 1000
        vkbps = total_kbps - audio
        if vkbps < 120:
            if audio > 64:
                audio = 64
                p["audio_kbps"] = 64
                vkbps = total_kbps - audio
                p["notes"].append("Audio lowered to 64 kbps to fit the size.")
        if vkbps < 60:
            raise CompressError(f"{fmt_size(target)} is too small for a {fmt_dur(dur)} video. Pick a bigger target "
                                f"(at least {fmt_size(dur * (60 + audio) * 125 / 0.985 + 1048576)}).")
        p["video_kbps"] = int(vkbps)
        bpp = vkbps * 1000 / max(1, out_w * out_h * out_fps)
        floor = {"h264": 0.035, "h265": 0.022, "av1": 0.018}[s["codec"]]
        if bpp < floor and s["resolution"] == "original" and out_h > 720:
            p["notes"].append(f"Low bitrate for {out_h}p — fine for screen recordings and webinars; for camera-heavy video, 720p would look sharper at this size.")
        p["est_bytes"] = int(target)
    else:
        crf = crf_for(s["codec"], s["quality"])
        p["crf"] = crf
        # rough estimate: each +6 CRF halves the bitrate (labelled as an estimate in the dashboard)
        ref = {"h264": 18, "h265": 22, "av1": 24}[s["codec"]]
        bpp = 0.09 * 2 ** ((ref - crf) / 6)
        est_v = min(out_w * out_h * out_fps * bpp / 1000, max(info["bitrate"] - info["abr"], 200))
        p["est_bytes"] = int((est_v + audio) * 1000 / 8 * dur * 1.01)
    return p


def plan_aisensy(info: dict, s: dict, p: dict, out_fps: float) -> dict:
    """Best picture under 15 MB: pick the frame size and frame rate that give the bitrate enough room to look sharp."""
    limit = AISENSY_MB * 1024 ** 2
    dur = max(info["duration"], 0.5)
    p["target_bytes"] = limit
    compatible = info.get("vcodec") == "h264" and info.get("acodec") in ("aac", None, "") and info["height"] <= 1080
    if info["size"] <= limit and compatible:
        p["skip"] = True
        p["notes"].append("Already under 15 MB and WhatsApp-ready — kept as it is.")
        return p
    usable = (limit * AISENSY_FIT - 300 * 1024) * 8 / dur / 1000        # kbps for video + audio
    audio = 0
    if info["has_audio"]:
        audio = 96 if usable > 900 else 64 if usable > 350 else 48 if usable > 160 else 32
    p["audio_kbps"] = audio
    vk = usable - audio
    src_vk = max(info["bitrate"] - (info["abr"] or 0), 0)
    if src_vk:
        vk = min(vk, src_vk * 1.05)            # never spend more than the original had
    if vk < 40:
        mins = limit * AISENSY_FIT * 8 / 1000 / (40 + 32) / 60
        raise CompressError(f"This video is {fmt_dur(dur)} long — too long to fit in 15 MB for AiSensy. "
                            f"The most that fits is about {mins:.0f} minutes; trim or split it first.")
    fps = min(out_fps, 30.0)
    if vk < 300:
        fps = min(fps, 24.0)
    # largest frame (by height) that keeps ≥ 0.045 bits per pixel — sharp text and faces with two-pass x264 slow
    out_h = 240
    for h in (1080, 720, 540, 480, 360, 240):
        if h > info["height"]:
            continue
        w = info["width"] * h / max(info["height"], 1)
        if vk * 1000 / (w * h * fps) >= 0.045:
            out_h = h
            break
    out_h = min(out_h, info["height"]) - min(out_h, info["height"]) % 2
    p.update(height=out_h, width=round(info["width"] * out_h / max(info["height"], 1) / 2) * 2, fps=fps, video_kbps=int(vk),
             mode="size", codec="h264", preset="slow", est_bytes=int((vk + audio) * 1000 / 8 * dur))
    p["notes"].append(f"AiSensy: {out_h}p, {fps:g} fps, {int(vk)} kbps video — sized to stay under 15 MB.")
    return p


def ffmpeg_cmds(src: Path, dst: Path, info: dict, p: dict, passlog: Path, seg: dict | None = None) -> list[list[str]]:
    """seg = {"start": seconds, "frames": n} encodes only that part, video only, constant frame rate (for joining)."""
    vf = []
    if p["height"] != info["height"] or p["width"] != info["width"]:
        vf.append(f"scale={p['width']}:{p['height']}:flags=lanczos")
    if seg or abs(p["fps"] - info["fps"]) > 0.01:
        vf.append(f"fps={p['fps']:g}")
    vf.append("format=yuv420p")
    pre = ["-ss", f"{seg['start']:.3f}"] if seg else []
    base = ["ffmpeg", "-hide_banner", "-nostdin", "-y", *pre, "-i", str(src), "-map", "0:v:0", *([] if seg else ["-map", "0:a:0?"]),
            "-vf", ",".join(vf), "-map_metadata", "0", "-progress", "pipe:1", "-nostats", "-loglevel", "error",
            *(["-frames:v", str(seg["frames"])] if seg else [])]
    codec, enc = p["codec"], ENC[p["codec"]]
    gop = max(24, int(round(p["fps"] * 10)))
    audio = ["-c:a", "aac", "-b:a", f"{p['audio_kbps']}k", "-ac", "2"] if p["audio_kbps"] and not seg else ["-an"]
    tail = ["-movflags", "+faststart"]
    if codec == "h265":
        tail += ["-tag:v", "hvc1"]  # plays on Apple devices
    hw = p.get("hw") == "apple" and codec in ("h264", "h265") and has_encoder(f"{'h264' if codec == 'h264' else 'hevc'}_videotoolbox")
    if hw:
        # Apple-chip encoder (what HandBrake uses on a Mac): one fast pass; a bit bigger than x264 at the same look
        venc = ["-c:v", "h264_videotoolbox" if codec == "h264" else "hevc_videotoolbox", "-allow_sw", "1", "-g", str(gop)]
        if codec == "h264":
            venc += ["-profile:v", "high"]
        if p["mode"] == "quality":
            q = ["-q:v", str(max(30, min(85, round(35 + p["quality_raw"] * 0.5))))]
        else:
            kb = p["video_kbps"]
            q = ["-b:v", f"{kb}k", "-maxrate", f"{int(kb * 1.5)}k", "-bufsize", f"{int(kb * 3)}k"]
        return [base + venc + q + audio + tail + [str(dst)]]
    v = ["-c:v", enc, "-preset", p["preset"], "-g", str(gop)]
    if codec == "h264":
        v += ["-profile:v", "high"]
    if p["mode"] == "quality":
        q = ["-crf", str(p["crf"])]
        if codec == "h265":
            v += ["-x265-params", "log-level=error"]
        return [base + v + q + audio + tail + [str(dst)]]
    kb = p["video_kbps"]
    rate = ["-b:v", f"{kb}k", "-maxrate", f"{int(kb * 2)}k", "-bufsize", f"{int(kb * 4)}k"]
    if codec == "h264":
        return [base + v + rate + ["-pass", "1", "-passlogfile", str(passlog), "-an", "-f", "null", "-"],
                base + v + rate + ["-pass", "2", "-passlogfile", str(passlog)] + audio + tail + [str(dst)]]
    if codec == "h265":
        x = f"log-level=error:stats={passlog}.x265"
        return [base + v + rate + ["-x265-params", x + ":pass=1", "-an", "-f", "null", "-"],
                base + v + rate + ["-x265-params", x + ":pass=2"] + audio + tail + [str(dst)]]
    # SVT-AV1: single-pass VBR at the target bitrate
    return [base + ["-c:v", enc, "-preset", p["preset"], "-g", str(gop), "-svtav1-params", "rc=1", "-b:v", f"{kb}k"] + audio + tail + [str(dst)]]


def run_ffmpeg(cmds, duration: float, on_progress, should_stop=lambda: False):
    """Run each pass and report (pass_index, fraction, fps, speed). FFmpeg is always stopped if anything goes wrong."""
    import tempfile
    n = len(cmds)
    weights = [0.35, 0.65] if n == 2 else [1.0]
    for i, cmd in enumerate(cmds):
        errf = tempfile.TemporaryFile(mode="w+")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf, text=True)
        cur, last = {}, 0.0
        try:
            for line in proc.stdout:
                k, _, v = line.strip().partition("=")
                cur[k] = v
                if k == "progress":
                    raw = cur.get("out_time_us") or cur.get("out_time_ms") or "0"
                    t = int(raw) / 1e6 if raw.lstrip("-").isdigit() else 0.0
                    frac = max(0.0, min(1.0, t / duration)) if duration else 0
                    done = sum(weights[:i]) + weights[i] * frac
                    now = time.time()
                    if now - last > 2 or v == "end":
                        last = now
                        sp = (cur.get("speed") or "").rstrip("x").strip()
                        fp = cur.get("fps") or "0"
                        on_progress(i, n, done, float(fp) if re.match(r"^[\d.]+$", fp) else 0.0, float(sp) if re.match(r"^[\d.]+$", sp) else 0.0)
                if should_stop():
                    raise CompressError("Stopped")
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        if proc.returncode != 0:
            errf.seek(0)
            err = errf.read()
            raise CompressError("FFmpeg failed: " + (err.strip().splitlines() or ["unknown error"])[-1][:300])
        errf.close()


# ---------------------------------------------------------------- helpers

def fmt_size(b: float) -> str:
    b = float(b)
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024 or unit == "GB":
            return f"{b:.0f} {unit}" if unit in ("B", "KB") else f"{b:.1f} {unit}" if unit == "MB" else f"{b:.2f} GB"
        b /= 1024
    return f"{b:.2f} GB"


def fmt_dur(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def work_dir() -> Path:
    cands = [Path(os.environ["STUDIO_WORK"])] if os.environ.get("STUDIO_WORK") else []
    cands += [Path("/mnt/studio"), Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "studio"]
    best, free = None, -1
    for c in cands:
        try:
            c.mkdir(parents=True, exist_ok=True)
            f = shutil.disk_usage(c).free
            if f > free:
                best, free = c, f
        except Exception:
            continue
    return best or Path("/tmp")


# ---------------------------------------------------------------- uploads: GitHub blob store (no Drive)

GH_PIECE = 40 * 1024 * 1024   # the GitHub API takes blobs up to 100 MB; 40 MB pieces keep each request quick


def _gh():
    tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo:
        raise CompressError("This cloud run can't reach the uploaded videos (no GitHub token).")
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    return f"{api}/repos/{repo}", {"Authorization": f"Bearer {tok}", "X-GitHub-Api-Version": "2022-11-28"}


def parse_upload(line: str) -> dict | None:
    """A `ghup:` source line from the dashboard → a file dict, or None for anything else."""
    line = line.strip()
    if not line.startswith("ghup:"):
        return None
    import base64
    raw = line[5:]
    try:
        d = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode())
        pieces = [c for c in d["c"] if re.fullmatch(r"[0-9a-f]{40}", c)]
    except Exception as e:
        raise CompressError("One uploaded video's details were damaged — upload it again.") from e
    if not pieces or len(pieces) != len(d["c"]):
        raise CompressError("One uploaded video's details were damaged — upload it again.")
    name = re.sub(r"[\\/\x00-\x1f]", "_", str(d.get("n") or "video.mp4"))[:180] or "video.mp4"
    return {"id": "up" + pieces[0][:12], "name": name, "size": int(d.get("s") or 0), "blobs": pieces, "upload": True}


def split_sources(source: str) -> tuple[list[dict], str]:
    """Uploaded videos (ghup: lines) and the remaining Drive links."""
    ups, rest = [], []
    for x in re.split(r"[\s,]+", source or ""):
        if not x.strip():
            continue
        u = parse_upload(x)
        (ups.append(u) if u else rest.append(x))
    return ups, "\n".join(rest)


def gh_download(f: dict, dest: Path, on_frac):
    import requests
    base, hdr = _gh()
    total = max(1, int(f.get("size") or 0))
    with open(dest, "wb") as fh:
        for sha in f["blobs"]:
            start = fh.tell()
            for k in range(5):
                try:
                    with requests.get(f"{base}/git/blobs/{sha}", headers={**hdr, "Accept": "application/vnd.github.raw+json"},
                                      stream=True, timeout=(15, 120)) as r:
                        if r.status_code == 404:
                            raise CompressError("A piece of the uploaded video is missing — upload it again.")
                        r.raise_for_status()
                        for chunk in r.iter_content(1024 * 1024):
                            fh.write(chunk)
                            on_frac(min(1.0, fh.tell() / total))
                    break
                except CompressError:
                    raise
                except Exception:
                    fh.seek(start)            # throw away the half piece and fetch it again
                    fh.truncate()
                    if k == 4:
                        raise CompressError("Couldn't download the uploaded video from GitHub — try again.")
                    time.sleep(3 * (k + 1))


def gh_store(path: Path, on_frac) -> list[str]:
    """Store a file as 40 MB blobs; returns their ids (the dashboard downloads and joins them)."""
    import base64
    import requests
    base, hdr = _gh()
    size, shas, sent = path.stat().st_size, [], 0
    with open(path, "rb") as fh:
        while True:
            piece = fh.read(GH_PIECE)
            if not piece:
                break
            body = {"content": base64.b64encode(piece).decode(), "encoding": "base64"}
            for k in range(5):
                try:
                    r = requests.post(f"{base}/git/blobs", json=body, headers={**hdr, "Accept": "application/vnd.github+json"}, timeout=(15, 300))
                    if r.status_code == 201:
                        shas.append(r.json()["sha"])
                        break
                    if r.status_code in (401, 403, 404):
                        raise CompressError(f"GitHub refused to store the result ({r.status_code}) — the workflow needs 'contents: write'.")
                except CompressError:
                    raise
                except Exception:
                    pass
                if k == 4:
                    raise CompressError("Couldn't save the compressed video to GitHub — try again.")
                time.sleep(5 * (k + 1))
            sent += len(piece)
            on_frac(sent / max(1, size))
    return shas


# ---------------------------------------------------------------- Drive

def _drive():
    from .drive import Drive
    return Drive()


def drive_id(link: str) -> str:
    link = link.strip()
    for pat in (r"/file/d/([A-Za-z0-9_-]{10,})", r"/folders/([A-Za-z0-9_-]{10,})", r"[?&]id=([A-Za-z0-9_-]{10,})", r"^([A-Za-z0-9_-]{20,})$"):
        m = re.search(pat, link)
        if m:
            return m.group(1)
    raise CompressError("Couldn't read a Google Drive file or folder link. Paste links like https://drive.google.com/file/d/… or …/drive/folders/…")


def list_sources(drive, source: str, audio: bool = False) -> list[dict]:
    """Every video the links point at, in a stable order (parallel jobs pick theirs by index).
    audio=True also accepts audio files (the caption transcriber)."""
    def media(name, mime):
        ext = Path(name).suffix.lower()
        return ext in VIDEO_EXT or mime.startswith("video/") or (audio and (ext in AUDIO_EXT or mime.startswith("audio/")))
    from googleapiclient.errors import HttpError
    links = [x for x in re.split(r"[\s,]+", source or "") if x.strip()]
    if not links:
        raise CompressError("Add at least one Google Drive link.")
    out, seen = [], set()
    for link in links:
        fid = drive_id(link)
        try:
            meta = drive.svc.files().get(fileId=fid, fields="id, name, mimeType, size, parents, videoMediaMetadata, thumbnailLink", supportsAllDrives=True).execute()
        except HttpError as e:
            raise CompressError("The cloud can't open one of the Drive links. Share it with the Google account that's "
                                "connected to the cloud (the Drive key), or check the link.") from e
        if meta["mimeType"] == FOLDER_MIME:
            items = [i for i in drive._list(fid) if i["mimeType"] != FOLDER_MIME]
            vids = [dict(i, parents=[fid], from_folder=True) for i in items if media(i["name"], i["mimeType"])]
            for v in vids:
                try:
                    extra = drive.svc.files().get(fileId=v["id"], fields="videoMediaMetadata, thumbnailLink", supportsAllDrives=True).execute()
                    v["videoMediaMetadata"] = extra.get("videoMediaMetadata")
                    v["thumbnailLink"] = extra.get("thumbnailLink", "")
                except Exception:
                    pass
            for v in sorted(vids, key=lambda x: x["name"].lower()):
                if v["id"] not in seen:
                    seen.add(v["id"]); out.append(v)
        elif media(meta["name"], meta["mimeType"]):
            if meta["id"] not in seen:
                seen.add(meta["id"]); out.append(meta)
        else:
            raise CompressError(f"One link isn't a video or a folder of videos ({meta['mimeType']}).")
    if not out:
        raise CompressError("No video files found in that folder.")
    if len(out) > 100:
        raise CompressError("That's more than 100 videos — split it into smaller folders.")
    return out


PART_SECS = 25 * 60   # aim for ~25-minute parts
MAX_PARTS = 12


def parts_for(f: dict) -> int:
    """How many machines one video gets. Short videos stay on one machine (joining has a small fixed cost)."""
    dur = float((f.get("videoMediaMetadata") or {}).get("durationMillis") or 0) / 1000
    if dur:
        return 1 if dur < 30 * 60 else max(2, min(MAX_PARTS, math.ceil(dur / PART_SECS)))
    size = int(f.get("size") or 0)  # Drive hasn't read the length yet: guess from size (~1.2 GB per part)
    return 1 if size < 1.5 * 1024 ** 3 else max(2, min(MAX_PARTS, math.ceil(size / (1.2 * 1024 ** 3))))


def parts_folder(drive, f: dict, out_link: str, key: str) -> str:
    return drive.ensure_folder(output_folder(drive, f, out_link), f".studio-parts-{key}-{f['id'][:8]}")


def find_in(drive, folder: str, name: str):
    for x in drive._list(folder):
        if x["name"] == name:
            return x
    return None


def download(drive, f: dict, dest: Path, on_frac):
    if f.get("blobs"):
        return gh_download(f, dest, on_frac)
    from googleapiclient.http import MediaIoBaseDownload
    import io
    req = drive.svc.files().get_media(fileId=f["id"], supportsAllDrives=True)
    with io.FileIO(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=CHUNK)
        done = False
        while not done:
            st, done = dl.next_chunk(num_retries=5)
            if st:
                on_frac(st.progress())


HOME_SUB = ""   # set when the output is the team's Drive folder: results go into this subfolder of it ("Compressed")


def output_folder(drive, f: dict, out_link: str) -> str:
    if out_link.strip():
        return drive.ensure_folder(drive_id(out_link), HOME_SUB) if HOME_SUB else drive_id(out_link)
    parent = (f.get("parents") or [None])[0]
    try:
        if parent:
            return drive.ensure_folder(parent, "Compressed")
    except Exception:
        pass
    return drive.ensure_folder("root", "Creator Studio Compressed")


def share_link(drive, file_id: str):
    """Every result: anyone with the link can view and download it (the Compressor is open to everyone)."""
    try:
        drive.svc.permissions().create(fileId=file_id, body={"type": "anyone", "role": "reader"}, supportsAllDrives=True).execute()
    except Exception:
        pass


def upload(drive, folder: str, path: Path, name: str, on_frac) -> dict:
    """Resumable upload. A dropped connection or a Google hiccup is retried (the upload picks up where it stopped),
    up to about 10 minutes, before the caller falls back to keeping the result for the Download button."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    req = drive.svc.files().create(body={"name": name, "parents": [folder]}, media_body=media,
                                   fields="id, webViewLink, size", supportsAllDrives=True)
    resp, fails = None, 0
    while resp is None:
        try:
            st, resp = req.next_chunk(num_retries=5)
            fails = 0
            if st:
                on_frac(st.progress())
        except HttpError as e:
            code = int(getattr(e.resp, "status", 0) or 0)
            if code < 500 and code not in (408, 429):
                raise                                    # permission / not found: retrying won't help
            fails += 1
            if fails > 8:
                raise
            time.sleep(min(90, 5 * 2 ** (fails - 1)))
        except Exception:   # network dropped (socket, httplib2, SSL): wait and resume the same upload
            fails += 1
            if fails > 8:
                raise
            time.sleep(min(90, 5 * 2 ** (fails - 1)))
    return resp


# ---------------------------------------------------------------- saving the result

def unique_name(drive, folder: str, name: str) -> str:
    """'x (compressed).mp4' → 'x (compressed 2).mp4' … when the folder already has a file with that name."""
    try:
        have = {x["name"] for x in drive._list(folder)}
    except Exception:
        return name
    if name not in have:
        return name
    stem, ext = os.path.splitext(name)
    base = re.sub(r"\)$", "", stem) if stem.endswith(")") else stem
    for n in range(2, 500):
        cand = (f"{base} {n}){ext}" if stem.endswith(")") else f"{stem} ({n}){ext}")
        if cand not in have:
            return cand
    return f"{stem} {int(time.time())}{ext}"


def _http_status(e) -> int:
    return int(getattr(getattr(e, "resp", None), "status", 0) or 0)


def friendly_drive_error(e) -> str:
    body = getattr(e, "content", b"") or b""
    st, txt = _http_status(e), str(e) + (body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body))
    if st == 403 and ("insufficientParentPermissions" in txt or "Insufficient permissions" in txt):
        return "The cloud's Google account can read that Drive folder but isn't allowed to add files to it."
    if st == 403 and "storageQuotaExceeded" in txt:
        return "The cloud's Google Drive is full."
    if st == 404:
        return "The Drive folder couldn't be found (deleted, or not shared with the cloud's Google account)."
    return txt[:200]


def deliver(drive, f: dict, out_link: str, path: Path, out_name: str, on_frac, settings: dict, relay: Relay, i: int) -> dict:
    """Save a finished video: the chosen / default Drive folder → if the cloud's account may not add files there,
    a 'Creator Studio Compressed' folder in its own Drive → if that fails too, keep it on GitHub for the dashboard's
    Download button. A finished compression is never thrown away, and names never clash."""
    tries = []
    own_folder = bool(out_link.strip()) and not HOME_SUB    # the person chose where results go: only there, never the main Drive
    try:
        tries.append(output_folder(drive, f, out_link))
    except Exception as e:
        relay.log(f"[{i + 1}] ⚠ {friendly_drive_error(e)}")
    if not own_folder:
        try:
            own = drive.ensure_folder("root", "Creator Studio Compressed")
            if own not in tries:
                tries.append(own)
        except Exception:
            pass
    for k, folder in enumerate(tries):
        try:
            name = unique_name(drive, folder, out_name)
            res = upload(drive, folder, path, name, on_frac)
            share_link(drive, res["id"])   # anyone with the link can view and download — whoever ran the compressor
            if k:
                relay.log(f"[{i + 1}] saved to “Creator Studio Compressed” in the cloud's Drive instead")
            elif name != out_name:
                relay.log(f"[{i + 1}] a file with that name was already there — saved as “{name}”", public=False)
            relay.log(f"[{i + 1}] uploaded to Drive")
            return {"link": res.get("webViewLink"), "dl": f"https://drive.google.com/uc?id={res['id']}&export=download",
                    "folder": folder, "gh": None, "name": name}
        except Exception as e:
            relay.log(f"[{i + 1}] ⚠ couldn't save to Drive: {friendly_drive_error(e)}")
    if own_folder:
        relay.log(f"[{i + 1}] couldn't add files to your “Save to” folder — share it with the team’s Google account as Editor. "
                  "Nothing was put in any other Drive; the result is kept here — use the Download button")
    else:
        relay.log(f"[{i + 1}] keeping the result here instead — use the Download button")
    return {"link": None, "dl": None, "folder": None, "gh": gh_store(path, on_frac), "name": out_name}


# ---------------------------------------------------------------- one file

def compress_one(i: int, f: dict, settings: dict, relay: Relay, out_link: str = "", drive=None, local_out: Path | None = None,
                 keep_dir: Path | None = None) -> dict:
    t0 = time.time()
    name = f["name"]
    work = work_dir() / f"job{i}"
    work.mkdir(parents=True, exist_ok=True)
    src = Path(f["local"]) if f.get("local") else work / ("src" + (Path(name).suffix.lower() or ".mp4"))
    dst = work / "out.mp4"

    def prog(phase, pct, **kw):
        relay.event({"t": "cmp", "k": "prog", "i": i, "phase": phase, "pct": round(pct, 1), **kw})

    try:
        size = int(f.get("size") or 0)
        if not f.get("local"):
            free = shutil.disk_usage(work).free
            if size and free < size * 2.1 + 2 * 1024 ** 3:
                raise CompressError(f"This video ({fmt_size(size)}) is too big for the cloud machine's free disk ({fmt_size(free)}). Max is about {fmt_size(free / 2.1)}.")
            relay.log(f"[{i + 1}] downloading the {'upload' if f.get('upload') else 'video from Drive'}", public=True)
            relay.log(f"Downloading {name} ({fmt_size(size)})", public=False)
            prog("download", 0)
            download(drive, f, src, lambda fr: prog("download", fr * 10))
        info = probe(src)
        p = plan(info, settings)
        relay.event({"t": "cmp", "k": "probe", "i": i, "info": info, "plan": {k: v for k, v in p.items() if k != "notes"}, "notes": p["notes"]})
        relay.log(f"[{i + 1}] {fmt_dur(info['duration'])} · {info['width']}×{info['height']} · {info['fps']:g} fps · {fmt_size(info['size'])}")
        for n in p["notes"]:
            relay.log(f"[{i + 1}] {n}")
        if p.get("skip"):
            relay.event({"t": "cmp", "k": "file_done", "i": i, "skipped": True, "orig": info["size"], "out": info["size"], "note": p["notes"][0]})
            return {"i": i, "skipped": True}
        how = (f"two-pass to {fmt_size(p['target_bytes'])} ({p['video_kbps']} kbps video)" if p["mode"] == "size" and p["codec"] != "av1"
               else f"to {fmt_size(p['target_bytes'])} ({p['video_kbps']} kbps video)" if p["mode"] == "size"
               else f"constant quality (CRF {p['crf']})")
        cmds = ffmpeg_cmds(src, dst, info, p, work / "passlog")
        if any("videotoolbox" in x for x in cmds[0]):
            how = (f"Apple chip, one pass to {fmt_size(p['target_bytes'])}" if p["mode"] == "size" else "Apple chip, constant quality")
        relay.log(f"[{i + 1}] {p['codec'].upper()} {p['width']}×{p['height']} · {p['fps']:g} fps · {how}" + ("" if "Apple" in how else f" · preset {p['preset']}"))
        enc_t0 = time.time()

        warned = {"slow": False}

        def on_p(pi, n, done, fps, speed):
            el = time.time() - enc_t0
            eta = el / done * (1 - done) if done > 0.01 else None
            if eta and done > 0.03 and not warned["slow"] and (time.time() - JOB_T0) + eta > LIMIT_S:
                warned["slow"] = True
                relay.log(f"[{i + 1}] ⚠ At this speed it won't finish inside the cloud's 6-hour limit — cancel and pick a faster speed, H.264 or a lower resolution.")
            phase = "encode" if n == 1 else f"pass{pi + 1}"
            prog(phase, 10 + done * 80, fps=round(fps, 1), speed=round(speed, 2), eta=round(eta) if eta else None)

        prog("pass1" if len(cmds) == 2 else "encode", 10)
        run_ffmpeg(cmds, info["duration"], on_p)
        out_size = dst.stat().st_size
        tries = 0
        while settings.get("profile") == "aisensy" and out_size > AISENSY_MB * 1024 ** 2 and tries < 3:
            tries += 1                      # rare overshoot: squeeze the bitrate and go again
            p["video_kbps"] = int(p["video_kbps"] * 0.85)
            relay.log(f"[{i + 1}] came out at {fmt_size(out_size)} — over 15 MB, re-encoding a little smaller")
            cmds = ffmpeg_cmds(src, dst, info, p, work / "passlog")
            run_ffmpeg(cmds, info["duration"], on_p)
            out_size = dst.stat().st_size
        if settings.get("profile") == "aisensy" and out_size > AISENSY_MB * 1024 ** 2:
            raise CompressError(f"Couldn't get this video under 15 MB ({fmt_size(out_size)}). Trim it and try again.")
        saved = 100 - out_size * 100 / info["size"] if info["size"] else 0
        relay.log(f"[{i + 1}] encoded: {fmt_size(info['size'])} → {fmt_size(out_size)} ({saved:.0f}% smaller) in {fmt_dur(time.time() - enc_t0)}")
        out_name = f"{Path(name).stem} (compressed).mp4"
        link = dl = folder = gh = None
        if local_out:
            local_out.mkdir(parents=True, exist_ok=True)
            final = local_out / out_name
            shutil.move(str(dst), final)
            link = str(final)
        elif f.get("upload") and not drive:
            prog("upload", 90)            # uploaded video and no Drive at all: keep the result on GitHub for the Download button
            gh = gh_store(dst, lambda fr: prog("upload", 90 + fr * 10))
            relay.log(f"[{i + 1}] ready to download")
        else:
            if keep_dir:   # compressing on a laptop: keep a copy there too
                keep_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy(dst, keep_dir / out_name)
            prog("upload", 90)
            d = deliver(drive, f, out_link, dst, out_name, lambda fr: prog("upload", 90 + fr * 10), settings, relay, i)
            link, dl, folder, gh, out_name = d["link"], d["dl"], d["folder"], d["gh"], d["name"]
        result = {"i": i, "orig": info["size"], "out": out_size, "saved": round(saved, 1), "secs": round(time.time() - t0),
                  "link": link, "dl": dl, "folder": f"https://drive.google.com/drive/folders/{folder}" if folder else None,
                  "name": out_name, "target": p.get("target_bytes"), **({"gh": gh} if gh else {})}
        relay.event({"t": "cmp", "k": "file_done", **result})
        return result
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else friendly_drive_error(e) if _http_status(e) else f"{type(e).__name__}: {e}"
        relay.event({"t": "cmp", "k": "file_err", "i": i, "msg": msg[:300]})
        relay.log(f"[{i + 1}] ✗ {msg[:200]}")
        raise
    finally:
        # temp files are removed after every file, success or not
        if not f.get("local"):
            shutil.rmtree(work, ignore_errors=True)
        else:
            dst.unlink(missing_ok=True)
            for x in work.glob("passlog*"):
                x.unlink(missing_ok=True)


# ---------------------------------------------------------------- long videos: parts on many machines

class DriveParts:
    """Temporary, private Drive folder that carries encoded parts from the part machines to the join machine."""
    def __init__(self, drive, folder):
        self.drive, self.folder = drive, folder

    def put(self, path: Path, name: str, on_frac=lambda fr: None):
        old = find_in(self.drive, self.folder, name)
        if old:  # a re-run replaces its own part
            self.drive.svc.files().delete(fileId=old["id"], supportsAllDrives=True).execute()
        upload(self.drive, self.folder, path, name, on_frac)

    def names(self) -> dict:
        return {x["name"]: x for x in self.drive._list(self.folder)}

    def get(self, name: str, dest: Path, on_frac=lambda fr: None):
        x = self.names().get(name)
        if not x:
            raise CompressError(f"A part is missing ({name}) — one of the cloud machines didn't finish.")
        download(self.drive, x, dest, on_frac)

    def cleanup(self):
        try:
            self.drive.svc.files().delete(fileId=self.folder, supportsAllDrives=True).execute()
        except Exception:
            pass


class LocalParts:
    """Same as DriveParts but a local folder — for testing without Drive."""
    def __init__(self, folder: Path):
        self.dir = folder
        folder.mkdir(parents=True, exist_ok=True)

    def put(self, path: Path, name: str, on_frac=lambda fr: None):
        shutil.copy(path, self.dir / name)

    def names(self) -> dict:
        return {x.name: {"name": x.name} for x in self.dir.iterdir()}

    def get(self, name: str, dest: Path, on_frac=lambda fr: None):
        if not (self.dir / name).exists():
            raise CompressError(f"A part is missing ({name}).")
        shutil.copy(self.dir / name, dest)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def part_bounds(info: dict, p: dict, part: int, n: int) -> dict:
    total = max(1, int(round(info["duration"] * p["fps"])))
    a, b = total * part // n, total * (part + 1) // n
    return {"start": a / p["fps"], "frames": b - a, "total": total}


def compress_part(i: int, part: int, n: int, f: dict, settings: dict, relay: Relay, parts, drive=None) -> dict:
    """Encode part `part` of `n` of one video (video only); part 0 also encodes the whole audio track once."""
    t0 = time.time()
    work = work_dir() / f"job{i}p{part}"
    work.mkdir(parents=True, exist_ok=True)
    src = Path(f["local"]) if f.get("local") else work / ("src" + (Path(f["name"]).suffix.lower() or ".mp4"))
    dst = work / f"part-{part:03d}.mp4"

    def prog(phase, pct, **kw):
        relay.event({"t": "cmp", "k": "prog", "i": i, "p": part, "n": n, "phase": phase, "pct": round(pct, 1), **kw})

    try:
        if not f.get("local"):
            size = int(f.get("size") or 0)
            free = shutil.disk_usage(work).free
            if size and free < size * 1.3 + 2 * 1024 ** 3:
                raise CompressError(f"This video ({fmt_size(size)}) is too big for the cloud machine's free disk ({fmt_size(free)}).")
            prog("download", 0)
            download(drive, f, src, lambda fr: prog("download", fr * 10))
        info = probe(src)
        p = plan(info, settings)
        if part == 0:
            relay.event({"t": "cmp", "k": "probe", "i": i, "info": info, "plan": {k: v for k, v in p.items() if k != "notes"}, "notes": p["notes"], "parts": n})
            relay.log(f"[{i + 1}] {fmt_dur(info['duration'])} · {info['width']}×{info['height']} · {info['fps']:g} fps · {fmt_size(info['size'])} — split into {n} parts on {n} machines")
            for note in p["notes"]:
                relay.log(f"[{i + 1}] {note}")
        if p.get("skip"):
            if part == 0:
                relay.event({"t": "cmp", "k": "file_done", "i": i, "skipped": True, "orig": info["size"], "out": info["size"], "note": p["notes"][0]})
            return {"i": i, "p": part, "skipped": True}
        seg = part_bounds(info, p, part, n)
        cmds = ffmpeg_cmds(src, dst, info, p, work / "passlog", seg)
        seg_dur = seg["frames"] / p["fps"]
        enc_t0 = time.time()

        def on_p(pi, k, done, fps, speed):
            el = time.time() - enc_t0
            eta = el / done * (1 - done) if done > 0.01 else None
            prog("encode" if k == 1 else f"pass{pi + 1}", 10 + done * 75, fps=round(fps, 1), speed=round(speed, 2), eta=round(eta) if eta else None)

        prog("pass1" if len(cmds) == 2 else "encode", 10)
        run_ffmpeg(cmds, seg_dur, on_p)
        prog("upload", 86)
        parts.put(dst, dst.name, lambda fr: prog("upload", 86 + fr * 6))
        if part == 0:
            meta = {"info": info, "plan": {k: v for k, v in p.items() if k != "notes"}, "n": n, "name": f["name"]}
            if p["audio_kbps"]:
                prog("audio", 93)
                aud = work / "audio.m4a"
                r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-i", str(src), "-map", "0:a:0", "-vn",
                                    "-c:a", "aac", "-b:a", f"{p['audio_kbps']}k", "-ac", "2", str(aud)], capture_output=True, text=True)
                if r.returncode != 0:
                    raise CompressError("Couldn't encode the audio: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
                parts.put(aud, "audio.m4a")
                meta["audio"] = True
            mp = work / "meta.json"
            mp.write_text(json.dumps(meta))
            parts.put(mp, "meta.json")
        prog("waiting", 100)
        relay.event({"t": "cmp", "k": "part_done", "i": i, "p": part, "n": n, "bytes": dst.stat().st_size, "secs": round(time.time() - t0)})
        relay.log(f"[{i + 1}] part {part + 1} of {n} done in {fmt_dur(time.time() - t0)}")
        return {"i": i, "p": part}
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else f"{type(e).__name__}: {e}"
        relay.event({"t": "cmp", "k": "file_err", "i": i, "msg": f"Part {part + 1} of {n}: {msg}"[:300]})
        relay.log(f"[{i + 1}] ✗ part {part + 1}: {msg[:200]}")
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)  # never holds the user's own file (local tests read it in place)


def merge_one(i: int, f: dict, n: int, relay: Relay, parts, drive=None, out_link: str = "", local_out: Path | None = None,
              settings: dict | None = None) -> dict:
    settings = settings or {}
    """Join the encoded parts with the audio — stream copy, so it takes a minute or two, not an encode."""
    t0 = time.time()
    work = work_dir() / f"join{i}"
    work.mkdir(parents=True, exist_ok=True)

    def prog(phase, pct):
        relay.event({"t": "cmp", "k": "prog", "i": i, "phase": phase, "pct": round(pct, 1), "joined": True})

    try:
        have = parts.names()
        if "meta.json" not in have:
            raise CompressError("Part 1 didn't finish, so the video can't be put together.")
        parts.get("meta.json", work / "meta.json")
        meta = json.loads((work / "meta.json").read_text())
        info, p = meta["info"], meta["plan"]
        missing = [k + 1 for k in range(n) if f"part-{k:03d}.mp4" not in have]
        if missing:
            raise CompressError(f"Part{'s' if len(missing) > 1 else ''} {', '.join(map(str, missing))} of {n} didn't finish.")
        prog("merge", 92)
        files = []
        for k in range(n):
            dest = work / f"part-{k:03d}.mp4"
            parts.get(dest.name, dest)
            files.append(dest)
        lst = work / "list.txt"
        lst.write_text("".join(f"file '{x.as_posix()}'\n" for x in files))
        out = work / "out.mp4"
        cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst)]
        if meta.get("audio"):
            parts.get("audio.m4a", work / "audio.m4a")
            cmd += ["-i", str(work / "audio.m4a"), "-map", "0:v:0", "-map", "1:a:0"]
        else:
            cmd += ["-map", "0:v:0"]
        cmd += ["-c", "copy", "-map_metadata", "-1", "-movflags", "+faststart"]
        if p["codec"] == "h265":
            cmd += ["-tag:v", "hvc1"]
        r = subprocess.run(cmd + [str(out)], capture_output=True, text=True)
        if r.returncode != 0:
            raise CompressError("Joining the parts failed: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
        out_size = out.stat().st_size
        saved = 100 - out_size * 100 / info["size"] if info["size"] else 0
        relay.log(f"[{i + 1}] joined {n} parts: {fmt_size(info['size'])} → {fmt_size(out_size)} ({saved:.0f}% smaller)")
        out_name = f"{Path(meta.get('name') or f['name']).stem} (compressed).mp4"
        link = dl = folder = gh = None
        if local_out:
            local_out.mkdir(parents=True, exist_ok=True)
            final = local_out / out_name
            shutil.move(str(out), final)
            link = str(final)
        else:
            prog("upload", 94)
            d = deliver(drive, f, out_link, out, out_name, lambda fr: prog("upload", 94 + fr * 6), settings, relay, i)
            link, dl, folder, gh, out_name = d["link"], d["dl"], d["folder"], d["gh"], d["name"]
        parts.cleanup()
        result = {"i": i, "orig": info["size"], "out": out_size, "saved": round(saved, 1), "secs": round(time.time() - t0),
                  "link": link, "dl": dl, "folder": f"https://drive.google.com/drive/folders/{folder}" if folder else None,
                  "name": out_name, "target": p.get("target_bytes"), "parts": n, **({"gh": gh} if gh else {})}
        relay.event({"t": "cmp", "k": "file_done", **result})
        return result
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else f"{type(e).__name__}: {e}"
        relay.event({"t": "cmp", "k": "file_err", "i": i, "msg": msg[:300]})
        relay.log(f"[{i + 1}] ✗ {msg[:200]}")
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- entry points

def _has_drive_secret() -> bool:
    return bool(os.environ.get("GDRIVE_OAUTH_JSON") or os.environ.get("GDRIVE_SA_JSON"))


def _event_inputs() -> dict:
    path = os.environ.get("GITHUB_EVENT_PATH")
    return (json.load(open(path)).get("inputs") or {}) if path else {}


def fetch_audio_for_runner(drive, files: list[dict], relay, preview: bool = False) -> None:
    """Download each Drive video here, keep only its sound (small mono MP3) and store it as GitHub blobs —
    the computer's runner then transcribes it like an upload, without Google Drive on that computer."""
    import subprocess
    for i, f in enumerate(files):
        try:
            if f.get("upload"):
                continue
            work = work_dir() / f"fa{i}"
            work.mkdir(parents=True, exist_ok=True)
            src, mp3 = work / ("src" + (Path(f["name"]).suffix or ".mp4")), work / ("preview.mp4" if preview else "speech.mp3")
            relay.event({"t": "cmp", "k": "fa", "i": i, "st": "download", "name": f["name"]})
            download(drive, f, src, lambda x: None)
            relay.event({"t": "cmp", "k": "fa", "i": i, "st": "sound", "name": f["name"]})
            enc = (["-vf", "scale=-2:'min(480,ih)'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-movflags", "+faststart"] if preview
                   else ["-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k"])
            r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), *enc, str(mp3)], capture_output=True, text=True)
            src.unlink(missing_ok=True)
            if r.returncode != 0 or not mp3.exists():
                raise CompressError("The cloud couldn't read this video." if preview else "This file has no sound track the cloud could read.")
            blobs = gh_store(mp3, lambda x: None)
            relay.event({"t": "cmp", "k": "fa", "i": i, "st": "done", "name": f["name"], "blobs": blobs,
                         "size": mp3.stat().st_size, "repo": os.environ.get("GITHUB_REPOSITORY", "")})
            mp3.unlink(missing_ok=True)
        except Exception as e:
            relay.event({"t": "cmp", "k": "fa", "i": i, "st": "error", "name": f.get("name", ""), "msg": friendly_drive_error(e) if "HttpError" in type(e).__name__ else str(e)[:300]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-event", action="store_true", help="read inputs from the GitHub workflow_dispatch event")
    ap.add_argument("--list", action="store_true", help="plan the work units and write the job matrix to $GITHUB_OUTPUT")
    ap.add_argument("--unit", default="", help='one work unit "video.part.parts" (parallel job)')
    ap.add_argument("--merge", action="store_true", help="join the parts of every split video")
    ap.add_argument("--index", type=int, default=-1, help="compress only video number N on one machine")
    ap.add_argument("--file", help="local test: compress this file")
    ap.add_argument("--parts", type=int, default=1, help="local test: split into this many parts")
    ap.add_argument("--out-dir", default="/tmp/compressed")
    ap.add_argument("--settings", default="")
    a = ap.parse_args()

    inp = _event_inputs() if a.from_event else {}
    relay = Relay(inp.get("progress_channel"))
    settings = norm_settings(inp.get("settings") or a.settings)
    global HOME_SUB
    try:
        HOME_SUB = re.sub(r"[^\w .-]", "", str(json.loads(inp.get("settings") or a.settings or "{}").get("sub") or ""))[:40]
    except Exception:
        HOME_SUB = ""
    key = re.sub(r"[^A-Za-z0-9]", "", inp.get("job_key") or "batch")[:24] or "batch"
    out_link = inp.get("output", "")
    code = 0
    try:
        if a.file:
            f = {"id": "local", "name": Path(a.file).name, "local": a.file, "size": Path(a.file).stat().st_size}
            if a.parts <= 1:
                print(json.dumps(compress_one(0, f, settings, relay, local_out=Path(a.out_dir)), indent=1))
            else:
                store = LocalParts(work_dir() / "localparts")
                for k in range(a.parts):
                    compress_part(0, k, a.parts, f, settings, relay, store)
                print(json.dumps(merge_one(0, f, a.parts, relay, store, local_out=Path(a.out_dir)), indent=1))
            return
        ups, drive_src = split_sources(inp.get("source", ""))
        try:
            public = bool(json.loads(inp.get("settings") or "{}").get("public"))
        except Exception:
            public = False
        # uploads go to Drive too: the folder typed, else the team folder, else "Creator Studio Compressed" in the cloud's Drive.
        # Only the public compressor (people outside the team) keeps uploads off the team Drive — they get a Download button.
        drive = _drive() if drive_src or (_has_drive_secret() and (out_link.strip() or not public)) else None
        try:
            want_audio = bool(json.loads(inp.get("settings") or "{}").get("audio"))   # the Captions picker lists audio too
        except Exception:
            want_audio = False
        files = ups + (list_sources(drive, drive_src, audio=want_audio) if drive_src else [])
        if not files:
            raise CompressError("Add a Google Drive link or upload a video.")
        raw = inp.get("settings") or a.settings
        try:
            browse = bool(json.loads(raw).get("browse")) if raw else False
        except Exception:
            browse = False
        try:
            fetch_audio = bool(json.loads(raw).get("fetch_audio")) if raw else False
            fetch_preview = bool(json.loads(raw).get("fetch_preview")) if raw else False
        except Exception:
            fetch_audio = fetch_preview = False
        if a.list and fetch_preview:   # watching a Drive video on a computer without Drive: a small 480p copy
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as fh:
                    fh.write("matrix=[]\ncount=0\nmerge=false\n")
            fetch_audio_for_runner(drive, files, relay, preview=True)
            return
        if a.list and fetch_audio:     # Captions on a computer without Drive: the cloud fetches just the sound
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as fh:
                    fh.write("matrix=[]\ncount=0\nmerge=false\n")
            fetch_audio_for_runner(drive, files, relay)
            return
        if a.list and browse:          # just show the folder's videos so the dashboard can let people pick
            def card(f):
                vm = f.get("videoMediaMetadata") or {}
                return {"id": f["id"], "name": f["name"], "size": int(f.get("size") or 0), "dur": round(float(vm.get("durationMillis") or 0) / 1000),
                        "audio": str(f.get("mimeType") or "").startswith("audio/") or Path(f["name"]).suffix.lower() in AUDIO_EXT,
                        "w": int(vm.get("width") or 0), "h": int(vm.get("height") or 0), "thumb": f.get("thumbnailLink") or ""}
            relay.event({"t": "cmp", "k": "browse", "files": [card(f) for f in files]})
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                with open(out, "a") as fh:
                    fh.write("matrix=[]\ncount=0\nmerge=false\n")
            return
        plan_n = [1 if settings.get("profile") == "aisensy" or f.get("upload") else parts_for(f) for f in files]
        if a.list and drive and (out_link.strip() and HOME_SUB or not out_link.strip() and any(f.get("upload") for f in files)):
            output_folder(drive, next((f for f in files if f.get("upload")), files[0]), out_link)   # made once here so the parallel machines find it, not race to make it
        if a.list:
            for f, n in zip(files, plan_n):
                if n > 1:
                    parts_folder(drive, f, out_link, key)  # made once here so the part machines never race to create it
            relay.event({"t": "cmp", "k": "files", "files": [{"i": i, "name": f["name"], "size": int(f.get("size") or 0), "parts": n}
                                                             for i, (f, n) in enumerate(zip(files, plan_n))]})
            machines = sum(plan_n)
            relay.log(f"Found {len(files)} video{'s' if len(files) != 1 else ''} — compressing on {machines} cloud machine{'s' if machines != 1 else ''} at once")
            out = os.environ.get("GITHUB_OUTPUT")
            if out:
                units = [f"{i}.{k}.{n}" for i, n in enumerate(plan_n) for k in range(n)]
                with open(out, "a") as fh:
                    fh.write(f"matrix={json.dumps(units)}\ncount={len(files)}\nmerge={'true' if max(plan_n) > 1 else 'false'}\n")
            return
        if a.unit:
            i, k, n = (int(x) for x in a.unit.split("."))
            if i >= len(files):
                return
            if n <= 1:
                compress_one(i, files[i], settings, relay, out_link, drive)
            else:
                compress_part(i, k, n, files[i], settings, relay, DriveParts(drive, parts_folder(drive, files[i], out_link, key)), drive)
            return
        if a.merge:
            failed = 0
            for i, (f, n) in enumerate(zip(files, plan_n)):
                if n <= 1:
                    continue
                try:
                    merge_one(i, f, n, relay, DriveParts(drive, parts_folder(drive, f, out_link, key)), drive, out_link, settings=settings)
                except Exception:
                    failed += 1
            relay.done(count=len(files))
            if failed:
                print(f"::error::{failed} video(s) couldn't be put together — see the dashboard for details")
                relay.close()
                raise SystemExit(1)
            return
        idx = [a.index] if a.index >= 0 else list(range(len(files)))
        for i in idx:
            if i < len(files):
                compress_one(i, files[i], settings, relay, out_link, drive)
    except Exception as e:
        msg = str(e) if isinstance(e, CompressError) else f"{type(e).__name__}: {e}"
        print(f"::error::{msg[:300] if isinstance(e, CompressError) else 'Compression failed — see the dashboard for details'}")
        if a.list or a.merge:
            relay.error(msg)
        code = 1
    finally:
        relay.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
