"""Burn the caption editor's captions — with their exact look and animation — into the original video.

Runs on a GitHub cloud machine (`.github/workflows/caption-export.yml`), started from the caption editor's
Export video button:
  1. get the original video (Google Drive file, or the pieces the dashboard uploaded to GitHub)
  2. draw every caption frame with the dashboard's own caption painter in headless Chromium (the editor sends its
     painter code with the project, so the export looks exactly like the preview) — identical frames are drawn
     once and held, so only the moments where something moves cost time
  3. FFmpeg lays the transparent caption frames over the video and encodes H.264 High (CRF 16–20, x264 slow),
     keeping the original resolution, frame rate and sound
  4. save to the chosen Drive folder (or the team folder → Captioned), else keep it on GitHub for the Download button
Progress goes to the dashboard's private relay channel; the public log shows numbers only.

  python -m agent.caption_export --from-event          (GitHub Actions)
  python -m agent.caption_export --video in.mp4 --project p.json --out out.mp4   (local test)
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

from . import compress as C
from .progress import Relay

# Never smaller than the original: burning captions in needs one encode, so it is done at the source's own bitrate
# (or higher) in the source's codec family — not at a "quality level" that shrinks the file.
QUALITY = {
    "original": 1.0,     # same bitrate as the source (at least a generous floor for its size and frame rate)
    "max": 1.6,          # more than the source
    "prores": 0,         # ProRes 422 HQ in .mov — an editing master, very large
}
FPS_CHOICES = (24, 25, 30, 50, 60)


class ExportError(RuntimeError):
    pass


def page_html(pack: dict, w: int, h: int, k: float) -> str:
    font = pack.get("font") or {}
    css = f'<link rel="stylesheet" href="{font["css"]}">' if str(font.get("css", "")).startswith("https://") else ""
    return f"""<!doctype html><html><head><meta charset="utf-8">{css}
<style>html,body{{margin:0;padding:0;background:transparent;overflow:hidden}}
#fr{{position:relative;width:{w}px;height:{h}px;overflow:hidden}}
.ced-cap{{position:absolute;left:50%;transform:translate(var(--tx,-50%),var(--ty,-50%));max-width:88%;text-align:center;line-height:1.15}}
.ced-cap span{{display:inline-block;border-radius:.18em;padding:0 .12em;margin:0 -.01em}}</style></head>
<body><div id="fr"><div class="ced-cap" id="cap"></div></div>
<script>
{pack["code"]}
const P = {json.dumps({"cues": pack["cues"], "style": pack["style"]}, ensure_ascii=False)};
const ST = {{font: {json.dumps(font)}}};
const CAP = document.getElementById('cap');
window.draw = t => {{ capPaint(CAP, ST, P, t, {k}); return CAP.style.cssText + '|' + CAP.innerHTML; }};
window.ready = async () => {{
  try {{ await document.fonts.load(`${{ST.font.w || 700}} 64px ${{ST.font.fam || 'sans-serif'}}`, 'Aa'); }} catch (e) {{}}
  await document.fonts.ready; return document.fonts.size;
}};
</script></body></html>"""


def _launch(pw):
    """Playwright's Chromium if it's installed, else the computer's Google Chrome (GitHub's machines have it)."""
    exe = os.environ.get("STUDIO_CHROMIUM", "")
    try:
        return pw.chromium.launch(**({"executable_path": exe} if exe else {}))
    except Exception:
        return pw.chromium.launch(channel="chrome")


_DONE = None


def _part_init(done):
    global _DONE
    _DONE = done


def _render_part(args):
    """One browser tab draws frames [a, b): returns [[key, png, frames held], ...] and counts into `done`."""
    html, w, h, fps, a, b, wi, work = args
    done = _DONE
    from playwright.sync_api import sync_playwright
    out, seen, prev = [], {}, None
    with sync_playwright() as pw:
        br = _launch(pw)
        page = br.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.goto(Path(html).as_uri(), wait_until="networkidle", timeout=90000)
        page.evaluate("window.ready()")
        for i in range(a, b):
            key = page.evaluate("t => window.draw(t)", i / fps)
            if key == prev:
                out[-1][2] += 1
            else:
                png = seen.get(key)
                if png is None:
                    png = str(Path(work) / f"c{wi}_{len(seen):06d}.png")
                    page.screenshot(path=png, omit_background=True, type="png")
                    seen[key] = png
                out.append([key, png, 1])
                prev = key
            if done is not None and (i - a) % 10 == 9:
                with done.get_lock():
                    done.value += 10
        br.close()
    return out


def render_frames(pack: dict, info: dict, work: Path, on_frac, log) -> Path:
    """Draw the caption layer; returns an FFmpeg concat list of transparent PNGs with their durations.
    Long videos are split across several browser tabs in parallel (one per spare CPU core, up to 4)."""
    import multiprocessing as mp
    w, h, dur = info["width"], info["height"], info["duration"]
    fps = info.get("out_fps") or min(60.0, max(10.0, info["fps"] or 30.0))
    k = min(w, h) / 1080          # caption sizes are in pixels of a 1080 short side, same as the editor and ASS
    n = int(dur * fps) + 1
    html = work / "cap.html"
    html.write_text(page_html(pack, w, h, k), encoding="utf-8")
    parts = max(1, min(4, (os.cpu_count() or 2), n // 450))
    bounds = [round(n * j / parts) for j in range(parts + 1)]
    ctx = mp.get_context("spawn")
    done = ctx.Value("i", 0)
    t0 = time.time()
    jobs = [(str(html), w, h, fps, bounds[j], bounds[j + 1], j, str(work)) for j in range(parts)]
    with ctx.Pool(parts, initializer=_part_init, initargs=(done,)) as pool:
        res = pool.map_async(_render_part, jobs)
        while not res.ready():
            res.wait(3)
            on_frac(min(0.99, done.value / n))
        chunks = res.get()
    frames: list[list] = []
    for ch in chunks:                                   # join the parts; a caption held across a boundary stays one entry
        for key, png, held in ch:
            if frames and frames[-1][0] == key:
                frames[-1][2] += held
            else:
                frames.append([key, png, held])
    log(f"caption layer: {n} frames in {parts} part{'s' if parts > 1 else ''}, {len({f[1] for f in frames})} drawn ({time.time() - t0:.0f}s)")
    lst = work / "frames.txt"
    with open(lst, "w") as fh:
        for _, png, held in frames:
            fh.write(f"file '{png}'\nduration {held / fps:.6f}\n")
        fh.write(f"file '{frames[-1][1]}'\n")
    return lst


def source_video(src: Path) -> dict:
    """What the encode must keep: the video stream's own bitrate, bit depth and colour (HDR) tags."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=codec_name,bit_rate,pix_fmt,color_primaries,color_transfer,color_space,profile",
                        "-of", "json", str(src)], capture_output=True, text=True)
    try:
        return (json.loads(r.stdout or "{}").get("streams") or [{}])[0]
    except Exception:
        return {}


def encode(src: Path, lst: Path, info: dict, out: Path, quality: str, on_frac):
    mode = quality if quality in QUALITY else "original"
    v = source_video(src)
    fps = info.get("out_fps") or info["fps"] or 30.0
    vkbps = int(v.get("bit_rate") or 0) // 1000 or max(0, int(info.get("bitrate") or 0) - int(info.get("abr") or 0))
    if not vkbps:
        vkbps = int(info["size"] * 8 / max(0.1, info["duration"]) / 1000)
    if info.get("out_fps") and info["fps"]:
        vkbps = int(vkbps * max(1.0, info["out_fps"] / info["fps"]))        # more frames per second → more bits
    floor = int(info["width"] * info["height"] * fps * (0.25 if mode == "max" else 0.12) / 1000)   # bits per pixel floor
    target = max(int(vkbps * QUALITY.get(mode, 1.0)), floor) if mode != "prores" else 0
    ten_bit = "10" in str(v.get("pix_fmt") or "") or "12" in str(v.get("pix_fmt") or "")
    hevc = str(v.get("codec_name")) in ("hevc", "h265") or ten_bit
    color = []
    for opt, key in (("-color_primaries", "color_primaries"), ("-color_trc", "color_transfer"), ("-colorspace", "color_space")):
        if v.get(key) and v[key] not in ("unknown", "reserved"):
            color += [opt, v[key]]
    pre = f"[0:v]fps={info['out_fps']}[b];[b]" if info.get("out_fps") else "[0:v]"
    if mode == "prores":
        pix, vcodec = "yuv422p10le", ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"]
        audio = ["-c:a", "pcm_s16le"]
    else:
        pix = "yuv420p10le" if ten_bit else "yuv420p"
        rate = ["-b:v", f"{target}k", "-maxrate", f"{int(target * 2)}k", "-bufsize", f"{int(target * 4)}k"]
        vcodec = (["-c:v", "libx265", "-preset", "medium", "-tag:v", "hvc1", *rate, "-x265-params", "log-level=error"] if hevc
                  else ["-c:v", "libx264", "-preset", "medium", "-profile:v", "high", *rate])   # bitrate sets the quality; medium ≈ 2× faster than slow
        audio = ["-c:a", "copy"] if info.get("acodec") in ("aac", "mp3", "alac") else ["-c:a", "aac", "-b:a", "320k"]
    cmd = ["ffmpeg", "-y", "-v", "error", "-progress", "pipe:1", "-nostats",
           "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst),
           "-filter_complex", f"[1:v]format=rgba[c];{pre}[c]overlay=0:0:eof_action=pass:format=auto,format={pix}[v]",
           "-map", "[v]", "-map", "0:a?", *vcodec, "-pix_fmt", pix, *color, *audio,
           *(["-r", str(info["out_fps"])] if info.get("out_fps") else []),
           *([] if mode == "prores" else ["-movflags", "+faststart"]), str(out)]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    dur, last = max(0.1, info["duration"]), 0.0
    for line in p.stdout:
        if line.startswith("out_time_us=") and time.time() - last > 4:
            last = time.time()
            try:
                on_frac(min(1.0, int(line.split("=")[1]) / 1e6 / dur))
            except ValueError:
                pass
    err = p.stderr.read()
    if p.wait() != 0 or not out.exists():
        raise ExportError("FFmpeg couldn't make the video: " + (err.strip().splitlines() or ["unknown error"])[-1][:200])


def run(inp: dict, relay: Relay) -> dict:
    settings = json.loads(inp.get("settings") or "{}")
    quality = settings.get("quality") if settings.get("quality") in QUALITY else "original"
    try:
        fps_pick = int(settings.get("fps") or 0)
    except (TypeError, ValueError):
        fps_pick = 0
    work = Path(tempfile.mkdtemp(prefix="studio_export_"))
    say = lambda st, **k: relay.event({"t": "rx", "k": st, **k})

    # the project (captions + style + the painter code) travels as a GitHub blob: too big for a workflow input
    import base64
    import requests
    base, hdr = C._gh()
    sha = str(inp.get("project") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ExportError("The captions didn't arrive — export again.")
    r = requests.get(f"{base}/git/blobs/{sha}", headers={**hdr, "Accept": "application/vnd.github+json"}, timeout=60)
    if r.status_code != 200:
        raise ExportError(f"Couldn't read the captions from GitHub ({r.status_code}).")
    pack = json.loads(base64.b64decode(r.json()["content"]).decode())
    if not pack.get("cues") or not pack.get("code"):
        raise ExportError("There are no captions to burn in.")

    ups, drive_src = C.split_sources(inp.get("source", ""))
    out_link = str(inp.get("output") or "").strip()
    drive = C._drive() if drive_src or (out_link and C._has_drive_secret()) else None
    files = ups + (C.list_sources(drive, drive_src) if drive_src else [])
    if not files:
        raise ExportError("The video is missing — add it in the editor and export again.")
    f = files[0]
    src = work / ("src" + (Path(f["name"]).suffix.lower() or ".mp4"))
    say("download", name=f["name"])
    C.download(drive, f, src, lambda x: None)
    info = C.probe(src)
    if fps_pick in FPS_CHOICES and abs(fps_pick - (info["fps"] or 0)) > 0.01:
        info["out_fps"] = fps_pick
    relay.log(f"video: {info['width']}x{info['height']} {info['fps']} fps, {info['duration']:.0f}s")
    say("info", w=info["width"], h=info["height"], fps=info["fps"], dur=round(info["duration"], 2))

    say("render", pct=0)
    lst = render_frames(pack, info, work, lambda x: say("render", pct=round(x * 100)), relay.log)
    say("encode", pct=0)
    out = work / ("out.mov" if quality == "prores" else "out.mp4")
    encode(src, lst, info, out, quality, lambda x: say("encode", pct=round(x * 100)))
    src.unlink(missing_ok=True)

    name = re.sub(r'[\\/:*?"<>|]+', " ", str(pack.get("name") or Path(f["name"]).stem)).strip()[:120] + (" · captions.mov" if quality == "prores" else " · captions.mp4")
    size = out.stat().st_size
    say("save", size=size)
    if out_link and drive:
        try:
            folder = C.drive_id(out_link)
            sub = str(settings.get("sub") or "")
            if sub:
                folder = drive.ensure_folder(folder, sub)
            res = C.upload(drive, folder, out, C.unique_name(drive, folder, name), lambda x: None)
            return {"link": res.get("webViewLink"), "name": name, "size": size}
        except Exception as e:
            relay.log(f"⚠ couldn't save to Drive ({C.friendly_drive_error(e)}) — keeping it for the Download button")
    return {"gh": C.gh_store(out, lambda x: None), "name": name, "size": size}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-event", action="store_true")
    ap.add_argument("--video")
    ap.add_argument("--project")
    ap.add_argument("--out", default="captioned.mp4")
    ap.add_argument("--quality", default="original")
    ap.add_argument("--fps", type=int, default=0)
    a = ap.parse_args()
    if a.video:     # local test: no GitHub, no Drive
        pack = json.loads(Path(a.project).read_text())
        work = Path(tempfile.mkdtemp(prefix="studio_export_"))
        info = C.probe(Path(a.video))
        if a.fps in FPS_CHOICES and abs(a.fps - info["fps"]) > 0.01:
            info["out_fps"] = a.fps
        lst = render_frames(pack, info, work, lambda x: None, print)
        encode(Path(a.video), lst, info, Path(a.out), a.quality, lambda x: None)
        print(json.dumps({"out": a.out, "size": Path(a.out).stat().st_size, **info}))
        return
    inp = C._event_inputs()
    relay = Relay(inp.get("progress_channel"))
    code = 0
    try:
        res = run(inp, relay)
        relay.event({"t": "rx", "k": "done", **res})
        relay.log("✓ exported")
    except Exception as e:
        msg = str(e) if isinstance(e, (ExportError, C.CompressError)) else f"{type(e).__name__}: {str(e)[:200]}"
        relay.event({"t": "rx", "k": "error", "msg": msg})
        print(f"::error::{msg}" if not isinstance(e, ExportError) else msg)
        code = 1
    finally:
        relay.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
