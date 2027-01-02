"""Local runner: lets the dashboard run the agents on this computer with the signed-in
Claude Code (`claude -p`) or Codex (`codex exec`) CLI instead of GitHub Actions + Groq.

Start:   python -m agent.local_server            (or double-click local-runner/start-mac.command)
Then paste the pairing token it prints into the dashboard → Settings → Local run.

Only 127.0.0.1 is served, and every request (except /health) needs the pairing token,
so other websites can't use the runner even though the browser can reach it.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
import mimetypes
import os
import platform
import re
import secrets
import shutil
import subprocess
import tempfile
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import cli_ai, heygen_gen, usage, groq_ai, thumbnail, worker, keepawake, edit, ai_accounts, skills, sbads, review

VERSION = "1.55"
HOME = Path.home() / ".creator-studio"
PORT = int(os.environ.get("STUDIO_RUNNER_PORT", "8787"))
JOBS: dict[str, dict] = {}
# Several runs at a time (STUDIO_PARALLEL, default 3): a run that finds every slot taken waits its turn as "queued".
# Captions have their own slots (STUDIO_CAPTION_PARALLEL) and the debugger never waits.
PARALLEL = max(1, min(8, int(os.environ.get("STUDIO_PARALLEL", "3") or 3)))
RUN_SLOTS = threading.BoundedSemaphore(PARALLEL)
RUNNING = {"n": 0}
_RUNNING_LOCK = threading.Lock()


def runner_busy() -> bool:
    """Every run slot is taken (a teammate's job would have to wait here)."""
    return RUNNING["n"] >= PARALLEL


def token() -> str:
    HOME.mkdir(parents=True, exist_ok=True)
    f = HOME / "runner-token"
    if not f.exists():
        f.write_text(secrets.token_urlsafe(18))
        try:
            f.chmod(0o600)
        except Exception:
            pass
    return f.read_text().strip()


def load_drive_secret():
    """Drive links in local runs use ~/.creator-studio/gdrive.json (same JSON as the cloud Drive key).
    It is saved from the dashboard (POST /drive) and never leaves this computer."""
    os.environ["STUDIO_LOCAL_RUNNER"] = "1"
    f = HOME / "gdrive.json"
    if f.exists() and not os.environ.get("GDRIVE_OAUTH_JSON") and not os.environ.get("GDRIVE_SA_JSON"):
        txt = f.read_text()
        key = "GDRIVE_SA_JSON" if '"private_key"' in txt else "GDRIVE_OAUTH_JSON"
        os.environ[key] = txt


# ---- the team's Drive folder ("home"): every tool's output is also saved there, one folder per tool
HOME_TOOL = {"thumbnail": "Thumbnails", "script": "Scripts", "broll": "B-roll", "captions": "Captions", "compress": "Compressed"}


def team_home() -> str:
    try:
        return json.loads((HOME / "team.json").read_text()).get("home", "")
    except Exception:
        return ""


def set_home(link: str):
    link = link.strip()
    if link:
        from agent.drive import folder_id_from_link
        folder_id_from_link(link)       # raises a clear error for a file link or a bad link
    f = HOME / "team.json"
    f.write_text(json.dumps({"home": link}))


def save_home(job: dict):
    """After a run: put what it made into <team folder>/<Tool>/<date · title>. Never fails the run."""
    home = team_home()
    if not home or not drive_connected() or job.get("kind") not in HOME_TOOL:
        return
    log = logger(job)
    try:
        from agent.drive import Drive, folder_id_from_link
        res, kind = job.get("result") or {}, job["kind"]
        if kind == "thumbnail" and str(res.get("saved_to", "")).startswith("Drive"):
            return                                   # already saved in the team folder by the run itself
        if kind == "compress":
            return                                   # the compressor uploads straight into the team folder
        tmp = Path(tempfile.mkdtemp(prefix="studio_home_"))
        title = re.sub(r'[\\/:*?"<>|\n]+', " ", str((job.get("meta") or {}).get("brief", {}).get("title") or
                       (job.get("meta") or {}).get("brief", {}).get("topic") or kind)).strip()[:60] or kind
        stem = re.sub(r"\s+", " ", title)
        paths = [Path(p) for p in (job.get("files") or {}).values() if Path(p).exists() and Path(p).name != "preview.mp4"]
        if kind == "captions":
            stem = res.get("stem") or stem
            for ext, key in (("srt", "srt"), ("vtt", "vtt"), ("txt", "text")):
                if res.get(key):
                    f = tmp / f"{stem}.{ext}"
                    f.write_text(res[key], encoding="utf-8")
                    paths.append(f)
        if kind == "script" and res.get("sections"):
            lines = [res.get("title_text") or stem, ""]
            for sec in res["sections"]:
                lines += [sec.get("title", "").upper(), sec.get("body", ""), ""]
                if sec.get("on_screen"):
                    lines += ["On screen: " + sec["on_screen"], ""]
            if res.get("alt_hooks"):
                lines += ["Other hooks:"] + ["- " + h for h in res["alt_hooks"]]
            f = tmp / f"{stem}.txt"
            f.write_text("\n".join(lines), encoding="utf-8")
            paths.append(f)
        if not paths:
            return
        d = Drive()
        tool = d.ensure_folder(folder_id_from_link(home), HOME_TOOL[kind])
        run = d.ensure_folder(tool, time.strftime("%Y-%m-%d %H.%M ") + stem[:60])
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".mp4": "video/mp4", ".srt": "application/x-subrip",
                ".vtt": "text/vtt", ".txt": "text/plain", ".json": "application/json"}
        for pth in paths:
            d.upload(run, pth, mime.get(pth.suffix.lower(), "application/octet-stream"))
        log(f"✓ Saved {len(paths)} file{'s' if len(paths) != 1 else ''} to the team Drive: {HOME_TOOL[kind]}/{time.strftime('%Y-%m-%d')} …")
        job.setdefault("result", {})["home_link"] = d.folder_link(run)
        shutil.rmtree(tmp, ignore_errors=True)
    except Exception as e:
        log(f"⚠ Couldn't save to the team Drive folder ({str(e)[:160]}) — the files are still here in the dashboard")


def drive_connected() -> bool:
    return bool(os.environ.get("GDRIVE_OAUTH_JSON") or os.environ.get("GDRIVE_SA_JSON"))


def save_drive_secret(raw: str) -> str:
    """Validate a pasted Drive key by actually talking to Drive, then store it (owner-only file)."""
    from agent import drive as gd
    raw = (raw or "").strip()
    info = gd._load_secret("Drive key", raw)
    key = "GDRIVE_SA_JSON" if "private_key" in info else "GDRIVE_OAUTH_JSON"
    if key == "GDRIVE_OAUTH_JSON":
        missing = [k for k in ("client_id", "client_secret", "refresh_token") if not str(info.get(k, "")).strip()]
        if missing:
            raise gd.DriveError("The Drive key is missing: " + ", ".join(missing))
    old = {k: os.environ.pop(k, None) for k in ("GDRIVE_OAUTH_JSON", "GDRIVE_SA_JSON")}
    os.environ[key] = raw
    try:
        who = gd.Drive().svc.about().get(fields="user(emailAddress)").execute().get("user", {}).get("emailAddress", "")
    except Exception as e:
        os.environ.pop(key, None)
        for k, v in old.items():
            if v:
                os.environ[k] = v
        msg = str(e)
        if "invalid_grant" in msg:
            msg = "Google rejected the refresh token (expired or revoked). Make a new one in the OAuth Playground."
        elif "invalid_client" in msg:
            msg = "Google rejected the client ID / secret. Copy them again from Google Cloud → Credentials."
        raise gd.DriveError(msg) from None
    HOME.mkdir(parents=True, exist_ok=True)
    f = HOME / "gdrive.json"
    f.write_text(raw)
    os.chmod(f, 0o600)
    return who


def drive_upload_stream(rfile, length: int, name: str, folder_link: str) -> dict:
    """Stream a video from the browser straight into Google Drive (resumable upload, 32 MB pieces).
    Nothing is saved or encoded on this computer — the cloud compressor picks the file up from Drive."""
    import requests
    from google.auth.transport.requests import Request
    from agent import drive as gd
    from agent.compress import drive_id
    folder = drive_id(folder_link) if folder_link else ""
    if not folder:
        raise gd.DriveError("Pick the Drive folder to upload into.")
    creds, _ = gd._credentials()
    creds.refresh(Request())
    mime = mimetypes.guess_type(name)[0] or "video/mp4"
    auth = lambda: {"Authorization": f"Bearer {creds.token}"}
    init = requests.post("https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&supportsAllDrives=true&fields=id,name,webViewLink",
                         headers={**auth(), "Content-Type": "application/json; charset=UTF-8",
                                  "X-Upload-Content-Length": str(length), "X-Upload-Content-Type": mime},
                         data=json.dumps({"name": name, "parents": [folder]}), timeout=30)
    if init.status_code != 200:
        if init.status_code in (403, 404):
            raise gd.DriveError("Drive won't let this computer's Google account add files to that folder. Check the folder link and sharing.")
        raise gd.DriveError(f"Drive didn't accept the upload ({init.status_code}).")
    url = init.headers["Location"]
    CH = 32 * 1024 * 1024
    sent = 0

    def confirmed_from(r) -> int:
        rng = r.headers.get("Range")
        return int(rng.rsplit("-", 1)[1]) + 1 if rng else 0

    while sent < length:
        n = min(CH, length - sent)
        buf = bytearray()
        while len(buf) < n:
            piece = rfile.read(min(n - len(buf), 4 * 1024 * 1024))
            if not piece:
                raise gd.DriveError("The browser stopped sending the file.")
            buf += piece
        start = sent
        for attempt in range(8):
            try:
                r = requests.put(url, data=bytes(buf[sent - start:]), timeout=600,
                                 headers={**auth(), "Content-Range": f"bytes {sent}-{start + n - 1}/{length}"})
            except requests.RequestException:
                r = None
            if r is not None and r.status_code in (200, 201):
                return r.json()
            if r is not None and r.status_code == 308:
                sent = max(sent, confirmed_from(r))
                if sent >= start + n:
                    break
                continue
            if r is not None and r.status_code == 401:
                creds.refresh(Request())
            elif r is not None and r.status_code < 500 and r.status_code != 429:
                raise gd.DriveError(f"Drive stopped the upload ({r.status_code}).")
            time.sleep(min(30, 2 ** attempt))
            try:  # ask Drive how much it has
                st = requests.put(url, headers={**auth(), "Content-Range": f"bytes */{length}"}, timeout=60)
                if st.status_code in (200, 201):
                    return st.json()
                if st.status_code == 308:
                    sent = max(start, confirmed_from(st))
            except requests.RequestException:
                pass
        else:
            raise gd.DriveError("Drive kept failing during the upload — check the internet connection and try again.")
        sent = start + n
    raise gd.DriveError("Upload ended without a reply from Drive.")


FILES_DB = HOME / "files.json"
_files_lock = threading.Lock()


def remember_file(job, fid, path):
    """Register a result file for /file — and keep the list on disk so covers still show after a restart."""
    job["files"][fid] = str(path)
    with _files_lock:
        try:
            db = json.loads(FILES_DB.read_text()) if FILES_DB.exists() else {}
        except Exception:
            db = {}
        db[f"{job['id']}:{fid}"] = str(path)
        if len(db) > 3000:
            db = dict(list(db.items())[-2000:])
        try:
            FILES_DB.write_text(json.dumps(db))
        except Exception:
            pass


def known_file(job_id, fid):
    job = JOBS.get(job_id)
    if job and fid in job["files"]:
        return job["files"][fid]
    try:
        return json.loads(FILES_DB.read_text()).get(f"{job_id}:{fid}")
    except Exception:
        return None


# ------------------------------------------------------------------ jobs
def new_job(kind: str, steps: list[str], meta: dict | None = None) -> dict:
    jid = uuid.uuid4().hex[:12]
    JOBS[jid] = {"id": jid, "kind": kind, "status": "queued", "step": -1, "steps": steps, "log": [], "log_t": [],
                 "log_step": [], "step_times": [], "result": None, "error": None, "started": time.time(),
                 "ended": None, "files": {}, "meta": meta or {}}
    return JOBS[jid]


def set_step(job, i):
    """Record when each stage starts, so a refreshed dashboard can rebuild the timeline."""
    cli_ai.check_cancel()
    if i != job["step"]:
        job["step"] = i
        while len(job["step_times"]) <= i:
            job["step_times"].append(None)
        job["step_times"][i] = time.time()


CLAUDE_MODELS = {"opus": "Opus (best)", "sonnet": "Sonnet (balanced)", "haiku": "Haiku (fastest)", "fable": "Fable"}
AGY_MODELS: dict = {}


def agy_models() -> dict:
    """Model slugs from `agy models` (cached). Empty slug = Antigravity's default."""
    if AGY_MODELS or not cli_ai.installed().get("antigravity"):
        return AGY_MODELS or {"": "Default"}
    AGY_MODELS[""] = "Default"
    try:
        r = subprocess.run(["agy", "models"], capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL)
        for line in r.stdout.splitlines():
            m = re.match(r"\s*[*>-]?\s*([a-z0-9][a-z0-9.\-]{2,})\s*(.*)$", line.strip(), re.I)
            if m and not m.group(1).lower().startswith(("model", "slug", "name", "usage")):
                AGY_MODELS[m.group(1)] = (m.group(2).strip(" -·|") or m.group(1))[:40]
    except Exception:
        pass
    return AGY_MODELS


QUOTA_PROBE = {"t": {}, "busy": {}}
AI_CHECK: dict = {}


def ai_check(aid: str, models: list[str]):
    """Admin → AI accounts → Check models: one tiny call per model with that account's login."""
    a = ai_accounts.get(aid)
    st = AI_CHECK.setdefault(aid, {"status": "running", "models": {}, "t": time.time()})
    if not a:
        st.update(status="done", error="That account isn't on this computer")
        return
    prov = ai_accounts.PROVIDER[a["kind"]]
    if not cli_ai.installed().get(prov):
        st.update(status="done", error=f"{cli_ai.NAMES.get(prov, prov)} isn't installed on this computer")
        return
    for m in models:
        cmd = (["claude", "-p", "Reply with the word OK.", "--output-format", "json", "--max-turns", "1"] + (["--model", m] if m else [])
               if prov == "claude" else
               ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral"] + (["-m", m] if m else []) + ["Reply with the word OK."])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, cwd=str(HOME),
                               env=ai_accounts.env_for(cmd[0], aid))
            text = (r.stdout or "") + (r.stderr or "")
            ok = r.returncode == 0
            if prov == "claude":
                try:
                    j = json.loads(r.stdout)
                    ok = ok and not j.get("is_error")
                    text = str(j.get("result") or text)
                except Exception:
                    ok = False
            used = ""
            if prov == "claude":
                try:
                    used = ", ".join((json.loads(r.stdout).get("modelUsage") or {}).keys())
                except Exception:
                    pass
            else:
                mm = re.search(r"\bmodel:\s*([A-Za-z0-9.\-_]+)", text)
                used = mm.group(1) if mm else ""
            st["models"][m or "default"] = {"ok": ok, "used": used[:60], "note": "" if ok else re.sub(r"\s+", " ", text)[-160:]}
        except Exception as e:
            st["models"][m or "default"] = {"ok": False, "note": str(e)[:160]}
    st["status"] = "done"
    st["t"] = time.time()


USAGE_URL = os.environ.get("STUDIO_CLAUDE_USAGE_URL", "https://api.anthropic.com/api/oauth/usage")


def _claude_plan_token(acct: str = "") -> tuple[str, str]:
    """(OAuth token, why-not) for reading a subscription's live usage meter. Account token first, then this computer's login."""
    a = ai_accounts.get(acct) if acct else None
    if a and a.get("kind") == "claude":
        s = (a.get("secret") or "").strip()
        if s.startswith("sk-ant-api"):
            return "", "this account uses a pay-as-you-go key, which has no plan limit"
        return s, ""
    t = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "").strip()
    if t:
        return t, ""
    for f in (Path.home() / ".claude" / ".credentials.json", Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))) / ".credentials.json"):
        try:
            tok = json.loads(f.read_text()).get("claudeAiOauth", {}).get("accessToken", "")
            if tok:
                return tok, ""
        except Exception:
            pass
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
                               capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            tok = json.loads(r.stdout or "{}").get("claudeAiOauth", {}).get("accessToken", "")
            if tok:
                return tok, ""
        except Exception:
            pass
    return "", "this computer isn't signed in to the AI yet"


USAGE_WINDOWS = (("five_hour", "Session (5 h)"), ("seven_day", "This week"), ("seven_day_opus", "This week · Pro model"),
                 ("seven_day_sonnet", "This week · Standard model"))


def claude_plan_usage(acct: str = "") -> dict:
    """The plan's live usage meter (the same numbers as the app's usage panel): % used per window + reset time."""
    tok, why = _claude_plan_token(acct)
    if not tok:
        return {"windows": [], "note": why}
    req = urllib.request.Request(USAGE_URL, headers={"Authorization": f"Bearer {tok}", "anthropic-beta": "oauth-2025-04-20",
                                                     "Accept": "application/json", "User-Agent": "creator-studio-runner"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return {"windows": [], "note": "the plan didn't share its limit" + (" (sign in again)" if e.code in (401, 403) else f" ({e.code})")}
    except Exception:
        return {"windows": [], "note": "couldn't reach the plan's usage meter"}
    out = []
    for key, label in USAGE_WINDOWS:
        w = d.get(key)
        if isinstance(w, dict) and isinstance(w.get("utilization"), (int, float)):
            used = max(0.0, min(100.0, float(w["utilization"])))
            out.append({"label": label, "left_percent": round(100 - used, 1), "used_percent": round(used, 1), "resets_at": w.get("resets_at") or ""})
    return {"windows": out, "note": "" if out else "the plan didn't share its limit"}


def probe_quota(provider: str, acct: str = ""):
    """Read plan limits (best effort, at most once a minute per provider, in the background)."""
    key = provider + ":" + (acct or "")
    if time.time() - QUOTA_PROBE["t"].get(key, 0) < 60:
        return False
    if provider == "claude":
        QUOTA_PROBE["t"][key] = time.time()

        def work_claude():
            QUOTA_PROBE["busy"][provider] = True
            try:
                res = claude_plan_usage(acct)
                usage.set_quota("claude", windows=res["windows"], checked=time.time(), note=res["note"], account=acct, source="plan")
            finally:
                QUOTA_PROBE["busy"][provider] = False
        threading.Thread(target=work_claude, daemon=True).start()
        return True
    if RUNNING["n"]:
        return False
    cmd = {"antigravity": ["agy", "-p", "/usage", "--print-timeout", "40s"]}.get(provider)
    if not cmd or not cli_ai.installed().get(provider):
        return False
    QUOTA_PROBE["t"][key] = time.time()

    def work():
        QUOTA_PROBE["busy"][provider] = True
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=50, stdin=subprocess.DEVNULL)
            text = r.stdout + "\n" + r.stderr
            windows = []
            # only lines that say plainly "N% used" or "N% left" — never guess
            for m in re.finditer(r"(?m)^\s*([A-Za-z][A-Za-z ()/\-]{2,40}?)\s*[:\-]?\s+(\d{1,3}(?:\.\d)?)\s*%\s*(used|left|remaining)\b", text):
                pct = float(m.group(2))
                left = 100 - pct if m.group(3).lower() == "used" else pct
                windows.append({"label": m.group(1).strip()[:30], "left_percent": round(left, 1)})
            usage.set_quota(provider, windows=windows[:4], checked=time.time(), source="plan",
                            note="" if windows else "the usage panel didn't report a plan limit")
        except Exception:
            usage.set_quota(provider, windows=[], checked=time.time(), note="couldn't read the usage panel", source="plan")
        finally:
            QUOTA_PROBE["busy"][provider] = False
    threading.Thread(target=work, daemon=True).start()
    return True


CAP_SLOTS = threading.BoundedSemaphore(max(1, min(4, int(os.environ.get("STUDIO_CAPTION_PARALLEL", "2") or 2))))
CAP_GROUP = {"n": 0}
CAP_COND = threading.Condition()
JOB_CANCEL: dict[str, threading.Event] = {}


def _cap_enter():
    """Caption jobs run side by side (up to STUDIO_CAPTION_PARALLEL, default 2), next to other runs."""
    with CAP_COND:
        CAP_GROUP["n"] += 1


def _cap_exit():
    with CAP_COND:
        CAP_GROUP["n"] -= 1


def run_job(job: dict, provider: str, fn, model: str = "", effort: str = "", account: str = "", skill_ids=None):
    def body():
        if job["status"] == "cancelled":
            return
        ai_accounts.bind(account)          # this job's Claude / GPT account (none = this computer's own login)
        job["meta"]["account"] = account
        if skill_ids:
            skills.ensure(skill_ids, lambda m: _append(job, m))   # a skill added in Settings a minute ago: fetch it now
        sk = skills.resolve(skill_ids)     # skills this tool / AI must read first (Settings → Skills)
        cli_ai.set_skills(sk)
        if sk:
            _append(job, "Skills it reads first: " + ", ".join(skills.names(sk)))
        ev = JOB_CANCEL[job["id"]] = threading.Event()
        cli_ai.CANCEL.bind(ev)
        ACTIVE["id"] = job["id"]
        job["status"] = "running"
        job["started"] = time.time()
        cli_ai.set_job_ai(provider, model, effort)   # on this job's thread: runs side by side never mix their AI settings
        usage.CONTEXT.update(tool=job["kind"], job=job["id"])
        groq_ai.set_hook(lambda info: logger(job)(groq_ai.format_call(info)))
        try:
            job["result"] = fn(job)
            save_home(job)
            job["status"] = "done"
        except cli_ai.Cancelled:
            job["status"] = "cancelled"
            job["error"] = "Stopped by you"
            _append(job, "■ Stopped by you")
        except Exception as e:
            job["error"] = str(e) or type(e).__name__
            _append(job, "✗ " + job["error"])
            traceback.print_exc()
            job["status"] = "error"
        job["ended"] = time.time()
        job["usage"] = usage.summary(job["id"])
        job["acct_use"] = {**usage.job_total(job["id"]), "acct": account}
        ai_accounts.bind("")
        cli_ai.set_job_ai()
        cli_ai.set_skills([])
        usage.CONTEXT.update(tool="", job="")
        groq_ai.set_hook(None)
        JOB_CANCEL.pop(job["id"], None)
        cli_ai.CANCEL.bind(None)

    def work():
        if job["kind"] == "debug":     # the debugger never waits behind the run it is looking at
            body()
            return
        if job["kind"] == "captions" or job["meta"].get("listens"):   # Clipping Studio's "find" uses the speech model too
            with CAP_SLOTS:
                _cap_enter()
                try:
                    body()
                finally:
                    _cap_exit()
        else:
            with RUN_SLOTS:   # several at a time; past PARALLEL the run waits here, shown as "queued"
                with _RUNNING_LOCK:
                    RUNNING["n"] += 1
                try:
                    body()
                finally:
                    with _RUNNING_LOCK:
                        RUNNING["n"] -= 1
    threading.Thread(target=work, daemon=True).start()


def _append(job, m):
    job["log"].append(str(m))
    job["log_t"].append(time.time())
    job["log_step"].append(job["step"])


def logger(job):
    def log(m):
        cli_ai.check_cancel()   # every progress line is a stop point
        _append(job, m)
        print(f"[{job['kind']} {job['id']}] {m}", flush=True)
    return log


# ---- thumbnails
ROLE_LABEL = {"layout": "Layout reference", "person": "SB photo", "logo": "Logo", "style": "Style / colours",
              "background": "Background", "other": "Other image", "output": "Reel covers"}


def build_board(board: dict, log) -> dict:
    """Turn the dashboard's image board into a project folder + plain-language instructions for the AI.
    Nodes = images with a role and optional note; edges = 'A → B' connections with an optional note."""
    import base64
    nodes = [n for n in board.get("nodes", []) if isinstance(n, dict)][:24]
    edges = [e for e in board.get("edges", []) if isinstance(e, dict)][:60]
    root = Path.home() / "Pictures" / "Creator Studio Reel Covers" / ("Board " + time.strftime("%Y-%m-%d %H%M%S"))
    pin, sb, extra = root / "Pinterest Research", root / "SB Reference", root / "Board extras"
    for d in (pin, sb, extra):
        d.mkdir(parents=True, exist_ok=True)
    names, label, extras = {}, {}, []
    for k, n in enumerate(nodes):
        nid, role = str(n.get("id")), str(n.get("role") or "other")
        if role == "output":
            names[nid], label[nid] = "", "the 4 reel covers"
            continue
        data = str(n.get("data") or "")
        if "," in data:
            data = data.split(",", 1)[1]
        try:
            raw = base64.b64decode(data)
        except Exception:
            continue
        if not raw:
            continue
        tag = f"img{k + 1}"
        fname = {"layout": f"{tag}.jpg", "person": f"{tag}.jpg", "logo": f"logo {tag}.png"}.get(role, f"{tag}.jpg")
        folder = {"layout": pin, "person": sb, "logo": sb}.get(role, extra)
        (folder / fname).write_bytes(raw)
        names[nid] = fname
        note = str(n.get("note") or "").strip()[:200]
        label[nid] = f"{tag} ({ROLE_LABEL.get(role, role)}{': ' + note if note else ''})"
        if folder is extra:
            extras.append((str(folder / fname), label[nid]))
    lines, pairs, order = [], {}, []
    roles = {str(n.get("id")): str(n.get("role") or "other") for n in nodes}
    for e in edges:
        a, b = str(e.get("from")), str(e.get("to"))
        if a not in label or b not in label:
            continue
        note = str(e.get("note") or "").strip()[:200]
        lines.append(f"- {label[a]} → {label[b]}" + (f": {note}" if note else ""))
        if roles.get(a) == "person" and roles.get(b) == "layout":
            pairs[names[b]] = names[a]
        if roles.get(a) == "layout" and roles.get(b) == "person":
            pairs[names[a]] = names[b]
        if roles.get(a) == "layout" and roles.get(b) == "output" and names[a] not in order:
            order.append(names[a])
    for n in nodes:
        nid = str(n.get("id"))
        if nid in label and n.get("note") and not any(nid in (str(e.get("from")), str(e.get("to"))) for e in edges):
            lines.append(f"- {label[nid]} (not connected)")
    if not any(roles.get(str(n.get("id"))) == "layout" for n in nodes) or not any(roles.get(str(n.get("id"))) == "person" for n in nodes):
        raise ValueError("The board needs at least one Layout reference and one SB photo.")
    text = "\n".join(lines) or "(images added without connections)"
    log(f"Board: {len([x for x in names.values() if x])} images, {len(lines)} connection{'s' if len(lines) != 1 else ''} — saved in {root}")
    return {"source": str(root), "board_text": text, "board_pairs": pairs, "board_order": order, "board_extras": extras}


def thumb_fn(body):
    def fn(job):
        job["covers"] = []
        extra = build_board(body["board"], logger(job)) if isinstance(body.get("board"), dict) else {}

        def on_cover(png, rep):
            fid = uuid.uuid4().hex[:10]
            remember_file(job, fid, png)
            job["covers"].append({"id": fid, "variant": rep["variant"], "headline": rep["headline"],
                                  "readable": rep["readable_small"], "crop": rep["in_grid_crop"], "t": time.time()})

        res = thumbnail.generate(
            {"source": body.get("source", ""), "idea": body.get("idea", ""), "on_cover": on_cover, "home": team_home(),
             "engine": body.get("engine") or "designer", **extra},
            log=logger(job), step=lambda i: set_step(job, i))
        files = {}
        for p in res["pngs"] + [res["preview"]]:
            fid = uuid.uuid4().hex[:10]
            files[fid] = str(p)
            remember_file(job, fid, p)
        out_dir = str(Path(res["pngs"][0]).parent)
        job["out_dir"] = out_dir
        return {"saved_to": res["saved_to"], "folder_name": res["folder_name"], "report": res["report"],
                "images": [{"id": fid, "name": Path(p).name} for fid, p in files.items()]}
    return fn


# ---- scripts (the team's reel playbook: agent/script_style.py)
def script_fn(body):
    def fn(job):
        from agent import script_style
        log = logger(job)
        set_step(job, 0)
        if len(str(body.get("topic", "")).strip()) < 4:
            raise ValueError("Add a topic first.")
        set_step(job, 1)
        log(f"AI {groq_ai.describe()}")
        out = script_style.write(body, lambda p: cli_ai.chat_json(p, provider=cli_ai.job_provider()), log=log)
        set_step(job, 3)
        return out
    return fn


# ---- b-roll
def stock_queries(body: dict) -> dict:
    """Moments of a video → one stock-library search per moment, chosen from the whole context (not word by word),
    plus themes to keep out (so 'AI calling agent' never brings back birds calling)."""
    moments = [m for m in (body.get("moments") or []) if isinstance(m, dict) and m.get("id")][:16]
    if not moments:
        return {"q": {}, "avoid": []}
    ctx = {k: str(body.get(k) or "")[:3000] for k in ("context", "prompt", "topic", "script")}
    lines = [{"id": str(m["id"])[:8], "said": str(m.get("said") or m.get("label") or "")[:400],
              "hint": str(m.get("hint") or "")[:200]} for m in moments]
    prompt = (
        "You choose stock-footage searches (Pixabay: videos and photos) for the B-roll of one video.\n"
        "FIRST understand the whole video from everything below: what it is about, the product or service, the audience.\n"
        "THEN, for each moment, write THREE searches of 1–3 plain English words each, from most specific to broader, that would "
        "find a literal, on-topic visual for what "
        "is being said in that moment, IN THE CONTEXT OF THIS VIDEO. Read words in context, never on their own: in a video about "
        "an AI calling agent, 'calling' means phone calls (\"customer support phone call\", \"call center headset\"), never birds "
        "calling. Prefer concrete, filmable things: people at work, devices, screens, offices, money, charts, handshakes. No brand "
        "names, no people's names, no abstract words (\"value\", \"success\") on their own.\n"
        "Also list up to 8 themes a stock search could wrongly return for this video and that must be kept out "
        "(e.g. birds, wildlife, landscapes, sports) — never a theme the video is actually about.\n"
        + "".join(f"{k.capitalize()}: {v}\n" for k, v in ctx.items() if v.strip())
        + f"Moments: {json.dumps(lines, ensure_ascii=False)}\n"
        "Pixabay matches short concrete nouns best (\"call center\", \"headset\", \"smartphone call\"), not sentences. "
        "Also give each moment 2–4 'concepts': the things that must be visible in a good shot (e.g. phone, headset, office).\n"
        'Return JSON: {"q": {"<moment id>": ["specific search", "second search", "broader search"], ...}, '
        '"concepts": {"<moment id>": ["thing", ...], ...}, "avoid": ["theme", ...]}'
    )
    res = cli_ai.chat_json(prompt, provider=cli_ai.job_provider())   # the job's AI, or Claude when none
    clean = lambda v: re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 \-]", " ", str(v))).strip()[:60]
    q = {}
    for k, v in (res.get("q") or {}).items():
        vs = [clean(x) for x in (v if isinstance(v, list) else [v]) if clean(x)][:3]
        if vs:
            q[str(k)] = vs
    concepts = {str(k): [clean(x).lower() for x in (v if isinstance(v, list) else [v]) if clean(x)][:4] for k, v in (res.get("concepts") or {}).items()}
    avoid = [re.sub(r"[^a-z \-]", "", str(a).lower()).strip()[:30] for a in (res.get("avoid") or [])][:12]
    return {"q": q, "concepts": concepts, "avoid": [a for a in avoid if a]}


def stock_pick(body: dict) -> dict:
    """The AI looks at what Pixabay actually returned for each moment (tags, video/photo, length, shape) and keeps only
    the results that really show what is said there, best first. Moments with nothing good come back empty."""
    groups = [g for g in (body.get("groups") or []) if isinstance(g, dict) and g.get("id")][:16]
    if not groups:
        return {"pick": {}}
    ctx = {k: str(body.get(k) or "")[:2000] for k in ("context", "prompt", "topic")}
    rows = [{"id": str(g["id"])[:8], "said": str(g.get("said") or "")[:300], "concepts": g.get("concepts") or [],
             "candidates": [{"c": str(c.get("id"))[:16], "tags": str(c.get("tags") or "")[:160], "kind": str(c.get("kind") or "")[:12],
                             "secs": c.get("dur") or 0, "vertical": bool(c.get("v"))} for c in (g.get("cands") or [])[:14]]} for g in groups]
    prompt = (
        "You are a B-roll editor choosing stock clips for one video. You can't see the clips: judge each candidate by its tags "
        "(Pixabay's own description of what is in it), whether it is a video or photo, its length and its shape.\n"
        "For each moment, keep ONLY candidates that would really show what is being said there, in the context of this video. "
        "A word that matches by accident is a reject (in a video about an AI calling agent, a bird 'calling' is a reject; a "
        "'cable car' for 'connecting' is a reject). Prefer: videos over photos, vertical over horizontal, people and devices doing "
        "the thing over symbols, real business settings over clip-art. Order the keepers best first, at most 6. If none fit, "
        "return an empty list for that moment.\n"
        + "".join(f"{k.capitalize()}: {v}\n" for k, v in ctx.items() if v.strip())
        + f"Moments with candidates: {json.dumps(rows, ensure_ascii=False)}\n"
        'Return JSON: {"pick": {"<moment id>": ["<candidate c>", ...], ...}}'
    )
    res = cli_ai.chat_json(prompt, provider=cli_ai.job_provider())   # the job's AI, or Claude when none
    pick = {}
    for k, v in (res.get("pick") or {}).items():
        if isinstance(v, list):
            pick[str(k)] = [str(x)[:16] for x in v][:6]
    return {"pick": pick}


def _broll_words(raw) -> list:
    """Caption word timings from the project, as (start, end, word) — accepts {t,a,b} objects or [a, b, t] lists."""
    out = []
    for w in (raw or [])[:6000]:
        try:
            if isinstance(w, dict):
                a, b, t = float(w.get("a")), float(w.get("b")), str(w.get("t") or w.get("w") or "")
            else:
                a, b, t = float(w[0]), float(w[1]), str(w[2])
        except Exception:
            continue
        if t.strip():
            out.append((a, b, t.strip()))
    return out


def broll_fn(body):
    def fn(job):
        log = logger(job)
        set_step(job, 0)
        script = body.get("script", "").strip()
        lines = [l.strip() for l in re.split(r"(?<=[.!?।])\s+", re.sub(r"\n+", " ", script)) if len(l.strip()) > 2][:80]
        if len(lines) < 2:                                  # captions / notes without full stops: cut at commas or every ~12 words
            words = re.sub(r"\s+", " ", script).split(" ")
            lines, cur = [], []
            for w in words:
                cur.append(w)
                if len(cur) >= 12 or (w.endswith((",", ";", ":")) and len(cur) >= 5):
                    lines.append(" ".join(cur)); cur = []
            if cur:
                lines.append(" ".join(cur))
            lines = [l for l in lines if len(l) > 2][:80]
        if not lines or len(script.split()) < 3:
            raise ValueError("Add a script, captions, or a line about the reel — any one of them is enough.")
        pace = float(body.get("pace") or 2.5)
        t, timed = 0.0, []
        for l in lines:
            dur = max(2.0, len(l.split()) / pace)
            timed.append({"i": len(timed), "start": round(t, 1), "end": round(t + dur, 1), "line": l})
            t += dur
        words = _broll_words(body.get("words"))
        if words and abs(len(words) - sum(len(r["line"].split()) for r in timed)) <= 0.3 * len(words):
            k = 0                     # the captions match the script: time every line to when it is really said
            for r in timed:
                n = len(r["line"].split())
                seg = words[k:k + n] or words[-1:]
                r["start"], r["end"] = round(seg[0][0], 1), round(max(seg[-1][1], seg[0][0] + 0.8), 1)
                k += n
            t = timed[-1]["end"]
            log("Timed every line to the captions (real spoken times)")
        elif words:
            log("The captions don't match this script word for word — lines are timed by talking speed instead")
        set_step(job, 1)
        style, aspect, source = body.get("style", ""), "9:16", body.get("source", "ai")
        log(f"Settings: {len(timed)} lines · {t:.0f}s total · {aspect} · AI {groq_ai.describe()}")
        set_step(job, 2)
        context, topic = str(body.get("context") or "").strip()[:4000], str(body.get("topic") or "").strip()[:300]
        spoken = str(body.get("transcript") or "").strip()[:12000] or " ".join(w[2] for w in words)[:12000]
        prompt = (
            "You are a video editor planning B-roll for an Instagram Reel (vertical 9:16; presenter SB).\n"
            "FIRST analyse everything below together, thoroughly: the creator's context, the topic, the full script and what was "
            "actually said in the captions. Work out the subject, the audience, the message of each beat, the facts and numbers that "
            "must be shown, and the moments that need proof on screen. THEN, for EVERY numbered voiceover line, choose the shot that "
            "best shows what is being said at that moment.\n"
            + (f"Creator's context: {context}\n" if context else "")
            + (f"Topic: {topic}\n" if topic else "")
            + (f"What was actually said (captions): {spoken}\n" if spoken else "")
            + f"Visual style: {style}. Aspect ratio: {aspect}.\n"
            "shot types: Close-up, Screen recording, Wide establishing, Over-the-shoulder, Motion graphic, Overhead flat-lay, Reaction cut, Text callout.\n"
            "Use 'Screen recording' for anything happening inside the software or a website, 'Motion graphic' for numbers and ₹ figures.\n"
            "ai_prompt: one vivid sentence for an AI video/image generator (subject, action, setting, light, camera). "
            "stock: 2-4 words to search on a stock site.\n"
            f"Lines: {json.dumps(timed, ensure_ascii=False)}\n"
            'Return JSON: {"shots":[{"i":0,"type":"Close-up","ai_prompt":"...","stock":"..."}]}'
        )
        res = cli_ai.chat_json(prompt, provider=cli_ai.job_provider())
        set_step(job, 4)
        by_i = {int(s.get("i", -1)): s for s in res.get("shots", []) if isinstance(s, dict)}
        shots = []
        for row in timed:
            s = by_i.get(row["i"], {})
            shots.append({**row, "type": s.get("type") or "Close-up", "ai": s.get("ai_prompt") or row["line"],
                          "stock": s.get("stock") or "", "source": source})
        log(f"✓ {len(shots)} shots ({sum(1 for r in timed if r['i'] in by_i)} written by AI)")
        clips = []
        n = max(0, min(int(body.get("clips") or body.get("flow_clips") or 0), 12, len(shots)))
        if body.get("engine") in ("heygen", "flow") and n:   # 'flow' = a dashboard from before Google Flow was replaced
            set_step(job, 5)
            out = Path(body.get("out") or (Path.home() / "Movies" / "Creator Studio B-roll")) / time.strftime("%Y-%m-%d %H%M")
            job["out_dir"] = str(out)
            # spread the clips over the video: every k-th shot
            pick = [round(i * (len(shots) - 1) / max(n - 1, 1)) for i in range(n)] if n > 1 else [0]
            log(f"HeyGen: making {n} clip{'s' if n > 1 else ''} ({aspect}) — shots " + ", ".join(str(i + 1) for i in pick))
            for k, i in enumerate(pick):
                sh = shots[i]
                prompt = (f"{sh['ai']} Style: {style or 'clean, modern, cinematic, natural light'}. "
                          f"{'Vertical 9:16' if aspect == '9:16' else 'Widescreen 16:9'} framing. No text, no logos, no watermarks.")
                try:
                    f = heygen_gen.generate("video", prompt, out, aspect=aspect, name=f"{i + 1:02d} {sh['type']}", log=log,
                                            seconds=max(5, min(15, round(float(sh.get("end", 0)) - float(sh.get("start", 0))))))
                    fid = uuid.uuid4().hex[:10]
                    remember_file(job, fid, f)
                    sh["clip"] = {"id": fid, "name": f.name}
                    clips.append(sh["clip"])
                except cli_ai.Cancelled:
                    raise
                except Exception as e:
                    log(f"⚠ HeyGen clip for shot {i + 1} failed: {e}")
                    if k == 0 and isinstance(e, heygen_gen.HeygenError) and ("key" in str(e).lower() or "credits" in str(e).lower() or "node" in str(e).lower()):
                        raise
            log(f"✓ {len(clips)} of {n} HeyGen clips saved to {out}")
        return {"shots": shots, "clips": clips, "saved_to": job.get("out_dir", "")}
    return fn


# ---- video edit (Captions → B-roll Lab → viral-video-editor skill → HyperFrames)
_EDIT_READY = {"t": 0.0, "v": {}}


def edit_ready() -> dict:
    if time.time() - _EDIT_READY["t"] > 60:
        try:
            _EDIT_READY["v"] = edit.ready()
        except Exception as e:
            _EDIT_READY["v"] = {"ok": False, "why": str(e)[:200]}
        _EDIT_READY["t"] = time.time()
    return _EDIT_READY["v"]


def edit_fn(body):
    def fn(job):
        return edit.run(body, job, logger(job), lambda i: set_step(job, i), lambda fid, path: remember_file(job, fid, path))
    return fn


# ---- SB Ads and other skill-made videos (B-roll Lab → a skill shown as a B-roll option)
_ADS_READY = {"t": 0.0, "v": {}}


def ads_ready() -> dict:
    if time.time() - _ADS_READY["t"] > 60:
        try:
            _ADS_READY["v"] = sbads.ready()
        except Exception as e:
            _ADS_READY["v"] = {"ok": False, "why": str(e)[:200]}
        _ADS_READY["t"] = time.time()
    return _ADS_READY["v"]


def ads_fn(body):
    def fn(job):
        return sbads.run(body, job, logger(job), lambda i: set_step(job, i), lambda fid, path: remember_file(job, fid, path))
    return fn


THUMB_STEPS = thumbnail.STEPS
SCRIPT_STEPS = ["Hook", "Outline", "Write script", "Polish"]
BROLL_STEPS = ["Split script", "Time each line", "Pick shot types", "Write prompts", "Stock keywords", "HeyGen clips"]
CAPTION_STEPS = ["Get the file", "Transcribe", "AI checks", "AI verifies", "Captions"]


def _asr_ok() -> bool:
    from agent.transcribe import asr_available
    return asr_available()


def captions_fn(body):
    body = {k: v for k, v in body.items() if k != "file"}   # the local-test path option is never taken from a request
    def fn(job):
        from agent import transcribe
        return transcribe.transcribe(body, logger(job), lambda i: set_step(job, i))
    return fn


def clips_fn(body):
    def fn(job):
        if body.get("action") == "get":
            from agent import fetch_video
            return fetch_video.get(body, logger(job), lambda i: set_step(job, i), lambda path: remember_file(job, "video", path))
        from agent import clips
        return clips.run(body, logger(job), lambda i: set_step(job, i))
    return fn


# ------------------------------------------------------------------ http
class Handler(BaseHTTPRequestHandler):
    server_version = "StudioRunner/" + VERSION

    def log_message(self, *a):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", self.headers.get("Origin") or "*")
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Runner-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _send(self, code, obj=None, raw=None, ctype="application/json"):
        data = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _authed(self, q=None):
        given = self.headers.get("X-Runner-Token") or (q or {}).get("token", [""])[0]
        global TOKEN
        if not given:
            return False
        if secrets.compare_digest(given, TOKEN):
            return True
        # setup from the dashboard may have written a new token while this runner was already running,
        # and every browser that ever connected this computer keeps its own token (runner-tokens, one per line)
        try:
            fresh = (HOME / "runner-token").read_text().strip()
        except Exception:
            fresh = ""
        if fresh and fresh != TOKEN and secrets.compare_digest(given, fresh):
            TOKEN = fresh
            return True
        try:
            more = (HOME / "runner-tokens").read_text().split()
        except Exception:
            more = []
        return any(len(t) >= 16 and secrets.compare_digest(given, t) for t in more)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/health":
            info = {"ok": True, "app": "creator-studio-runner", "version": VERSION, "paired": self._authed(q)}
            if info["paired"]:
                info.update(providers=cli_ai.installed(), busy=runner_busy(), platform=platform.system(), drive=drive_connected(),
                            models={"claude": CLAUDE_MODELS, "codex": {"": "Default"}, "antigravity": agy_models()},
                            heygen=heygen_gen.status(),
                            ffmpeg=compress_tools(), apple=platform.system() == "Darwin" and platform.machine() == "arm64",
                            worker=worker.public_state(), asr=_asr_ok(), edit=edit_ready(), sbads=ads_ready(),
                            ai_fp=ai_accounts.fingerprint(), ai_accounts=[a["id"] for a in ai_accounts.public()],
                            skills_fp=skills.fingerprint())
            return self._send(200, info)
        if not self._authed(q):
            return self._send(401, {"error": "Wrong or missing pairing token"})
        if u.path == "/ai/accounts":
            return self._send(200, {"accounts": ai_accounts.public(), "fp": ai_accounts.fingerprint()})
        if u.path == "/ai/local-login":   # Admin → Connect GPT → "Use this Mac's Codex login" (localhost + pairing token only)
            f = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex")) / "auth.json"
            try:
                data = f.read_text() if f.exists() and f.stat().st_size < 200_000 else ""
            except Exception:
                data = ""
            return self._send(200, {"codex": data or None})
        if u.path == "/ai/skills":
            return self._send(200, {"custom": skills.custom_ids(), "fp": skills.fingerprint()})
        if u.path == "/ai/usage":
            return self._send(200, {"accounts": usage.accounts(), "now": time.time()})
        if u.path == "/ai/check":
            return self._send(200, AI_CHECK.get(q.get("id", [""])[0]) or {"status": "none"})
        if u.path == "/credits":
            acct = q.get("acct", [""])[0][:40]
            qc = (usage.QUOTA.get("claude") or {})
            if qc.get("source") != "plan" or qc.get("account", "") != acct or time.time() - float(qc.get("t") or 0) > 300:
                probe_quota("claude", acct)   # keep the live meter fresh (at most once a minute)
            jobs = [j for j in q.get("jobs", [""])[0].split(",") if re.fullmatch(r"[a-f0-9]{12}", j)][:6]
            return self._send(200, {"summary": usage.summary(q.get("job", [""])[0], jobs),
                                    "probing": [p for p, t in QUOTA_PROBE["busy"].items() if t], "now": time.time()})
        if u.path == "/jobs/active":
            kind = (q.get("kind") or [""])[0] if isinstance(q, dict) else ""
            live = [j for j in JOBS.values() if j["status"] in ("queued", "running") and (not kind or j["kind"] == kind)]   # several run at once
            j = live[-1] if live else None
            return self._send(200, {"job": j and {"id": j["id"], "kind": j["kind"], "status": j["status"], "meta": j["meta"], "started": j["started"]}})
        m = re.fullmatch(r"/jobs/([a-f0-9]{12})", u.path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._send(404, {"error": "No such job"})
            return self._send(200, job_view(job, int(q.get("since", ["0"])[0] or 0), int(q.get("ev", ["0"])[0] or 0)))
        if u.path == "/file":
            path = known_file(q.get("job", [""])[0], q.get("id", [""])[0])
            if not path or not Path(path).exists():
                return self._send(404, {"error": "No such file"})
            size = Path(path).stat().st_size
            m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
            if m and size and (m.group(1) or m.group(2)):        # seeking in the Editing Studio check player
                if m.group(1):
                    a0, b0 = int(m.group(1)), int(m.group(2) or size - 1)
                else:
                    a0, b0 = max(0, size - int(m.group(2))), size - 1
                b0 = min(b0, size - 1)
                if a0 > b0:
                    self.send_response(416); self._cors(); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers()
                    return
                self.send_response(206)
                self._cors()
                self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {a0}-{b0}/{size}")
                self.send_header("Content-Length", str(b0 - a0 + 1))
                self.end_headers()
                with open(path, "rb") as fh:
                    fh.seek(a0); left = b0 - a0 + 1
                    while left > 0:
                        chunk = fh.read(min(left, 1024 * 1024))
                        if not chunk:
                            break
                        self.wfile.write(chunk); left -= len(chunk)
                return
            if size < 20 * 1024 * 1024:
                return self._send(200, raw=Path(path).read_bytes(), ctype=mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", f'attachment; filename="{Path(path).name.encode("ascii", "ignore").decode() or "video.mp4"}"')
            self.end_headers()
            with open(path, "rb") as fh:
                shutil.copyfileobj(fh, self.wfile, 4 * 1024 * 1024)
            return
        # ---- fast Drive: list a link in ~1 s, thumbnails, and streaming video (with seeking) for previews
        if u.path == "/drive/list":
            from agent import drive_live
            if not drive_connected():
                return self._send(409, {"error": "Google Drive isn't connected on this computer."})
            try:
                return self._send(200, {"files": drive_live.list_link(q.get("link", [""])[0], q.get("audio", ["0"])[0] == "1")})
            except drive_live.LiveError as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:
                return self._send(502, {"error": f"Drive didn't answer ({type(e).__name__})"})
        if u.path == "/drive/assets":          # B-roll Lab: every photo and video in a folder (and its sub-folders)
            from agent import drive_live
            if not drive_connected():
                return self._send(409, {"error": "Google Drive isn't connected on this computer yet — it connects by itself once this computer is unlocked with the team access code."})
            try:
                return self._send(200, {"files": drive_live.list_assets(q.get("link", [""])[0])})
            except drive_live.LiveError as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:
                return self._send(502, {"error": f"Drive didn't answer ({type(e).__name__})"})
        if u.path in ("/drive/thumb", "/drive/stream"):
            from agent import drive_live
            fid = q.get("id", [""])[0]
            if not re.fullmatch(r"[A-Za-z0-9_-]{10,}", fid) or not drive_connected():
                return self._send(404, {"error": "No such file"})
            if u.path == "/drive/thumb":
                try:
                    data, ctype = drive_live.thumb(fid)
                except Exception:
                    return self._send(404, {"error": "No thumbnail"})
                self.send_response(200); self._cors()
                self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "private, max-age=3600"); self.end_headers()
                self.wfile.write(data)
                return
            try:
                up = drive_live.stream(fid, self.headers.get("Range"))
            except Exception as e:
                return self._send(404, {"error": str(e)[:200]})
            try:
                self.send_response(up.status_code); self._cors()
                for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                    if up.headers.get(h):
                        self.send_header(h, up.headers[h])
                if not up.headers.get("Accept-Ranges"):
                    self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                for chunk in up.iter_content(256 * 1024):
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass          # the player jumped elsewhere — normal while seeking
            finally:
                up.close()
            return
        return self._send(404, {"error": "Not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if not self._authed():
            return self._send(401, {"error": "Wrong or missing pairing token"})
        if u.path == "/restart":   # the background service starts it again with the newest code
            live = [j for j in JOBS.values() if j.get("status") in ("queued", "running")]
            if live:
                return self._send(409, {"error": "A run is still going on this computer — restart after it finishes."})
            threading.Timer(0.6, lambda: os._exit(0)).start()
            return self._send(200, {"ok": True, "restarting": True})
        if u.path == "/local/upload":
            q = parse_qs(u.query)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0:
                    raise ValueError("Empty upload")
                return self._send(200, local_upload(self.rfile, length, q.get("name", ["video.mp4"])[0]))
            except Exception as e:
                self.close_connection = True
                return self._send(400, {"error": str(e)[:300]})
        if u.path == "/drive/upload":
            q = parse_qs(u.query)
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0:
                    raise ValueError("Empty upload")
                res = drive_upload_stream(self.rfile, length, q.get("name", ["video.mp4"])[0], q.get("folder", [""])[0])
                print(f"  Uploaded a video to Drive ({length / 1024 ** 3:.2f} GB) for the cloud compressor.", flush=True)
                return self._send(200, res)
            except Exception as e:
                self.close_connection = True
                return self._send(400, {"error": str(e)[:300]})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            return self._send(400, {"error": "Bad JSON"})
        if u.path == "/drive":
            if "home" in body:      # the team's Drive folder: every output from this computer is saved there
                try:
                    set_home(str(body.get("home") or ""))
                except Exception as e:
                    return self._send(400, {"error": str(e)})
                if not body.get("key") and not body.get("remove"):
                    return self._send(200, {"ok": True, "drive": drive_connected(), "home": bool(team_home())})
            if body.get("remove"):
                for k in ("GDRIVE_OAUTH_JSON", "GDRIVE_SA_JSON"):
                    os.environ.pop(k, None)
                (HOME / "gdrive.json").unlink(missing_ok=True)
                return self._send(200, {"ok": True, "drive": False})
            try:
                who = save_drive_secret(body.get("key", ""))
            except Exception as e:
                return self._send(400, {"error": str(e)})
            print(f"  Google Drive connected{(' as ' + who) if who else ''}.", flush=True)
            return self._send(200, {"ok": True, "drive": True, "account": who})
        m = re.fullmatch(r"/jobs/([a-f0-9]{12})/review", u.path)
        if m:                                    # Editing Studio: the team's answer to "Your check"
            if not review.answer(m.group(1), body):
                return self._send(409, {"error": "That job isn't waiting for a check any more."})
            return self._send(200, {"ok": True})
        if u.path == "/jobs/cancel-all":           # Runs → Cancel all: every queued or running job on this computer, team jobs too
            live = [j for j in list(JOBS.values()) if j.get("status") in ("queued", "running")]
            for j in live:
                cancel_job(j)
            return self._send(200, {"ok": True, "stopped": len(live), "ids": [j["id"] for j in live]})
        m = re.fullmatch(r"/jobs/([a-f0-9]{12})/cancel", u.path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._send(404, {"error": "No such job"})
            cancel_job(job)
            return self._send(200, {"ok": True, "status": job["status"]})
        if u.path == "/github/key":   # the team key, from this computer's own dashboard only (localhost + pairing token)
            key = str(body.get("key") or "").strip()
            if key and not re.fullmatch(r"[A-Za-z0-9_]{20,255}", key):
                return self._send(400, {"error": "That isn't a GitHub key"})
            f = HOME / "github.key"
            try:
                HOME.mkdir(parents=True, exist_ok=True)
                if key:
                    f.write_text(key)
                    try:
                        f.chmod(0o600)
                    except Exception:
                        pass
                else:
                    f.unlink(missing_ok=True)
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(500, {"error": str(e)[:200]})
        if u.path == "/heygen/check":   # Admin → Test key: the key typed in (or the saved one), checked with HeyGen, nothing charged
            return self._send(200, heygen_gen.check_key(str(body.get("key") or "") or None))
        if u.path == "/heygen/key":   # same as Pixabay: only this computer's own dashboard, over localhost
            try:
                edit.save_heygen_key(str(body.get("key") or ""))
                _EDIT_READY["t"] = 0
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(400, {"error": str(e)[:200]})
        if u.path == "/pixabay/key":   # this computer's own dashboard hands over the team's Pixabay key (never via the relay)
            try:
                edit.save_pixabay_key(str(body.get("key") or ""))
                _EDIT_READY["t"] = 0
                return self._send(200, {"ok": True})
            except Exception as e:
                return self._send(400, {"error": str(e)[:200]})
        if u.path == "/worker":
            return self._send(200, worker.configure(body))
        if u.path == "/worker/job":      # this computer's own dashboard saw a team job for it on the channel: hand it over
            return self._send(200, worker.inject(body.get("msg") or {}, body.get("at")))
        if u.path == "/ai/accounts":     # this computer's own dashboard hands over the team's AI accounts (never via the relay)
            n = ai_accounts.set_all(body.get("accounts") or [])
            return self._send(200, {"ok": True, "count": n, "fp": ai_accounts.fingerprint()})
        if u.path == "/ai/skills":       # this computer's own dashboard hands over the team's added skills (localhost only)
            n = skills.set_custom(body.get("skills") or [])
            return self._send(200, {"ok": True, "count": n, "fp": skills.fingerprint()})
        if u.path == "/ai/stock-pick":       # B-roll assets: the AI keeps only results that really show each moment
            try:
                return self._send(200, stock_pick(body))
            except Exception as e:
                return self._send(500, {"error": str(e)[:300]})
        if u.path == "/ai/stock-queries":   # B-roll assets: the AI turns each moment into a stock search that fits the topic
            try:
                return self._send(200, stock_queries(body))
            except Exception as e:
                return self._send(500, {"error": str(e)[:300]})
        if u.path == "/ai/check":
            aid = str(body.get("id") or "")
            if not ai_accounts.get(aid):
                return self._send(404, {"error": "That account isn't on this computer yet."})
            models = [m for m in (body.get("models") or []) if isinstance(m, str) and re.fullmatch(r"[A-Za-z0-9.\-_]{0,40}", m)][:8]
            AI_CHECK[aid] = {"status": "running", "models": {}, "t": time.time()}
            threading.Thread(target=ai_check, args=(aid, models or [""]), daemon=True).start()
            return self._send(202, {"ok": True})
        if u.path == "/credits/probe":
            started = probe_quota(str(body.get("provider", "")), str(body.get("account", "") or "")[:40])
            return self._send(200, {"ok": True, "started": bool(started), "busy": runner_busy()})
        if u.path.startswith("/run/"):
            code, payload = start_tool(u.path, body)
            return self._send(code, payload)
        if u.path == "/reveal":
            job = JOBS.get(body.get("job", ""))
            folder = job and job.get("out_dir")
            if not folder:
                return self._send(404, {"error": "Nothing to open"})
            opener = {"Darwin": ["open"], "Windows": ["explorer"]}.get(platform.system(), ["xdg-open"])
            subprocess.Popen(opener + [folder])
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "Not found"})


def worker_health() -> dict:
    return {"providers": cli_ai.installed(), "busy": runner_busy(), "drive": drive_connected(), "home": bool(team_home()), "version": VERSION,
            "asr": _asr_ok(),
            "models": {"claude": CLAUDE_MODELS, "codex": {"": "Default"}, "antigravity": AGY_MODELS or {"": "Default"}},
            "heygen": heygen_gen.status(),
            "ffmpeg": compress_tools(), "apple": platform.system() == "Darwin" and platform.machine() == "arm64",
            "platform": platform.system(), "edit": {k: v for k, v in edit_ready().items() if k in ("ok", "why")},
            "sbads": {k: v for k, v in ads_ready().items() if k in ("ok", "why", "sfx")}}


def job_view(job: dict, since: int = 0, ev_since: int = 0) -> dict:
    """What /jobs/<id> returns — also what a Studio laptop sends to the person who asked for the run."""
    out = {k: job[k] for k in ("id", "kind", "status", "step", "steps", "result", "error", "started", "ended", "step_times", "meta")}
    out["covers"] = job.get("covers", [])
    if job.get("review"):
        out["review"] = job["review"]
    if job.get("acct_use"):
        out["acct_use"] = job["acct_use"]
    out["usage"] = job.get("usage") or (usage.summary(job["id"]) if job["status"] in ("queued", "running") else {})
    out["log"], out["log_total"] = job["log"][since:], len(job["log"])
    out["log_t"], out["log_step"], out["now"] = job["log_t"][since:], job["log_step"][since:], time.time()
    ev = job.get("events", [])
    out["events"], out["events_total"] = ev[ev_since:], len(ev)
    return out


def cancel_job(job: dict):
    if job["status"] in ("queued", "running"):
        was = job["status"]
        job["status"] = "cancelled"   # dashboard sees it at once
        job["error"] = "Stopped by you"
        ev = JOB_CANCEL.get(job["id"])
        if was == "running" and ev is not None:
            ev.set()                     # kills this job's running claude/codex/ffmpeg step and unwinds it (others keep going)
        else:
            _append(job, "■ Stopped by you")
            job["ended"] = time.time()
        print(f"[{job['kind']} {job['id']}] cancel requested", flush=True)


def picked_ai(body: dict, account: str) -> tuple[str, str]:
    """HARD RULE: the AI picked for the run, and only that — the account's AI when an account was picked, else the
    provider the dashboard sent. Returns (provider, model) with the model kept only when it belongs to that AI."""
    prov = (ai_accounts.provider_of(account) if account else "") or str(body.get("provider") or "claude").lower()
    if prov not in cli_ai.LOCAL_PROVIDERS:
        prov = "claude"
    model = str(body.get("model") or "").strip()
    if prov == "claude" and model and model not in CLAUDE_MODELS and not re.fullmatch(r"claude-[a-z0-9.\-]+", model):
        model = ""
    if prov != "claude" and (model.startswith("claude") or not re.fullmatch(r"[A-Za-z0-9.\-_/]*", model)):
        model = ""
    return prov, model


def need_ai(prov: str):
    """None when the picked AI can run here, else the error to send back."""
    if not cli_ai.installed().get(prov):
        return 400, {"error": f"{cli_ai.NAMES.get(prov, prov)} isn't installed on this computer — this run uses only the AI you picked. Install it (Settings → AI CLIs) or pick another AI in Build with."}
    return None


def start_tool(path: str, body: dict):
    """Check a run request and start it. Used by the HTTP API and by Studio-laptop sharing. Returns (http code, payload)."""
    if path == "/run/debug":
        return start_debug(body)
    skill_ids = list(dict.fromkeys(str(x) for x in [*(body.get("skills") or []), *(body.get("also_skills") or [])] if isinstance(x, str)))[:8]   # every skill picked: the AI reads all of them
    account = str(body.get("account") or "").strip()
    if account and not ai_accounts.get(account):
        # HARD RULE: never another AI or this computer's own login instead of the picked account
        where = "the Studio device" if body.get("account_strict") or body.get("_team") else "this computer"
        return 409, {"error": f"The AI account picked for this run isn't on {where} yet — open the dashboard there once (it hands the team's AI accounts to its runner), then run again.",
                     "need_accounts": True}
    if account and (ai_accounts.get(account) or {}).get("debug"):   # the debugger's Claude only debugs, never runs a feature
        return 400, {"error": "That Claude account is the team's AI debugger — it only analyses and fixes errors. Pick another AI account in Build with."}
    if body.get("account_strict") and not account and path != "/run/compress":
        return 400, {"error": "Pick one of the AI accounts you were given."}
    if account and path != "/run/compress":
        body = {**body, "provider": ai_accounts.provider_of(account)}
    if path == "/run/compress":
        if not compress_tools():
            return 400, {"error": "FFmpeg isn't installed on this computer. Mac: brew install ffmpeg · Windows: winget install Gyan.FFmpeg — then restart the runner."}
        job = new_job("compress", ["Find videos", "Compress", "Save"], {"brief": {"title": str(body.get("title") or "")[:80]}})
        run_job(job, "none", compress_fn(body))
        return 202, {"job": job["id"]}
    if path == "/run/captions":
        prov, cmodel = picked_ai(body, account)
        bad = need_ai(prov)
        if bad:
            return bad
        if not _asr_ok():   # the on-device speech model listens; the picked AI checks
            return 400, {"error": "The on-device speech model isn't installed yet — restart this computer's runner once so it updates."}
        if not compress_tools():
            return 400, {"error": "FFmpeg isn't installed on this computer. Mac: brew install ffmpeg — then restart the runner."}
        job = new_job("captions", CAPTION_STEPS, {"brief": {"title": str(body.get("name") or "")[:80]}, "provider": prov})
        run_job(job, prov, captions_fn(body), cmodel, "", account, skill_ids)
        return 202, {"job": job["id"]}
    if path == "/run/clips":   # Clipping Studio: listen to a long video and choose its best moments, write a clip's post
        from agent import clips
        prov, cmodel = picked_ai(body, account)
        action = body.get("action")
        bad = None if action == "get" else need_ai(prov)      # fetching a link needs no AI
        if bad:
            return bad
        if action not in clips.STEPS:
            return 400, {"error": "Unknown Clipping Studio job."}
        if action == "find":
            if not _asr_ok():
                return 400, {"error": "The on-device speech model isn't installed yet — restart this computer's runner once so it updates."}
            if not compress_tools():
                return 400, {"error": "FFmpeg isn't installed on this computer. Mac: brew install ffmpeg — then restart the runner."}
        if action == "get" and not compress_tools():
            return 400, {"error": "FFmpeg isn't installed on this computer. Mac: brew install ffmpeg — then restart the runner."}
        job = new_job("clips", clips.STEPS[action], {"brief": {"title": str(body.get("title") or "")[:80]}, "provider": prov, "listens": action == "find", "gets": action == "get"})
        run_job(job, prov, clips_fn(body), cmodel, "", account, skill_ids)
        return 202, {"job": job["id"]}
    if path == "/run/broll" and body.get("engine") in ("sbads", "skill"):
        sid = str(body.get("skill") or sbads.SKILL_ID)
        if not skills.ID_RE.match(sid):
            return 400, {"error": "Unknown skill"}
        if sid == sbads.SKILL_ID:
            _ADS_READY["t"] = 0
            st = ads_ready()
            if not st.get("ok"):
                return 400, {"error": "This computer can't make SB Ads yet: " + (st.get("why") or "update the runner")}
        prov, model = picked_ai(body, account)
        bad = need_ai(prov)
        if bad:
            return bad
        v = body.get("video") if isinstance(body.get("video"), dict) else {}
        if not any(v.get(k) for k in ("local_id", "blobs", "drive", "url")):
            return 400, {"error": "Add the talking clip first."}
        job = new_job("broll", sbads.STEPS if sid == sbads.SKILL_ID else sbads.SKILL_RV_STEPS if body.get("review") else sbads.SKILL_STEPS,
                      {"brief": {"title": str(body.get("title") or "SB Ad")[:80], "source": "skill:" + sid},
                       "provider": prov, "model": model, "effort": str(body.get("effort") or "")})
        run_job(job, prov, ads_fn(body), model, str(body.get("effort") or ""), account,
                [x for x in skill_ids if x != sid])   # the other skills ticked for Editing Studio are read too
        return 202, {"job": job["id"]}
    if path == "/run/broll" and body.get("engine") == "edit":
        _EDIT_READY["t"] = 0
        st = edit_ready()
        if not st.get("ok"):
            return 400, {"error": "This computer can't edit videos yet: " + (st.get("why") or "update the runner")}
        prov, model = picked_ai(body, account)
        bad = need_ai(prov)
        if bad:
            return bad
        job = new_job("broll", edit.STEPS, {"brief": {"title": str(body.get("title") or "Video edit")[:80], "source": "edit"},
                                            "provider": prov, "model": model, "effort": str(body.get("effort") or "")})
        run_job(job, prov, edit_fn(body), model, str(body.get("effort") or ""), account,
                [x for x in skill_ids if x != "viral-video-editor"])   # the video editor already works from that skill
        return 202, {"job": job["id"]}
    provider = (body.get("provider") or "claude").lower()
    if provider not in cli_ai.LOCAL_PROVIDERS:
        return 400, {"error": "provider must be claude, codex or antigravity"}
    model = str(body.get("model") or "").strip()
    if provider == "claude" and model and model not in CLAUDE_MODELS and not re.fullmatch(r"claude-[a-z0-9.\-]+", model):
        return 400, {"error": f"Unknown Claude model: {model}"}
    if provider in ("codex", "antigravity") and model and not re.fullmatch(r"[A-Za-z0-9.\-_/]+", model):
        return 400, {"error": f"Unknown Codex model: {model}"}
    effort = str(body.get("effort") or "").strip().lower()
    if effort and effort not in ("low", "medium", "high", "xhigh", "max"):
        return 400, {"error": f"Unknown effort level: {effort}"}
    if not cli_ai.installed().get(provider):
        return 400, {"error": f"`{provider}` isn't installed on this computer (or not on PATH)"}
    kinds = {"/run/thumbnail": ("thumbnail", THUMB_STEPS, thumb_fn), "/run/script": ("script", SCRIPT_STEPS, script_fn),
             "/run/broll": ("broll", BROLL_STEPS, broll_fn)}
    if path not in kinds:
        return 404, {"error": "Not found"}
    kind, steps, make = kinds[path]
    job = new_job(kind, steps, {"brief": {k: body.get(k) for k in ("source", "idea", "topic", "title") if body.get(k)},
                                "provider": provider, "model": model, "effort": effort})
    run_job(job, provider, make(body), model, effort, account, skill_ids)
    return 202, {"job": job["id"]}


def start_debug(body: dict):
    """Admin → Security picks one Claude account as the debugger; Analyze / Debug & fix on any error comes here."""
    from agent import debug
    if not cli_ai.installed().get("claude"):
        return 400, {"error": "Claude Code isn't installed on this computer — Settings → AI CLIs shows the one-line install."}
    acct = str(body.get("debug_account") or "").strip()
    note = ""
    if acct and ai_accounts.provider_of(acct) != "claude":   # HARD RULE: the picked debugger account, never this computer's own login
        return 409, {"error": "The debugger's Claude account isn't on this computer yet — the dashboard hands it over and tries again.", "need_accounts": True}
    mode = "fix" if body.get("mode") == "fix" else "analyze"
    model = str(body.get("model") or "").strip()
    if model and model not in CLAUDE_MODELS and not re.fullmatch(r"claude-[a-z0-9.\-]+", model):
        model = ""                     # the run's own model may be a GPT one: the debugger is always Claude
    body = {**body, "model": model}
    ref = JOBS.get(str(body.get("job") or ""))
    run_log = list(ref.get("log") or []) if ref else None
    job = new_job("debug", debug.FIX_STEPS if mode == "fix" else debug.STEPS,
                  {"brief": {"title": ("Debug & fix · " if mode == "fix" else "Analyze · ") + str((body.get("error") or {}).get("code") or "error")[:40]},
                   "provider": "claude", "model": str(body.get("model") or ""), "effort": ""})
    if note:
        _append(job, note)

    def fn(j):
        return debug.run(j, body, logger(j), set_step, run_log)
    run_job(job, "claude", fn, str(body.get("model") or ""), "", acct, [])
    return 202, {"job": job["id"]}


# ---- compressor on this computer (FFmpeg here instead of on the cloud machines)
def compress_tools() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class _JobRelay:
    """Stands in for the cloud progress relay: compressor events go into the job for the dashboard to read."""
    def __init__(self, job):
        self.job, self.log_fn = job, logger(job)
        job.setdefault("events", [])

    def event(self, ev):
        cli_ai.check_cancel()
        self.job["events"].append(ev)

    def log(self, msg, public=True):
        self.log_fn(msg)

    def done(self, **k):
        self.job["events"].append({"t": "done", **k})

    def error(self, msg):
        self.job["events"].append({"t": "error", "msg": str(msg)[:400]})

    def close(self, wait=0):
        pass


INCOMING = HOME / "incoming"


def local_upload(rfile, length: int, name: str) -> dict:
    """Save a video sent from this computer's browser, so it can be compressed here without Drive."""
    INCOMING.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(INCOMING).free
    if free < length * 2.2 + 1024 ** 3:
        raise ValueError(f"Not enough free disk on this computer for a {length / 1024 ** 3:.1f} GB video (needs about {length * 2.2 / 1024 ** 3:.1f} GB free).")
    uid = uuid.uuid4().hex[:12]
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", Path(name).name)[:180] or "video.mp4"
    d = INCOMING / uid
    d.mkdir()
    left = length
    with open(d / safe, "wb") as f:
        while left > 0:
            chunk = rfile.read(min(left, 4 * 1024 * 1024))
            if not chunk:
                raise ValueError("The upload stopped before the whole video arrived.")
            f.write(chunk)
            left -= len(chunk)
    return {"id": uid, "name": safe, "size": length}


def compress_fn(body):
    def fn(job):
        from agent import compress as cmp
        cmp.LIMIT_S = 10 ** 9          # no 6-hour cloud limit on a laptop
        relay = _JobRelay(job)
        settings = cmp.norm_settings(body.get("settings") or {})
        out_dir = Path.home() / ("Videos" if platform.system() == "Windows" else "Movies") / "Creator Studio Compressed"
        job["out_dir"] = str(out_dir)
        set_step(job, 0)
        local = [str(x) for x in (body.get("local") or []) if re.fullmatch(r"[a-f0-9]{12}", str(x))]
        if local:                      # videos sent from this computer's browser: no Drive needed
            drive, files = None, []
            for uid in local:
                for p in sorted((INCOMING / uid).glob("*")):
                    files.append({"id": uid, "name": p.name, "size": p.stat().st_size, "local": str(p)})
            if not files:
                raise ValueError("The uploaded videos are gone from this computer — choose them again.")
        else:
            if not drive_connected():
                raise ValueError("Google Drive isn't connected on this computer (admin settings → Google Drive).")
            drive = cmp._drive()
            files = cmp.list_sources(drive, str(body.get("source") or ""))
        relay.event({"t": "cmp", "k": "files", "files": [{"i": i, "name": f["name"], "size": int(f.get("size") or 0)} for i, f in enumerate(files)]})
        relay.log(f"Found {len(files)} video{'s' if len(files) != 1 else ''} — compressing on this computer"
                  + (" with the Apple chip" if settings.get("hw") == "apple" else ""))
        set_step(job, 1)
        out_link = str(body.get("output") or "")
        if not out_link and drive and team_home():      # no folder chosen: the team's Drive folder → Compressed
            from agent.drive import folder_id_from_link
            out_link = drive.folder_link(drive.ensure_folder(folder_id_from_link(team_home()), "Compressed"))
            relay.log("Saving into the team Drive folder → Compressed")
        done, bad = 0, 0
        for i, f in enumerate(files):
            try:
                if f.get("local"):
                    res = cmp.compress_one(i, f, settings, relay, local_out=out_dir)
                    if res.get("link"):
                        remember_file(job, f"o{i}", res["link"])
                else:
                    res = cmp.compress_one(i, f, settings, relay, out_link, drive, keep_dir=out_dir)
                done += 1
            except cli_ai.Cancelled:
                raise
            except Exception:
                bad += 1
            finally:
                if f.get("local"):
                    shutil.rmtree(INCOMING / f["id"], ignore_errors=True)
        set_step(job, 2)
        relay.done(count=len(files))
        if not done and bad:
            raise ValueError("No video could be compressed — see the steps above.")
        return {"done": done, "failed": bad, "folder": str(out_dir)}
    return fn


TOKEN = ""
ACTIVE = {"id": None}


def _extend_path():
    """The background service starts with a bare PATH: add the places Claude Code, Codex and Antigravity install to."""
    h = Path.home()
    extra = [HOME / "node" / "bin", HOME / "node", h / ".local/bin", h / ".npm-global/bin", h / ".bun/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    extra += sorted((h / ".nvm/versions/node").glob("*/bin"), reverse=True)
    if platform.system() == "Windows":
        extra += [h / ".local" / "bin", Path(os.environ.get("APPDATA", "")) / "npm",
                  Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Antigravity" / "bin"]
    have = os.environ.get("PATH", "").split(os.pathsep)
    add = [str(p) for p in extra if p.is_dir() and str(p) not in have]
    if add:
        os.environ["PATH"] = os.pathsep.join(add + have)


def _auto_update():
    """Under the background service: every 3 hours, if GitHub has newer code and nothing is running, exit so the
    service starts again with the update (run.sh / run.ps1 download it before starting)."""
    import urllib.request
    while True:
        time.sleep(3 * 3600)
        try:
            req = urllib.request.Request("https://api.github.com/repos/Sarthak-B/branding-team-workflow/commits/main",
                                         headers={"Accept": "application/vnd.github.sha", "User-Agent": "creator-studio-runner"})
            sha = urllib.request.urlopen(req, timeout=15).read().decode().strip()[:40]
            have = (HOME / "version").read_text().strip() if (HOME / "version").exists() else ""
            busy = any(j.get("status") in ("queued", "running") for j in list(JOBS.values())) or worker.public_state().get("running")
            if sha and have and sha != have and not busy:
                print(f"  Update available ({sha[:7]}) — restarting to install it", flush=True)
                os._exit(0)
        except Exception:
            pass


def main():
    global TOKEN
    _extend_path()
    TOKEN = token()
    load_drive_secret()
    usage.use_file(HOME / "usage.json")
    worker.init(parallel=PARALLEL, start_tool=start_tool, job_view=job_view, cancel_job=cancel_job, review=lambda job, ans: review.answer(job["id"], ans), jobs=JOBS, health=worker_health,
                files=lambda jid: (JOBS.get(jid) or {}).get("files", {}))
    keepawake.start(busy=lambda: any(j.get("status") in ("queued", "running") for j in list(JOBS.values())),
                    shared=lambda: bool(worker.public_state().get("enabled")))
    if os.environ.get("STUDIO_SERVICE") == "1":
        threading.Thread(target=_auto_update, daemon=True, name="autoupdate").start()
    tools = cli_ai.installed()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    line = "─" * 58
    print(f"\n{line}\n  Creator Studio local runner {VERSION}  ·  http://127.0.0.1:{PORT}\n{line}")
    print(f"  Claude Code CLI : {'found' if tools['claude'] else 'NOT FOUND  (npm i -g @anthropic-ai/claude-code, then run claude once to sign in)'}")
    print(f"  Codex CLI       : {'found' if tools['codex'] else 'NOT FOUND  (npm i -g @openai/codex — on a Mac, sudo npm i -g @openai/codex if it says EACCES — then run codex once to sign in)'}")
    print(f"  Antigravity CLI : {'found' if tools['antigravity'] else 'not found  (curl -fsSL https://antigravity.google/cli/install.sh | bash, then run agy once to sign in)'}")
    print(f"  Google Drive    : {'connected' if drive_connected() else 'not connected  (dashboard → Settings → Local run → Google Drive access)'}")
    print(f"\n  Pairing token (paste in dashboard → Settings → Local run):\n\n      {TOKEN}\n")
    print(f"  Runs in the background, starts with the computer and updates itself.\n{line}\n", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
