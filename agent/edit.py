"""Video edit job: Captions transcript + B-roll Lab context → finished 9:16 edit, rendered with HyperFrames.

It runs on whichever computer takes the job: this computer's runner, the team's Studio device, or any free Studio laptop.
  1. Get the video (an upload's git blob pieces or a Google Drive link, the same as Captions)
  2. Words (from Captions) + face track (skills/viral-video-editor/scripts/face_track.py)
  3. Context & assets:
     - pages → `hyperframes capture` (fallback: fetch_assets.py)
     - direct image/video links and Drive files → reference B-roll
     - Pixabay clips picked by the dashboard, plus searches here when this computer has the key
  4. Claude Code + the viral-video-editor skill write plan.json and check it (no render)
  5. HyperFrames check, with one fix round if it finds errors
  6. Render: free on this computer (`hyperframes render`) or on HeyGen's cloud (`hyperframes cloud render`)
  7. A light preview for phones, and the full file for the team Drive folder

The Pixabay key is never sent inside a job. The runner reads it from PIXABAY_API_KEY or ~/.creator-studio/pixabay.key
(saved by this computer's own dashboard over localhost).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import cli_ai

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "viral-video-editor"
HOME = Path.home() / ".creator-studio"
HF_VERSION = os.environ.get("HYPERFRAMES_VERSION", "0.10.33")
STEPS = ["Get the video", "Words & faces", "Context & assets", "Plan (Claude + skill)", "Check", "Your check", "Render", "Deliver"]
MEDIA_EXT = {".mp4", ".mov", ".webm", ".m4v", ".jpg", ".jpeg", ".png", ".webp", ".gif"}
UA = {"User-Agent": "CreatorStudio/1.0"}


class EditError(RuntimeError):
    pass


# ------------------------------------------------------------------ tools on this computer
def node_version() -> tuple:
    exe = shutil.which("node")
    if not exe:
        return ()
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
        return tuple(int(x) for x in out.lstrip("v").split(".")[:3])
    except Exception:
        return ()


def ready() -> dict:
    """What /health reports: can this computer do video edits?"""
    nv = node_version()
    node_ok = nv >= (22, 19, 0)
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    claude = any(cli_ai.installed().get(p) for p in ("claude", "codex"))   # the run uses the AI picked for it: Claude Code or Codex
    why = ("" if node_ok and ff and claude else
           "Node.js 22.19 or newer is missing — restart the runner once (it installs it), or `brew install node`" if not node_ok else
           "FFmpeg is missing — Mac: brew install ffmpeg" if not ff else "Neither Claude Code nor Codex is installed on this computer")
    return {"ok": node_ok and ff and claude and SKILL.exists(), "why": why, "node": ".".join(map(str, nv)), "hyperframes": HF_VERSION,
            "pixabay": bool(pixabay_key()), "heygen": bool(heygen_key() or (Path.home() / ".hyperframes").exists())}


def hf_env() -> list[str]:
    """$HYPERFRAMES_BIN: a JSON list (what the runner sets, so paths with spaces survive) or a plain command line."""
    v = os.environ.get("HYPERFRAMES_BIN", "").strip()
    if v.startswith("["):
        try:
            return [str(x) for x in json.loads(v)]
        except ValueError:
            pass
    return v.split()


def hf_cmd() -> list[str]:
    """Full paths, because Windows can't start npm's .cmd shims (npx.cmd, hyperframes.cmd) by their bare name."""
    if hf_env():
        return hf_env()
    if shutil.which("hyperframes"):
        return [shutil.which("hyperframes")]
    return [shutil.which("npx") or shutil.which("npx.cmd") or "npx", "--yes", f"hyperframes@{HF_VERSION}"]


def pixabay_key() -> str:
    k = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not k:
        try:
            k = (HOME / "pixabay.key").read_text().strip()
        except Exception:
            k = ""
    return k


def heygen_key() -> str:
    """HyperFrames cloud renders on HeyGen with this key: HEYGEN_API_KEY, or the team key the dashboard handed over."""
    k = os.environ.get("HEYGEN_API_KEY", "").strip()
    if not k:
        try:
            k = (HOME / "heygen.key").read_text().strip()
        except Exception:
            k = ""
    return k


def save_heygen_key(key: str):
    key = key.strip()
    if key and not re.fullmatch(r"[A-Za-z0-9_\-=.]{16,200}", key):
        raise ValueError("That isn't a HeyGen API key")
    HOME.mkdir(parents=True, exist_ok=True)
    f = HOME / "heygen.key"
    if not key:
        f.unlink(missing_ok=True)
        return
    f.write_text(key)
    try:
        f.chmod(0o600)
    except Exception:
        pass


def save_pixabay_key(key: str):
    key = key.strip()
    if key and not re.fullmatch(r"\d{5,12}-[a-f0-9]{20,40}", key, re.I):
        raise ValueError("That isn't a Pixabay key")
    HOME.mkdir(parents=True, exist_ok=True)
    f = HOME / "pixabay.key"
    if not key:
        f.unlink(missing_ok=True)
        return
    f.write_text(key)
    try:
        f.chmod(0o600)
    except Exception:
        pass


def _run(cmd, cwd, log=None, timeout=1800, env=None) -> subprocess.CompletedProcess:
    """Run a command; stop it when the user presses Cancel."""
    cli_ai.check_cancel()
    cmd = [str(c) for c in cmd]
    cmd[0] = shutil.which(cmd[0]) or cmd[0]     # Windows: npm's .cmd shims only start by their full path
    try:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                             errors="replace", env=env or os.environ.copy(), stdin=subprocess.DEVNULL,
                             **({} if os.name == "nt" else {"start_new_session": True}))
    except FileNotFoundError:
        raise EditError(f"{Path(cmd[0]).name} isn't installed on this computer (or isn't on PATH) — install it, restart the runner and try again.")
    out, t0, last = [], time.time(), 0.0
    while True:
        line = p.stdout.readline()
        if line:
            out.append(line)
            if log and time.time() - last > 8 and line.strip() and not line.startswith(("{", "  \"")):
                log("   " + line.strip()[:160])
                last = time.time()
        elif p.poll() is not None:
            break
        if cli_ai.CANCEL.is_set() or time.time() - t0 > timeout:
            cli_ai._kill(p)
            if cli_ai.CANCEL.is_set():
                raise cli_ai.Cancelled("Stopped by you")
            raise EditError(f"{Path(cmd[0]).name} took longer than {timeout // 60} minutes")
    return subprocess.CompletedProcess(cmd, p.returncode, "".join(out), "")


def _download(url: str, dest: Path, limit_mb=400) -> Path:
    with requests.get(url, stream=True, timeout=(15, 120), headers=UA) as r:
        r.raise_for_status()
        n = 0
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1024 * 1024):
                cli_ai.check_cancel()
                n += len(chunk)
                if n > limit_mb * 1024 * 1024:
                    raise EditError(f"{urlparse(url).netloc} file is over {limit_mb} MB")
                fh.write(chunk)
    return dest


def _slug(s: str, n=40) -> str:
    return re.sub(r"[^\w]+", "-", s.lower()).strip("-")[:n] or "item"


# ------------------------------------------------------------------ steps
def get_video(body: dict, work: Path, log) -> Path:
    from .transcribe import fetch_upload, fetch_drive, TranscribeError
    v = body.get("video") or {}
    name = str(v.get("name") or "video.mp4")[:180]
    ext = Path(name).suffix.lower() if Path(name).suffix.lower() in (".mp4", ".mov", ".m4v", ".webm") else ".mp4"
    src = work / ("raw" + ext)
    try:
        if v.get("local") and Path(v["local"]).exists():          # this computer's own file (local runs only)
            shutil.copy(v["local"], src)
        elif v.get("local_id"):                                    # handed over by this computer's dashboard (/local/upload)
            d = Path.home() / ".creator-studio" / "incoming" / str(v["local_id"])
            got = next((p for p in sorted(d.glob("*")) if p.is_file()), None) if re.fullmatch(r"[a-f0-9]{12}", str(v["local_id"])) and d.is_dir() else None
            if not got:
                raise EditError("The video isn't on this computer any more — add it again.")
            shutil.move(str(got), str(src))
            shutil.rmtree(d, ignore_errors=True)
        elif v.get("blobs"):
            log(f"getting the upload ({len(v['blobs'])} piece{'s' if len(v['blobs']) > 1 else ''})")
            fetch_upload(list(v["blobs"]), str(v.get("repo") or ""), src, log)
        elif v.get("drive"):
            log("downloading the video from Google Drive")
            fetch_drive(str(v["drive"]), src, log)
        else:
            raise EditError("No video came with the job — send it from Captions, or paste the video's Drive link.")
    except TranscribeError as e:
        raise EditError(str(e))
    if ext != ".mp4":                                            # one predictable container for the renderer
        mp4 = work / "raw.mp4"
        r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(mp4)], work, timeout=600)
        if r.returncode != 0:
            _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                  "-c:a", "aac", "-b:a", "192k", str(mp4)], work, timeout=3600)
        src.unlink(missing_ok=True)
        src = mp4
    return src


def words_file(body: dict, work: Path) -> int:
    """Captions' words → raw.words.json ([{"w","s","e"}])."""
    out = []
    for x in body.get("words") or []:
        if isinstance(x, dict) and x.get("w") is not None:
            out.append({"w": str(x["w"]), "s": float(x["s"]), "e": float(x["e"])})
        elif isinstance(x, (list, tuple)) and len(x) >= 3:
            out.append({"w": str(x[2]), "s": float(x[0]), "e": float(x[1])})
    out.sort(key=lambda w: w["s"])
    (work / "raw.words.json").write_text(json.dumps(out, ensure_ascii=False))
    if body.get("text"):
        (work / "raw.txt").write_text(str(body["text"]), encoding="utf-8")
    return len(out)


def pixabay_search(q: str, key: str, n=3) -> list[dict]:
    """Vertical videos first, then photos. Pixabay asks for a 24 h cache; jobs are one-offs, so each query runs once."""
    hits = []
    try:
        r = requests.get("https://pixabay.com/api/videos/", params={"key": key, "q": q[:100], "per_page": 10, "safesearch": "true"}, timeout=20)
        for h in (r.json().get("hits") or []) if r.ok else []:
            v = (h.get("videos") or {})
            best = next((v[k] for k in ("large", "medium", "small") if (v.get(k) or {}).get("url")), None)
            if best and best.get("height", 0) > best.get("width", 1):
                hits.append({"kind": "video", "url": best["url"], "tags": h.get("tags", ""), "page": h.get("pageURL", ""),
                             "w": best.get("width"), "h": best.get("height"), "dur": h.get("duration"), "query": q})
        if len(hits) < n:
            r = requests.get("https://pixabay.com/api/", params={"key": key, "q": q[:100], "per_page": 10, "orientation": "vertical",
                                                                 "image_type": "all", "safesearch": "true"}, timeout=20)
            for h in (r.json().get("hits") or []) if r.ok else []:
                hits.append({"kind": h.get("type", "photo"), "url": h.get("largeImageURL") or h.get("webformatURL"), "tags": h.get("tags", ""),
                             "page": h.get("pageURL", ""), "w": h.get("imageWidth"), "h": h.get("imageHeight"), "query": q})
    except Exception:
        pass
    return hits[:n]


def gather(body: dict, work: Path, log) -> dict:
    A = work / "assets"
    (A / "refs").mkdir(parents=True, exist_ok=True)
    (A / "stock").mkdir(parents=True, exist_ok=True)
    found = {"sites": [], "refs": [], "stock": []}
    links = [l.strip() for l in (body.get("links") or []) if isinstance(l, str) and re.match(r"https?://", l.strip())][:12]
    hf = hf_cmd()
    for i, url in enumerate(links):
        cli_ai.check_cancel()
        ext = Path(urlparse(url).path).suffix.lower()
        try:
            if "drive.google.com" in url or "docs.google.com" in url:
                from .transcribe import fetch_drive
                dest = A / "refs" / f"ref{i + 1:02d}"
                name = fetch_drive(url, dest, log)
                final = dest.with_suffix(Path(name).suffix or ".mp4")
                dest.rename(final)
                found["refs"].append({"file": f"assets/refs/{final.name}", "from": url})
                log(f"✓ reference from Drive: {name}")
            elif ext in MEDIA_EXT:
                f = _download(url, A / "refs" / f"ref{i + 1:02d}{ext}")
                found["refs"].append({"file": f"assets/refs/{f.name}", "from": url})
                log(f"✓ reference file: {urlparse(url).netloc}{urlparse(url).path[-40:]}")
            else:
                out = A / f"site_{i + 1:02d}"
                log(f"reading {urlparse(url).netloc} for context, images and colours…")
                r = _run(hf + ["capture", url, "--json", "-o", str(out), "--skip-vision", "--timeout", "60s"], work, timeout=420)
                ok = r.returncode == 0 and not (out / "BLOCKED.md").exists()
                if not ok:
                    shutil.rmtree(out, ignore_errors=True)
                    r = _run([sys.executable, str(SKILL / "scripts" / "fetch_assets.py"), "site", url, "-o", str(out)], work, timeout=300)
                    ok = r.returncode == 0 and out.exists()
                if ok:
                    n = sum(1 for p in out.rglob("*") if p.suffix.lower() in MEDIA_EXT)
                    found["sites"].append({"dir": f"assets/{out.name}", "from": url, "images": n})
                    log(f"✓ {urlparse(url).netloc}: {n} images and the page text")
                else:
                    log(f"⚠ couldn't read {urlparse(url).netloc} — skipped")
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ {urlparse(url).netloc}: {str(e)[:140]} — skipped")
    # Pixabay: what the dashboard picked + more searches here when this computer has the key
    stock = [s for s in (body.get("stock") or []) if isinstance(s, dict) and re.match(r"https://(cdn\.)?pixabay\.com/", str(s.get("url") or ""))]
    key = pixabay_key()
    if key and body.get("pixabay", True) and not body.get("picked"):   # the team picked its assets by hand: use exactly those
        extra = [q for q in (body.get("queries") or []) if isinstance(q, str)][:8]
        have = {s.get("query") for s in stock}
        for q in extra:
            if q not in have and len(stock) < 30:
                stock += pixabay_search(q, key)
                time.sleep(0.4)
    seen = set()
    for s in stock[:30]:
        if s["url"] in seen:
            continue
        seen.add(s["url"])
        ext = Path(urlparse(s["url"]).path).suffix.lower() or (".mp4" if s.get("kind") == "video" else ".jpg")
        name = f"{len(found['stock']) + 1:02d}-{s.get('kind', 'media')}-{_slug(str(s.get('tags') or s.get('query') or ''), 30)}{ext}"
        try:
            _download(s["url"], A / "stock" / name, 120)
            found["stock"].append({"file": f"assets/stock/{name}", "kind": s.get("kind"), "tags": s.get("tags", ""), "query": s.get("query", ""),
                                   "w": s.get("w"), "h": s.get("h"), "dur": s.get("dur"), "pixabay": s.get("page", ""),
                                   "moment": s.get("moment", ""), "at": s.get("at")})
        except cli_ai.Cancelled:
            raise
        except Exception:
            pass
    (A / "stock" / "stock.json").write_text(json.dumps(found["stock"], indent=1, ensure_ascii=False))
    if stock:
        log(f"✓ {len(found['stock'])} Pixabay clips and images downloaded" + ("" if key else " (picked in the dashboard)"))
    elif not key:
        log("Pixabay: no key on this computer and none picked in the dashboard — stock comes from the skill's B-roll library only")
    return found


EDIT_KINDS = {"reel": ("Make Reel", "reel-edit.md"), "ad": ("Edit Ad", "ad-edit.md"), "event": ("Event Edit", "event-edit.md")}
OPT_NAMES = {"content": "Content type", "offer": "Offer / product", "goal": "Goal", "length": "Target length", "cta": "CTA text",
             "event": "Event name", "etype": "Event type", "when": "Date & time", "where": "Where", "register": "How to register"}


def edit_kind(body: dict) -> str:
    k = str(body.get("edit_kind") or "").lower()
    return k if k in EDIT_KINDS else ""


def brief(body: dict, work: Path, found: dict, n_words: int, dur: float):
    kind = edit_kind(body)
    lines = [f"# Edit request: {body.get('title') or 'Untitled'}", "",
             f"- Video: raw.mp4 ({dur:.1f} s), face track raw.faces.json, transcript raw.words.json ({n_words} words) and raw.txt",
             f"- Style: {body.get('style') or 'auto'} (auto = you choose: Kallaway for explainers, Premium for talking-head/story)",
             f"- Brand accent: {body.get('accent') or ('from the footage unless the context names a colour' if kind == 'reel' else 'green #00C16A unless the context says otherwise')}",
             f"- Render: {body.get('render') or 'local'} (the runner renders after you finish)", ""]
    if kind:
        name, ref = EDIT_KINDS[kind]
        opts = body.get("edit_opts") if isinstance(body.get("edit_opts"), dict) else {}
        lines += [f"## Edit type: {name}", f"Follow .claude/skills/viral-video-editor/references/{ref} — its structure and rules come before the style guide."]
        lines += [f"- {OPT_NAMES.get(k, k)}: {str(v).strip()[:300]}" for k, v in opts.items() if str(v or "").strip()] + [""]
    if body.get("prompt"):
        lines += ["## What the team wants (follow this first)", str(body["prompt"]).strip(), ""]
    if body.get("context"):
        lines += ["## Context", str(body["context"]).strip(), ""]
    if found["sites"]:
        lines += ["## Pages captured (text, images, colours inside each folder)"] + [f"- {s['dir']}/ ← {s['from']} ({s['images']} images)" for s in found["sites"]] + [""]
    if found.get("team"):
        lines += ["## The team's own B-roll files (use these first, wherever they show what is said)"] + [f"- {f}" for f in found["team"]] + [""]
    if found["refs"]:
        lines += ["## Reference B-roll from the team (use them, or match their look)"] + [f"- {r['file']} ← {r['from']}" for r in found["refs"]] + [""]
    if found["stock"]:
        lines += ["## Pixabay stock (free to use; see assets/stock/stock.json)"] + [
            f"- {s['file']} · {s['kind']} · {s.get('w')}×{s.get('h')}{' · ' + str(s['dur']) + 's' if s.get('dur') else ''} · tags: {s['tags']} · searched: {s['query']}"
            + (f" · picked for: {s['moment']}" if s.get('moment') else "") + (f" (at {s['at']} s)" if s.get('at') not in (None, '') else "") for s in found["stock"]] + [""]
    words = json.loads((work / "raw.words.json").read_text())
    text = str(body.get("text") or "").strip() or " ".join(w["w"] for w in words)
    lines += ["## Transcript", text]
    (work / "brief.md").write_text("\n".join(lines), encoding="utf-8")


def plan_prompt(py: str) -> str:
    return (
        "You are editing a short-form video, unattended, for the team's Creator Studio dashboard. Nobody will answer questions.\n"
        "Use the viral-video-editor skill: read .claude/skills/viral-video-editor/SKILL.md and the references it points to "
        "(lessons-learned.md and plan-schema.md first; if brief.md has an 'Edit type', read that edit-type file next "
        "(reel-edit.md, ad-edit.md or event-edit.md) and follow its structure; then the style guide you choose).\n"
        "Inputs in this folder: brief.md (the request — follow its 'What the team wants' first), raw.mp4 + raw.faces.json, "
        "raw.words.json + raw.txt, assets/ (stock/ with stock.json, refs/, site_*/ captures).\n"
        "1. Read brief.md and the whole transcript. Look at the stock, reference and site images you may use.\n"
        "2. Write notes.md (style chosen and why, beat sheet) and plan.json in this folder. Paths are relative to this folder. "
        "aroll.src = raw.mp4, words = raw.words.json. Use real assets from assets/ wherever they show what is said; "
        "for B-roll scenes prefer assets/stock and assets/refs.\n"
        f"3. Run: {py} .claude/skills/viral-video-editor/scripts/plan_to_hf.py plan.json -o project --check — fix plan.json until "
        "it has no errors (warnings about file size or density are fine).\n"
        f"4. Run: {py} .claude/skills/viral-video-editor/scripts/plan_to_hf.py plan.json -o project --snapshot <5-6 times spread over the video> "
        "and LOOK at project/snapshots/contact-sheet.jpg. Fix anything wrong (face cut off, text over the face, empty scenes, unreadable text), "
        "then snapshot again.\n"
        "Do NOT render the video — the runner renders it after you finish. Finish with a two-line summary."
    )


def run(body: dict, job: dict, log, set_step, remember) -> dict:
    st = ready()
    if not st["ok"]:
        raise EditError(st["why"] or "This computer can't do video edits yet.")
    title = re.sub(r'[\\/:*?"<>|\n]+', " ", str(body.get("title") or "Edit")).strip()[:50] or "Edit"
    out_root = Path(body.get("out") or (Path.home() / "Movies" / "Creator Studio Edits"))
    work = out_root / f"{time.strftime('%Y-%m-%d %H%M')} {title}"
    work.mkdir(parents=True, exist_ok=True)
    job["out_dir"] = str(work)
    os.environ["HYPERFRAMES_BIN"] = json.dumps(hf_cmd())
    os.environ.setdefault("HYPERFRAMES_TELEMETRY", "0")
    if pixabay_key():
        os.environ["PIXABAY_API_KEY"] = pixabay_key()
    py = sys.executable

    set_step(0)
    src = get_video(body, work, log)
    pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True)
    dur = float(pr.stdout.strip() or 0)
    log(f"✓ video ready · {dur:.1f} s")

    set_step(1)
    n = words_file(body, work)
    if not n:                       # Editing Studio sends just the clip: write the words down here
        from .transcribe import local_transcribe, norm_settings, TranscribeError
        log("writing down every word with the on-device speech model (the first time it downloads about 1.6 GB)…")
        try:
            res = local_transcribe(src, dur, norm_settings({"output": body.get("output") or "auto", "context": body.get("context") or "", "verify": False}), log)
        except TranscribeError as e:
            raise EditError(str(e))
        body["words"] = [w for sg in res["segments"] for w in (sg.get("words") or [])]
        body["text"] = body.get("text") or " ".join(sg["text"] for sg in res["segments"])
        n = words_file(body, work)
        if not n:
            raise EditError("No speech found in the video — Reels edits are timed to the speaker's words.")
    log(f"✓ transcript: {n} words")
    r = _run([py, str(SKILL / "scripts" / "face_track.py"), str(src)], work, timeout=900)
    log("✓ face tracked — every speaker shot is framed around it" if (work / "raw.faces.json").exists() else "⚠ no face found — static framing")

    set_step(2)
    found = gather(body, work, log)
    team = []
    if body.get("assets"):                     # the team's own B-roll files from Editing Studio
        from .sbads import get_file
        specs = [a for a in body["assets"] if isinstance(a, dict)][:40]
        for k, a in enumerate(specs):
            cli_ai.check_cancel()
            try:
                f = get_file(a, work / "assets" / "team", f"broll-{k + 1:02d}", f"asset {k + 1} of {len(specs)}", log)
                team.append(f.relative_to(work).as_posix())
            except cli_ai.Cancelled:
                raise
            except Exception as e:
                log(f"⚠ asset {k + 1}: {str(e)[:140]} — skipped")
        if team:
            log(f"✓ {len(team)} B-roll file{'s' if len(team) != 1 else ''} from the team")
    found["team"] = team
    brief(body, work, found, n, dur)

    set_step(3)
    sk = work / ".claude" / "skills" / "viral-video-editor"
    shutil.rmtree(sk, ignore_errors=True)
    shutil.copytree(SKILL, sk, ignore=shutil.ignore_patterns("examples", "__pycache__"))
    log("Claude Code is planning the edit with the viral-video-editor skill (takes a few minutes)…")
    reply = cli_ai.claude_tools(plan_prompt(py), work, "Read,Write,Edit,Bash,Glob,Grep,Skill", max_turns=90, timeout=3600, purpose="video edit plan")
    if not (work / "plan.json").exists():
        raise EditError("Claude didn't write a plan — " + (reply or "no reply")[:200])
    plan = json.loads((work / "plan.json").read_text())
    log(f"✓ plan: {len(plan.get('scenes', []))} scenes · {plan.get('theme', {}).get('style', '?')} style")

    set_step(4)
    for attempt in range(2):
        r = _run([py, str(SKILL / "scripts" / "plan_to_hf.py"), "plan.json", "-o", "project"], work, timeout=600)
        if r.returncode != 0:
            err = r.stdout[-1500:]
        else:
            c = _run(hf_cmd() + ["check", "--json"], work / "project", timeout=900)
            try:
                rep = json.loads(c.stdout[c.stdout.find("{"):])
            except Exception:
                rep = {"ok": c.returncode == 0}
            errs = [f for k in ("lint", "runtime") for f in (rep.get(k) or {}).get("findings", []) if f.get("severity") == "error"]
            if not errs:
                log("✓ HyperFrames check passed")
                break
            err = json.dumps([{"code": f.get("code"), "message": f.get("message"), "file": f.get("sourceFile")} for f in errs[:12]])
        if attempt:
            raise EditError("The edit still has errors after a fix round: " + err[:300])
        log("Fixing what the check found…")
        cli_ai.claude_tools("The HyperFrames build/check of plan.json failed with:\n" + err +
                            f"\nFix plan.json (see .claude/skills/viral-video-editor/references/plan-schema.md), then re-run "
                            f"{py} .claude/skills/viral-video-editor/scripts/plan_to_hf.py plan.json -o project --check until it's clean. Don't render.",
                            work, "Read,Write,Edit,Bash,Glob,Grep", max_turns=30, timeout=1200, purpose="video edit fix")

    set_step(5)
    if body.get("review"):
        from . import review
        log("Making small previews of the video and every asset for your check…")
        ans = review.wait(job, review.reel_payload(work, remember, log), log,
                          draft=lambda pl: review.start_draft(job, work / "project", work / "review", pl, remember, log))
        changed = review.reel_apply(work, ans, log)
        changed = review.take_caption_pack(work, ans, log, "reel") or changed
        if changed:
            r = _run([py, str(SKILL / "scripts" / "plan_to_hf.py"), "plan.json", "-o", "project", "--check"], work, timeout=900)
            if r.returncode != 0:
                log("Fixing what your changes broke…")
                cli_ai.claude_tools("The team changed plan.json / raw.words.json in their check (keep their choices). The HyperFrames "
                                    "build/check now fails with:\n" + r.stdout[-1500:] + f"\nFix it with the smallest change, then re-run {py} "
                                    ".claude/skills/viral-video-editor/scripts/plan_to_hf.py plan.json -o project --check until it's clean. Don't render.",
                                    work, "Read,Write,Edit,Bash,Glob,Grep", max_turns=30, timeout=1200, purpose="video edit fix")
            plan = json.loads((work / "plan.json").read_text())
        else:
            log("✓ rendering the edit as planned")

    set_step(6)
    mode = "cloud" if body.get("render") == "cloud" else "local"
    final = work / f"{_slug(title, 40)}.mp4"
    if mode == "local" and not (HOME / "hf-browser.ok").exists():
        log("Getting the HyperFrames render browser ready (one time)…")
        if _run(hf_cmd() + ["browser", "ensure"], work, timeout=900).returncode == 0:
            HOME.mkdir(parents=True, exist_ok=True)
            (HOME / "hf-browser.ok").touch()
    log("Rendering on HeyGen's cloud (uses HyperFrames credits)…" if mode == "cloud" else f"Rendering on this computer with HyperFrames (free) — about {max(1, round(dur / 15))}–{max(2, round(dur / 6))} min…")
    env = None
    if mode == "cloud" and heygen_key():
        env = {**os.environ, "HEYGEN_API_KEY": heygen_key()}   # the team's HeyGen key (never logged)
    r = _run([py, str(SKILL / "scripts" / "plan_to_hf.py"), "plan.json", "-o", "project", "--render", mode, "--output", str(final)],
             work, log=log, timeout=3 * 3600, env=env)
    if r.returncode != 0 or not final.exists():
        tail = r.stdout.strip().splitlines()[-3:]
        hint = " — the HeyGen key was refused or is missing: Admin → Cloud rendering (HeyGen) → save the key, then open the dashboard on this machine once" if mode == "cloud" and re.search(r"auth|401|sign", r.stdout, re.I) else ""
        raise EditError("Render failed: " + " ".join(tail)[:300] + hint)
    mb = final.stat().st_size / 1e6
    log(f"✓ rendered {final.name} · {mb:.1f} MB")
    if body.get("review"):
        from . import review
        final = review.burn_caption_pack(work, final, log)   # captions styled in the caption editor, when you made them there

    set_step(7)
    prev = work / "preview.mp4"
    kbps = max(300, int(12 * 8000 / max(dur, 1)) - 96)        # keeps the preview under ~12 MB so it reaches phones
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-vf", "scale=720:-2", "-c:v", "libx264", "-preset", "veryfast",
          "-b:v", f"{min(kbps, 2500)}k", "-maxrate", f"{min(kbps, 2500)}k", "-bufsize", f"{2 * min(kbps, 2500)}k",
          "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(prev)], work, timeout=1800)
    import uuid
    vid, pid = uuid.uuid4().hex[:10], uuid.uuid4().hex[:10]
    remember(vid, final)
    res = {"video": {"id": vid, "name": final.name, "mb": round(mb, 1)}, "duration": round(dur, 1),
           "scenes": len(plan.get("scenes", [])), "style": plan.get("theme", {}).get("style", ""), "render": mode,
           "assets": {k: len(v) for k, v in found.items() if isinstance(v, list)}, "saved_to": str(work)}
    if prev.exists():
        remember(pid, prev)
        res["preview"] = {"id": pid, "name": prev.name}
    log(f"✓ saved in {work}")
    return res
