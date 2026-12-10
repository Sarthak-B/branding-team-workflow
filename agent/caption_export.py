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

QUALITY = {   # name → (crf, x264 preset)
    "best": (16, "slow"),
    "high": (18, "slow"),
    "small": (21, "medium"),
}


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


def render_frames(pack: dict, info: dict, work: Path, on_frac, log) -> Path:
    """Draw the caption layer; returns an FFmpeg concat list of transparent PNGs with their durations."""
    from playwright.sync_api import sync_playwright
    w, h, fps, dur = info["width"], info["height"], info["fps"] or 30.0, info["duration"]
    fps = min(60.0, max(10.0, fps))
    k = min(w, h) / 1080          # caption sizes are in pixels of a 1080 short side, same as the editor and ASS
    n = int(dur * fps) + 1
    frames: list[list] = []        # [png, frames held]
    seen: dict[str, Path] = {}
    html = work / "cap.html"
    html.write_text(page_html(pack, w, h, k), encoding="utf-8")
    with sync_playwright() as pw:
        exe = os.environ.get("FLEXI_CHROMIUM", "")
        try:
            br = pw.chromium.launch(**({"executable_path": exe} if exe else {}))
        except Exception:
            br = pw.chromium.launch(channel="chrome")       # a computer with Google Chrome but no Playwright browser
        page = br.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
        page.goto(html.as_uri(), wait_until="networkidle", timeout=90000)
        page.evaluate("window.ready()")
        prev, drawn, t0, last = None, 0, time.time(), 0.0
        for i in range(n):
            key = page.evaluate("t => window.draw(t)", i / fps)
            if key == prev:
                frames[-1][1] += 1
            else:
                png = seen.get(key)
                if png is None:
                    png = work / f"c{len(seen):06d}.png"
                    page.screenshot(path=str(png), omit_background=True, type="png")
                    seen[key] = png
                    drawn += 1
                frames.append([png, 1])
                prev = key
            if time.time() - last > 4:
                last = time.time()
                on_frac(i / n)
        br.close()
    log(f"caption layer: {n} frames, {drawn} drawn ({time.time() - t0:.0f}s)")
    lst = work / "frames.txt"
    with open(lst, "w") as fh:
        for png, held in frames:
            fh.write(f"file '{png}'\nduration {held / fps:.6f}\n")
        fh.write(f"file '{frames[-1][0]}'\n")
    return lst


def encode(src: Path, lst: Path, info: dict, out: Path, quality: str, on_frac):
    crf, preset = QUALITY.get(quality, QUALITY["best"])
    audio = ["-c:a", "copy"] if info.get("acodec") in ("aac", "mp3") else ["-c:a", "aac", "-b:a", "320k"]
    cmd = ["ffmpeg", "-y", "-v", "error", "-progress", "pipe:1", "-nostats",
           "-i", str(src), "-f", "concat", "-safe", "0", "-i", str(lst),
           "-filter_complex", "[1:v]format=rgba[c];[0:v][c]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]",
           "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
           "-profile:v", "high", "-pix_fmt", "yuv420p", *audio, "-movflags", "+faststart", str(out)]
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
    quality = settings.get("quality") if settings.get("quality") in QUALITY else "best"
    work = Path(tempfile.mkdtemp(prefix="flexi_export_"))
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
    relay.log(f"video: {info['width']}x{info['height']} {info['fps']} fps, {info['duration']:.0f}s")
    say("info", w=info["width"], h=info["height"], fps=info["fps"], dur=round(info["duration"], 2))

    say("render", pct=0)
    lst = render_frames(pack, info, work, lambda x: say("render", pct=round(x * 100)), relay.log)
    say("encode", pct=0)
    out = work / "out.mp4"
    encode(src, lst, info, out, quality, lambda x: say("encode", pct=round(x * 100)))
    src.unlink(missing_ok=True)

    name = re.sub(r'[\\/:*?"<>|]+', " ", str(pack.get("name") or Path(f["name"]).stem)).strip()[:120] + " · captions.mp4"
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
    ap.add_argument("--quality", default="best")
    a = ap.parse_args()
    if a.video:     # local test: no GitHub, no Drive
        pack = json.loads(Path(a.project).read_text())
        work = Path(tempfile.mkdtemp(prefix="flexi_export_"))
        info = C.probe(Path(a.video))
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
