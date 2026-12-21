"""B-roll Lab → SB Ads: a talking clip + real assets (+ a link to read) → a finished 9:16 ad, made with a skill.

Runs on whichever computer takes the job: this computer's runner or the team's Studio device.
  1. Get the clip      this computer's upload, the dashboard's git blob pieces, or a Google Drive link
  2. Assets            the same ways, or direct links. The link (a web page, a Drive folder or file, or a media file)
                       is read for context; its images become assets, all of them when the team sent none
  3. Words & sheets    the skill's prep: silences cut, word-timed transcript, contact sheets of every asset
  4. Plan              Claude Code + the SB Ads skill write plan.json (and animations), running build until clean
  5. Build & check     the skill's build + HyperFrames check, with one fix round
  6. Render            the skill's render (sound mastered to -10 LUFS), then Claude checks the final contact sheet
                       once; when it fixes something, one more check + render
  7. Deliver           a light preview for phones, the contact sheet and the full file (Movies/Creator Studio Ads)
Any other skill shown as a B-roll option (Settings → Skills) runs steps 1-2, then Claude Code follows that skill end
to end and leaves an .mp4 in out/.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import cli_ai, edit, review, skills
from .edit import EditError, _download, _run, _slug

SKILL_ID = "sb-ads"
STEPS = ["Get the clip", "Assets", "Words & sheets", "Plan (Claude + SB Ads)", "Build & check", "Your check", "Render", "Deliver"]
SKILL_STEPS = ["Get the clip", "Assets", "Claude + skill", "Deliver"]
SKILL_RV_STEPS = ["Get the clip", "Assets", "AI plans with the skill", "Your check", "AI renders", "Deliver"]   # with "Let me check the timeline first"
VID = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMG = {".png", ".jpg", ".jpeg", ".webp"}
AUD = {".mp3", ".wav", ".m4a"}
INCOMING = Path.home() / ".creator-studio" / "incoming"
CAPS = {"en": "English", "hinglish": "Hinglish, written in Latin letters", "none": "none (captions off)"}
MAX_ASSETS = 40


class AdError(EditError):
    pass


# ------------------------------------------------------------------ what this computer has
def _sfx() -> bool:
    """The media-use skill's sound effects (whoosh / pop / typing), wherever the HyperFrames skills are installed."""
    rel = "media-use/audio/assets/sfx"
    home = Path.home()
    for base in (home / ".claude" / "skills", home / ".agents" / "skills", home / ".codex" / "skills"):
        if (base / rel).is_dir():
            return True
    for base in (home / ".claude" / "plugins", home / ".codex" / "plugins"):
        if base.is_dir():
            for depth in range(5):
                if any(p.is_dir() for p in base.glob("*/" * depth + "skills/" + rel)):
                    return True
    return False


def ready() -> dict:
    """What /health reports: can this computer make SB Ads?"""
    nv = edit.node_version()
    node_ok = nv >= (22, 19, 0)
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    claude = any(cli_ai.installed().get(p) for p in ("claude", "codex"))   # the run uses the AI picked for it: Claude Code or Codex
    asr = importlib.util.find_spec("faster_whisper") is not None or bool(shutil.which("whisper-cli"))
    why = ("" if node_ok and ff and claude and asr else
           "Neither Claude Code nor Codex is installed on this computer — Settings → AI CLIs shows the one-line install" if not claude else
           "Node.js 22.19 or newer is missing — restart the runner once (it installs it), or `brew install node`" if not node_ok else
           "FFmpeg is missing — Mac: brew install ffmpeg · Windows: winget install Gyan.FFmpeg" if not ff else
           "The speech model isn't installed yet — restart the runner once so it updates")
    return {"ok": node_ok and ff and claude and asr, "why": why, "node": ".".join(map(str, nv)), "sfx": _sfx(),
            "skill": skills.find(SKILL_ID) is not None}


# ------------------------------------------------------------------ files from the dashboard
def _clean(name: str, fallback: str) -> str:
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", Path(str(name or "")).name).strip(" .")[:120]
    return n or fallback


def _uniq(folder: Path, name: str) -> Path:
    p = folder / name
    k = 2
    while p.exists():
        p = folder / f"{Path(name).stem}-{k}{Path(name).suffix}"
        k += 1
    return p


def get_file(spec: dict, folder: Path, fallback: str, what: str, log, name: str | None = None) -> Path:
    """One file the dashboard sent: this computer's upload, git blob pieces, a Drive link or a direct link."""
    from .transcribe import TranscribeError, fetch_drive, fetch_upload
    if not isinstance(spec, dict):
        raise AdError(f"{what}: the dashboard sent nothing usable")
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name if name else _uniq(folder, _clean(spec.get("name"), fallback))
    try:
        if spec.get("local_id"):
            lid = str(spec["local_id"])
            d = INCOMING / lid
            src = next((p for p in sorted(d.glob("*")) if p.is_file()), None) if re.fullmatch(r"[a-f0-9]{12}", lid) and d.is_dir() else None
            if not src:
                raise AdError(f"{what} isn't on this computer any more — add it again")
            shutil.move(str(src), str(dest))
            shutil.rmtree(d, ignore_errors=True)
        elif spec.get("blobs"):
            log(f"getting {what} ({len(spec['blobs'])} piece{'s' if len(spec['blobs']) > 1 else ''})")
            fetch_upload(list(spec["blobs"]), str(spec.get("repo") or ""), dest, log)
        elif spec.get("drive"):
            log(f"downloading {what} from Google Drive")
            real = fetch_drive(str(spec["drive"]), dest, log)
            if not name and Path(real).suffix and dest.suffix.lower() != Path(real).suffix.lower():
                final = _uniq(folder, _clean(real, fallback))
                dest.rename(final)
                dest = final
        elif re.match(r"https?://", str(spec.get("url") or "")):
            _download(str(spec["url"]), dest, 600)
        else:
            raise AdError(f"{what} came without a file")
    except TranscribeError as e:
        raise AdError(f"{what}: {e}")
    if not dest.exists() or dest.stat().st_size == 0:
        raise AdError(f"{what} arrived empty — add it again")
    return dest


def get_clip(body: dict, job_dir: Path, log) -> Path:
    v = body.get("video") or {}
    ext = Path(str(v.get("name") or "")).suffix.lower()
    src = get_file(v, job_dir, "speaker.mp4", "the talking clip", log, name="speaker" + (ext if ext in VID else ".mp4"))
    if src.suffix.lower() != ".mp4":                    # one predictable container for prep
        mp4 = job_dir / "speaker.mp4"
        r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(mp4)], job_dir, timeout=600)
        if r.returncode != 0:
            r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                      "-c:a", "aac", "-b:a", "256k", str(mp4)], job_dir, timeout=3600)
        if r.returncode != 0 or not mp4.exists():
            raise AdError("Couldn't read the talking clip — export it as an .mp4 or .mov and add it again.")
        src.unlink(missing_ok=True)
        src = mp4
    return src


def _probe(f: Path) -> dict:
    try:
        j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(f)],
                                      capture_output=True, text=True, timeout=60).stdout or "{}")
    except Exception:
        return {}
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    return {"dur": float((j.get("format") or {}).get("duration") or 0), "w": v.get("width"), "h": v.get("height"),
            "audio": any(s.get("codec_type") == "audio" for s in j.get("streams", []))}


# ------------------------------------------------------------------ the link: a page, a Drive folder / file, or a media file
def _drive_folder(url: str, folder: Path, cap: int, log) -> int:
    """Images and videos in a Drive folder (this computer's Drive connection), newest first."""
    from . import drive_live
    from .transcribe import fetch_drive
    fid = drive_live.file_id(url)
    meta = drive_live._get(fid)
    folder.mkdir(parents=True, exist_ok=True)
    if meta.get("mimeType") != "application/vnd.google-apps.folder":
        fetch_drive(url, _uniq(folder, _clean(meta.get("name") or "", "drive-file")), log)
        return 1
    params = {"q": f"'{fid}' in parents and trashed = false and (mimeType contains 'image/' or mimeType contains 'video/')",
              "fields": "files(id,name,mimeType,size)", "pageSize": 200, "orderBy": "modifiedTime desc",
              "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
    r = requests.get(drive_live.API, params=params, headers=drive_live._auth(), timeout=30)
    r.raise_for_status()
    n = 0
    for f in r.json().get("files", [])[:cap]:
        if Path(f["name"]).suffix.lower() not in VID | IMG or int(f.get("size") or 0) > 800 * 1024 * 1024:
            continue
        cli_ai.check_cancel()
        try:
            fetch_drive(f"https://drive.google.com/file/d/{f['id']}/view", _uniq(folder, _clean(f["name"], "drive-file")), lambda m: None)
            n += 1
        except Exception as e:
            log(f"⚠ {f['name']}: {str(e)[:100]} — skipped")
    return n


def _page_images(src: Path, folder: Path, cap: int) -> int:
    """The biggest distinct images a page capture found (logos and icons left out), copied into the assets."""
    from PIL import Image
    seen, found = set(), []
    for p in src.rglob("*"):
        if p.suffix.lower() not in IMG or not p.is_file() or p.stat().st_size < 15_000:
            continue
        try:
            with Image.open(p) as im:
                w, h = im.size
        except Exception:
            continue
        if min(w, h) < 360:
            continue
        digest = hashlib.sha1(p.read_bytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        found.append((w * h + (10 ** 9 if "screenshot" in p.name.lower() else 0), p))
    folder.mkdir(parents=True, exist_ok=True)
    for _, p in sorted(found, reverse=True)[:cap]:
        shutil.copy(p, _uniq(folder, _clean(p.name, "page-image.jpg")))
    return min(len(found), cap)


def read_link(url: str, job_dir: Path, have_assets: int, log) -> dict:
    """Read the link the team gave: page text for Claude, images as assets (all of them when no assets came)."""
    info = {"url": url, "kind": "", "images": 0, "page": ""}
    if not re.match(r"https?://", url or ""):
        return info
    host = urlparse(url).netloc
    cap = 6 if have_assets >= 3 else 20
    adir = job_dir / "assets" / "from-link"
    try:
        if re.search(r"(drive|docs)\.google\.com", host):
            info["kind"] = "drive"
            log("reading the Drive link for assets…")
            info["images"] = _drive_folder(url, adir, cap, log)
            log(f"✓ {info['images']} file{'s' if info['images'] != 1 else ''} from Drive")
        elif Path(urlparse(url).path).suffix.lower() in VID | IMG:
            info["kind"] = "file"
            adir.mkdir(parents=True, exist_ok=True)
            _download(url, _uniq(adir, _clean(Path(urlparse(url).path).name, "linked-file")), 600)
            info["images"] = 1
            log(f"✓ downloaded the linked file from {host}")
        else:
            info["kind"] = "page"
            out = job_dir / "work" / "page"
            shutil.rmtree(out, ignore_errors=True)
            log(f"reading {host} — page text, screenshots and images…")
            r = _run(edit.hf_cmd() + ["capture", url, "--json", "-o", str(out), "--skip-vision", "--timeout", "60s"], job_dir, timeout=420)
            ok = r.returncode == 0 and out.exists() and not (out / "BLOCKED.md").exists()
            fetcher = edit.SKILL / "scripts" / "fetch_assets.py"
            if not ok and fetcher.exists():
                shutil.rmtree(out, ignore_errors=True)
                r = _run([sys.executable, str(fetcher), "site", url, "-o", str(out)], job_dir, timeout=300)
                ok = r.returncode == 0 and out.exists()
            if ok:
                info["page"] = "work/page"
                info["images"] = _page_images(out, adir, cap)
                log(f"✓ {host}: page text + {info['images']} image{'s' if info['images'] != 1 else ''} added to the assets")
            else:
                log(f"⚠ couldn't read {host} here — Claude reads the page itself while planning")
    except cli_ai.Cancelled:
        raise
    except Exception as e:
        log(f"⚠ the link ({host}): {str(e)[:140]} — Claude reads it itself while planning")
    return info


# ------------------------------------------------------------------ progress while Claude works
class _Watch:
    """While Claude Code works (it prints nothing until it's done), say what appears in the job folder."""

    def __init__(self, job_dir: Path, log):
        self.d, self.log, self.stop = job_dir, log, threading.Event()
        self.seen: dict = {}

    def _tick(self, quiet=False):
        say = (lambda m: None) if quiet else self.log
        for rel in ("plan.json", "project/index.html"):
            p = self.d / rel
            if p.exists():
                m = p.stat().st_mtime
                if self.seen.get(rel) != m:
                    first = rel not in self.seen
                    self.seen[rel] = m
                    say(f"   Claude {'wrote' if first else 'updated'} plan.json" if rel == "plan.json" else "   Claude ran a build")
        anims = sorted(p.name for p in (self.d / "anims").glob("*.html")) if (self.d / "anims").is_dir() else []
        new = [a for a in anims if a not in self.seen.get("anims", [])]
        if new:
            self.seen["anims"] = anims
            say(f"   Claude designed {', '.join(new[:4])}{'…' if len(new) > 4 else ''}")
        outs = sorted(p.name for p in (self.d / "out").rglob("*.mp4")) if (self.d / "out").is_dir() else []
        if outs and outs != self.seen.get("out"):
            self.seen["out"] = outs
            say(f"   Claude rendered {outs[-1]}")

    def _loop(self):
        while not self.stop.wait(10):
            try:
                self._tick()
            except Exception:
                pass

    def __enter__(self):
        try:
            self._tick(quiet=True)          # what is already there isn't news
        except Exception:
            pass
        threading.Thread(target=self._loop, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.stop.set()


# ------------------------------------------------------------------ prompts
def _brief(body: dict, link: dict, n_assets: int, music: bool) -> str:
    cta = body.get("cta") if isinstance(body.get("cta"), dict) else {}
    lines = [f"- What the ad is for: {str(body.get('context') or '').strip()[:2000] or '(not given: work it out from the clip, the assets and the link)'}"]
    if link.get("url"):
        lines.append(f"- Link the team gave: {link['url']}" + (f" (already read into {link['page']}/: page text, screenshots, images)" if link.get("page") else "")
                     + (f"; {link['images']} of its images/files are in assets/from-link/" if link.get("images") else "")
                     + ". You may open it and the pages it links to with WebFetch for facts; on-screen facts still need to come from the clip, the assets or this page.")
    lines.append(f"- Assets: {n_assets} file{'s' if n_assets != 1 else ''} in assets/ (see work/assets.json and work/sheets/)" if n_assets else
                 "- Assets: none were sent. Use what came from the link; animate the rest with the skill's built-in kinds or your own anims/*.html. Never fake proof.")
    lines.append(f"- Captions: {CAPS.get(str(body.get('captions') or 'en'), CAPS['en'])}")
    lines.append(f"- Red top banner: {body['banner']!r} (`|` breaks the line)" if str(body.get("banner") or "").strip() else "- Red top banner: none")
    btn = str(cta.get("button") if cta.get("button") is not None else "REGISTER NOW")
    lines.append(f"- CTA: button {btn!r}" + (f", sub line {str(cta.get('sub'))!r}" if str(cta.get("sub") or "").strip() else "") + ("" if btn else " (empty: no button, no arrows)"))
    lines.append("- Music: music file is in the job folder" if music else "- Music: none")
    if str(body.get("notes") or "").strip():
        lines.append(f"- Also from the team: {str(body['notes']).strip()[:1500]}")
    return "\n".join(lines)


def plan_prompt(py: str, body: dict, link: dict, n_assets: int, music: bool, prep_out: str) -> str:
    K = f'"{py}" .claude/skills/sb-ads/scripts/sb_ads.py'
    return f"""You are making one finished SB Ads video with the SB Ads skill, start to finish, with nobody to ask: the team is not watching this run.

Read .claude/skills/sb-ads/SKILL.md completely, then .claude/skills/sb-ads/references/plan.md, and LOOK at every image in .claude/skills/sb-ads/references/frames/ before you plan. .claude/skills/sb-ads/examples/9dec_reel/ is a full worked example.

This folder is the job folder: speaker.mp4, assets/, music if any. Step 1 of the skill's workflow (prep) has already run:
work/words.json (word times), work/speaker_sheet.jpg, work/sheets/*.jpg (one per video asset), work/assets.json.
The script is: {K}   (run it from this folder, with "." as the job)

Prep said:
{prep_out[-3500:]}

The brief from the team:
{_brief(body, link, n_assets, music)}

Do steps 2, 3 and 5 of the skill's workflow:
1. Look at work/speaker_sheet.jpg (set face) and every sheet in work/sheets/, and the images in assets/.
2. Write plan.json (and anims/*.html for your own animations) following the skill's rules exactly.
3. Run {K} build .  and fix every error; weigh every note. Repeat until build is clean.
Do NOT render and do NOT run check: the runner does both after you.
Skip step 4 (no approval stop). Where the skill says to ask the user (unclear speech, missing proof, caption language), decide yourself: keep the speaker on screen, never invent words, numbers or proof, and list it under NOTES.

Reply at the end with:
SCENES: one short line per scene (time, words, visual, real or animated)
NOTES: what the team should check or supply (unclear words, proof without a real asset, anything you guessed). "none" if nothing."""


def fix_prompt(py: str, err: str) -> str:
    K = f'"{py}" .claude/skills/sb-ads/scripts/sb_ads.py'
    return (f"The SB Ads build in this folder failed this check:\n{err[-3000:]}\n\nFix plan.json or the anims/*.html file it points to "
            f"(rules: .claude/skills/sb-ads/SKILL.md and references/plan.md), then run {K} build . until it is clean. "
            f"Don't render. Reply with one line saying what you changed.")


def review_prompt(py: str) -> str:
    K = f'"{py}" .claude/skills/sb-ads/scripts/sb_ads.py'
    return f"""The SB Ads video in this folder has rendered. Step 6 of .claude/skills/sb-ads/SKILL.md: LOOK at work/final_sheet.jpg (stills of the finished ad, labelled with scene and time) next to plan.json.
Check: no text over the face · tags and icons land on their words · the demo moment matches the line · spelling · every proof shot is real · the CTA is readable · nothing covered or cropped.
If everything is right, change nothing and reply exactly: OK
If something is wrong, fix plan.json (or anims/*.html), run {K} build . until clean (don't render), and reply: FIXED: <one line per fix>"""


# ------------------------------------------------------------------ the SB Ads run
def _job_dir(body: dict, root_name: str) -> tuple[Path, str]:
    title = re.sub(r'[\\/:*?"<>|\n]+', " ", str(body.get("title") or "SB Ad")).strip()[:50] or "SB Ad"
    base = Path.home() / ("Videos" if platform.system() == "Windows" else "Movies") / root_name
    d = base / f"{time.strftime('%Y-%m-%d-%H%M')}-{_slug(title, 40)}"
    k = 2
    while d.exists():
        d = base / f"{time.strftime('%Y-%m-%d-%H%M')}-{_slug(title, 40)}-{k}"
        k += 1
    d.mkdir(parents=True)
    return d, title


def _install_skill(sid: str, job_dir: Path, log) -> Path:
    skills.ensure([sid], log)
    src = skills.find(sid)
    if not src:
        raise AdError(f"The skill “{sid}” isn't on this computer and couldn't be fetched from GitHub — check the internet and try again.")
    dst = job_dir / ".claude" / "skills" / sid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return dst


def _gather(body: dict, job_dir: Path, log, set_step) -> tuple[int, dict, bool]:
    set_step(1)
    adir = job_dir / "assets"
    adir.mkdir(exist_ok=True)
    specs = [a for a in (body.get("assets") or []) if isinstance(a, dict)][:MAX_ASSETS]
    n = 0
    for i, a in enumerate(specs):
        cli_ai.check_cancel()
        try:
            f = get_file(a, adir, f"asset-{i + 1:02d}", f"asset {i + 1} of {len(specs)}", log)
            if f.suffix.lower() not in VID | IMG:
                log(f"⚠ {f.name}: not a video or image — left out")
                f.unlink(missing_ok=True)
                continue
            n += 1
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ asset {i + 1}: {str(e)[:140]} — skipped")
    if specs:
        log(f"✓ {n} of {len(specs)} asset{'s' if len(specs) != 1 else ''} ready")
    music = False
    if isinstance(body.get("music"), dict):
        try:
            m = get_file(body["music"], job_dir, "music.mp3", "the music", log)
            ext = m.suffix.lower() if m.suffix.lower() in AUD else ".mp3"
            if m.suffix.lower() not in AUD:   # any other audio/video file: keep just its sound
                r = _run(["ffmpeg", "-v", "error", "-y", "-i", str(m), "-vn", "-c:a", "libmp3lame", "-q:a", "2", str(job_dir / "music.mp3")], job_dir, timeout=600)
                m.unlink(missing_ok=True)
                music = r.returncode == 0
            else:
                m.rename(job_dir / f"music{ext}")
                music = True
            log("✓ music ready" if music else "⚠ couldn't read the music file — made without music")
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            log(f"⚠ music: {str(e)[:140]} — made without music")
    link = read_link(str(body.get("link") or "").strip(), job_dir, n, log)
    total = sum(1 for p in adir.rglob("*") if p.suffix.lower() in VID | IMG)
    return total, link, music


def _deliver(final: Path, job_dir: Path, remember, log, extra: dict) -> dict:
    mb = final.stat().st_size / 1e6
    dur = _probe(final).get("dur") or 0
    prev = job_dir / "preview.mp4"
    kbps = max(300, int(12 * 8000 / max(dur, 1)) - 96)        # keeps the preview under ~12 MB so it reaches phones
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(final), "-vf", "scale=720:-2", "-c:v", "libx264", "-preset", "veryfast",
          "-b:v", f"{min(kbps, 2500)}k", "-maxrate", f"{min(kbps, 2500)}k", "-bufsize", f"{2 * min(kbps, 2500)}k",
          "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(prev)], job_dir, timeout=1800)
    vid, pid, sid = uuid.uuid4().hex[:10], uuid.uuid4().hex[:10], uuid.uuid4().hex[:10]
    remember(vid, final)
    res = {"video": {"id": vid, "name": final.name, "mb": round(mb, 1)}, "duration": round(dur, 1), "saved_to": str(job_dir), **extra}
    if prev.exists():
        remember(pid, prev)
        res["preview"] = {"id": pid, "name": prev.name}
    sheet = job_dir / "work" / "final_sheet.jpg"
    if sheet.exists():
        remember(sid, sheet)
        res["sheet"] = {"id": sid, "name": sheet.name}
    log(f"✓ saved in {job_dir}")
    return res


def _notes(reply: str) -> tuple[str, str]:
    r = str(reply or "")
    m = re.search(r"NOTES:\s*(.*)$", r, re.S | re.I)
    notes = m.group(1).strip() if m else ""
    s = re.search(r"SCENES:\s*(.*?)(?:\n\s*NOTES:|$)", r, re.S | re.I)
    scenes = s.group(1).strip() if s else ""
    if re.fullmatch(r"(none|nothing)\.?", notes, re.I):
        notes = ""
    return scenes[:2500], notes[:1500]


def run(body: dict, job: dict, log, set_step, remember) -> dict:
    sid = str(body.get("skill") or SKILL_ID)
    if sid != SKILL_ID:
        return run_skill(body, job, log, set_step, remember, sid)
    st = ready()
    if not st["ok"]:
        raise AdError(st["why"] or "This computer can't make SB Ads yet.")
    job_dir, title = _job_dir(body, "Creator Studio Ads")
    job["out_dir"] = str(job_dir)
    os.environ["HYPERFRAMES_BIN"] = json.dumps(edit.hf_cmd())
    os.environ.setdefault("HYPERFRAMES_TELEMETRY", "0")
    py = sys.executable
    K = [py, str(job_dir / ".claude" / "skills" / SKILL_ID / "scripts" / "sb_ads.py")]

    set_step(0)
    clip = get_clip(body, job_dir, log)
    p = _probe(clip)
    if not p.get("audio"):
        raise AdError("The talking clip has no sound — SB Ads times everything to the speaker's words.")
    log(f"✓ talking clip ready · {p.get('dur', 0):.1f} s · {p.get('w')}×{p.get('h')}")
    _install_skill(SKILL_ID, job_dir, log)

    n_assets, link, music = _gather(body, job_dir, log, set_step)

    set_step(2)
    lang = "en" if str(body.get("lang") or "hi") == "en" else "hi"
    log("cutting the pauses, writing down every word with its time and making contact sheets"
        + (" (the first time, the speech model downloads about 1.6 GB)" if not shutil.which("whisper-cli") else "") + "…")
    r = _run(K + ["prep", ".", "--lang", lang], job_dir, log=log, timeout=3600)
    if r.returncode != 0 or not (job_dir / "work" / "words.json").exists():
        raise AdError("Prep failed: " + " ".join(r.stdout.strip().splitlines()[-3:])[:400])
    prep_out = re.sub(r"\nwords: .*", "", r.stdout.strip())
    (job_dir / "work" / "prep.txt").write_text(r.stdout, encoding="utf-8")
    words = json.loads((job_dir / "work" / "words.json").read_text(encoding="utf-8"))
    m = re.search(r"prepared speaker: ([\d.]+)s", r.stdout)
    log(f"✓ {len(words)} words timed · {m.group(1) if m else '?'} s after cutting pauses · {n_assets} asset{'s' if n_assets != 1 else ''} on contact sheets")
    if "WARNING: speech unclear" in r.stdout:
        log("⚠ some speech was unclear — Claude keeps the speaker on screen there and lists it in the notes")
    words_line = next((ln for ln in r.stdout.splitlines() if ln.startswith("words: ")), "")
    prep_out = prep_out + ("\n" + words_line[:6000] if words_line else "")

    set_step(3)
    log("Claude Code is planning the ad with the SB Ads skill — looking at every sheet, writing the plan and animations (10–25 min)…")
    with _Watch(job_dir, log):
        reply = cli_ai.claude_tools(plan_prompt(py, body, link, n_assets, music, prep_out), job_dir,
                                    "Read,Write,Edit,Bash,Glob,Grep,WebFetch,Skill", max_turns=160, timeout=5400, purpose="sb ads plan")
    if not (job_dir / "plan.json").exists():
        raise AdError("Claude didn't write a plan — " + (reply or "no reply")[:200])
    scenes_txt, notes = _notes(reply)

    set_step(4)
    if not (edit.HOME / "hf-browser.ok").exists():
        log("Getting the HyperFrames render browser ready (one time)…")
        if _run(edit.hf_cmd() + ["browser", "ensure"], job_dir, timeout=900).returncode == 0:
            edit.HOME.mkdir(parents=True, exist_ok=True)
            (edit.HOME / "hf-browser.ok").touch()

    def build_and_check(fix_rounds: int) -> None:
        for attempt in range(fix_rounds + 1):
            b = _run(K + ["build", "."], job_dir, timeout=1800)
            err = b.stdout if b.returncode != 0 else ""
            if not err:
                c = _run(K + ["check", "."], job_dir, timeout=900)
                err = c.stdout if c.returncode != 0 else ""
            if not err:
                return
            if attempt == fix_rounds:
                raise AdError("The ad still has errors after a fix round: " + " ".join(err.strip().splitlines()[-4:])[:400])
            log("Fixing what the build / check found…")
            with _Watch(job_dir, log):
                cli_ai.claude_tools(fix_prompt(py, err), job_dir, "Read,Write,Edit,Bash,Glob,Grep", max_turns=40, timeout=1800, purpose="sb ads fix")

    build_and_check(1)
    plan = json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
    log(f"✓ build clean · HyperFrames check passed · {len(plan.get('scenes', []))} scenes")

    set_step(5)
    team_checked = False
    if body.get("review"):
        log("Making small previews of the speaker and every asset for your check…")
        ans = review.wait(job, review.sbads_payload(job_dir, remember, log), log,
                          draft=lambda pl: review.start_draft(job, job_dir / "project", job_dir / "review", pl, remember, log))
        team_checked = True
        changed = review.sbads_apply(job_dir, ans, log)
        changed = review.take_caption_pack(job_dir, ans, log, "sbads") or changed
        if changed:
            build_and_check(1)
            plan = json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
        else:
            log("✓ rendering the timeline as planned")

    def render() -> Path:
        dur = float(((plan.get("scenes") or [{}])[-1]).get("end") or 0)
        log(f"Rendering on this computer with HyperFrames — about {max(2, round(dur / 10))}–{max(4, round(dur / 4))} min…")
        r = _run(K + ["render", "."], job_dir, log=log, timeout=3 * 3600)
        outs = sorted((job_dir / "out").glob("*.mp4"), key=lambda q: q.stat().st_mtime)
        if r.returncode != 0 or not outs:
            raise AdError("Render failed: " + " ".join(r.stdout.strip().splitlines()[-3:])[:400])
        loud = re.search(r"([-\d.]+) LUFS", r.stdout)
        log(f"✓ rendered {outs[-1].name} · {outs[-1].stat().st_size / 1e6:.1f} MB" + (f" · {loud.group(1)} LUFS" if loud else ""))
        return outs[-1]

    set_step(6)
    final = render()
    if (job_dir / "work" / "final_sheet.jpg").exists() and not team_checked:
        log("Claude is checking the finished ad frame by frame (the skill's last step)…")
        try:
            rv = cli_ai.claude_tools(review_prompt(py), job_dir, "Read,Write,Edit,Bash,Glob,Grep", max_turns=40, timeout=1800, purpose="sb ads review")
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            rv = ""
            log(f"⚠ the final look didn't finish ({str(e)[:100]}) — delivering the render as it is")
        if rv.strip().upper().startswith("FIXED"):
            log("✓ Claude fixed: " + " · ".join(x.strip("-• ") for x in rv.strip()[6:].strip(" :").splitlines() if x.strip())[:300])
            build_and_check(1)
            plan = json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
            final = render()
        else:
            log("✓ Claude checked the finished ad: nothing to fix")

    final = review.burn_caption_pack(job_dir, final, log)   # captions styled in the caption editor, when you made them there
    set_step(7)
    return _deliver(final, job_dir, remember, log, {"skill": SKILL_ID, "scenes": len(plan.get("scenes", [])), "notes": notes,
                                                     "plan": scenes_txt, "assets": n_assets, "link": link.get("kind", ""), "title": title})


# ------------------------------------------------------------------ any other skill shown as a B-roll option
def run_skill(body: dict, job: dict, log, set_step, remember, sid: str) -> dict:
    if not cli_ai.installed().get(cli_ai.job_provider()):
        raise AdError(f"{cli_ai.NAMES.get(cli_ai.job_provider(), 'The picked AI')} isn't installed on this computer — Settings → AI CLIs shows the one-line install.")
    job_dir, title = _job_dir(body, "Creator Studio Skill Edits")
    job["out_dir"] = str(job_dir)
    os.environ["HYPERFRAMES_BIN"] = json.dumps(edit.hf_cmd())
    os.environ.setdefault("HYPERFRAMES_TELEMETRY", "0")
    set_step(0)
    clip = get_clip(body, job_dir, log)
    log(f"✓ clip ready · {_probe(clip).get('dur', 0):.1f} s")
    sk = _install_skill(sid, job_dir, log)
    n_assets, link, music = _gather(body, job_dir, log, set_step)
    (job_dir / "out").mkdir(exist_ok=True)
    set_step(2)
    inputs = (f"Inputs in this folder: speaker.mp4 (the talking clip), assets/ ({n_assets} file{'s' if n_assets != 1 else ''})"
              f"{', music' + ''.join(p.suffix for p in job_dir.glob('music.*')) if music else ''}.\nThe brief:\n{_brief(body, link, n_assets, music)}\n"
              f'Python for scripts: "{sys.executable}".')
    tools = "Read,Write,Edit,Bash,Glob,Grep,WebFetch,Skill"
    if body.get("review"):
        # 1) plan with the skill, everything ready to render — but stop before the final render: the person checks it first
        log(f"The AI is planning the video with the {sid} skill — it stops before the final render for your check…")
        prompt = f"""Plan one finished vertical 9:16 video with the skill in .claude/skills/{sid}/ — read its SKILL.md completely first and follow it.
Nobody can answer questions during this run: where the skill says to ask, decide yourself, never invent facts, and list it under NOTES.
{inputs}
IMPORTANT — the person checks your plan before anything is rendered. Do everything up to the final render (pick and cut the
assets, write the captions, build the project / compositions the skill uses), but do NOT render the final video yet.
Then write review.json in this folder, describing the timeline exactly as you'll render it:
{{"scenes": [{{"start": <s>, "end": <s>, "type": "<speaker|broll|graphic|split|cta|…>", "label": "<short name>",
              "asset": "<file path relative to assets/, or \"\" for the speaker or a graphic you make>", "in": <seconds into that asset>}}],
  "captions": [{{"start": <s>, "end": <s>, "text": "…"}}]}}
Scenes back to back from 0 to the end of the video, times in seconds of the finished video.
Also write RENDER.md: the exact steps / command you'll use to render once the plan is approved.
Reply at the end with SCENES: (one line each) and NOTES: (what to check or supply, or "none")."""
        with _Watch(job_dir, log):
            reply = cli_ai.claude_tools(prompt, job_dir, tools, max_turns=200, timeout=3 * 3600, purpose=f"skill plan {sid}")
        scenes_txt, notes = _notes(reply)
        set_step(3)
        try:
            ans = review.wait(job, review.skill_payload(job_dir, remember, log), log)
        except review.NoPlan as e:
            log(f"⚠ {e} — rendering without the check")
            ans = {"action": "render"}
        changed = review.skill_apply(job_dir, ans, log)
        styled = review.take_caption_pack(job_dir, ans, log, "skill")
        # 2) render, with the person's changes when they made any
        set_step(4)
        log("The AI is applying your changes and rendering…" if changed else "✓ rendering the timeline as planned")
        prompt = f"""You planned this video with the skill in .claude/skills/{sid}/ (see review.json and RENDER.md in this folder).
{'The person checked it and changed the timeline. review_answer.json has their version: it is FINAL — apply exactly that (which asset or graphic shows when, its start point in the asset, speed, transitions, the speaker alone where there is no asset, and the captions, word for word), keeping the skill’s look. Added assets are in assets/.' if changed else 'The person checked it and approved it as planned.'}
{'Render it WITHOUT any captions burnt in: the person styled the captions in the caption editor and they are put on afterwards.' if styled else ''}
Now render the final video following the skill, save it as out/{_slug(title, 40)}.mp4 and check it before you finish.
{inputs}
Reply at the end with SCENES: (one line each) and NOTES: (what to check or supply, or "none")."""
        with _Watch(job_dir, log):
            reply = cli_ai.claude_tools(prompt, job_dir, tools, max_turns=200, timeout=3 * 3600, purpose=f"skill render {sid}")
        s2, n2 = _notes(reply)
        scenes_txt, notes = s2 or scenes_txt, n2 or notes
    else:
        log(f"The AI is making the video with the {sid} skill (this can take a while)…")
        prompt = f"""Make one finished vertical 9:16 video with the skill in .claude/skills/{sid}/ — read its SKILL.md completely first and follow it.
Nobody can answer questions during this run: where the skill says to ask, decide yourself, never invent facts, and list it under NOTES.
{inputs}
Save the finished video as out/{_slug(title, 40)}.mp4 and check it before you finish.
Reply at the end with SCENES: (one line each) and NOTES: (what to check or supply, or "none")."""
        with _Watch(job_dir, log):
            reply = cli_ai.claude_tools(prompt, job_dir, tools, max_turns=200, timeout=3 * 3600, purpose=f"skill edit {sid}")
        scenes_txt, notes = _notes(reply)
    outs = sorted((p for p in (job_dir / "out").rglob("*.mp4") if p.stat().st_size > 50_000), key=lambda q: q.stat().st_mtime)
    if not outs:
        outs = sorted((p for p in job_dir.rglob("*.mp4") if p.stat().st_size > 50_000 and p.name not in ("speaker.mp4", "preview.mp4") and "review" not in p.parts
                       and "assets" not in p.relative_to(job_dir).parts and ".claude" not in p.relative_to(job_dir).parts),
                      key=lambda q: q.stat().st_mtime)
    if not outs:
        raise AdError("The skill finished without a video — " + (reply or "no reply")[:200])
    final = review.burn_caption_pack(job_dir, outs[-1], log) if body.get("review") else outs[-1]   # captions styled in the caption editor
    set_step(5 if body.get("review") else 3)
    return _deliver(final, job_dir, remember, log, {"skill": sid, "notes": notes, "plan": scenes_txt, "assets": n_assets,
                                                       "link": link.get("kind", ""), "title": title})
