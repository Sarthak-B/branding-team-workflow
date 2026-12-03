"""Local runner: lets the dashboard run the agents on this computer with the signed-in
Claude Code (`claude -p`) or Codex (`codex exec`) CLI instead of GitHub Actions + Groq.

Start:   python -m agent.local_server            (or double-click local-runner/start-mac.command)
Then paste the pairing token it prints into the dashboard → Settings → Local run.

Only 127.0.0.1 is served, and every request (except /health) needs the pairing token,
so other websites can't use the runner even though the browser can reach it.
"""
from __future__ import annotations

import json
import mimetypes
import os
import platform
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import cli_ai, groq_ai, thumbnail

VERSION = "1.1"
HOME = Path.home() / ".flexi-studio"
PORT = int(os.environ.get("FLEXI_RUNNER_PORT", "8787"))
JOBS: dict[str, dict] = {}
RUN_LOCK = threading.Lock()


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
    """Drive links in local runs use ~/.flexi-studio/gdrive.json (same JSON as the cloud Drive key).
    It is saved from the dashboard (POST /drive) and never leaves this computer."""
    os.environ["FLEXI_LOCAL_RUNNER"] = "1"
    f = HOME / "gdrive.json"
    if f.exists() and not os.environ.get("GDRIVE_OAUTH_JSON") and not os.environ.get("GDRIVE_SA_JSON"):
        txt = f.read_text()
        key = "GDRIVE_SA_JSON" if '"private_key"' in txt else "GDRIVE_OAUTH_JSON"
        os.environ[key] = txt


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


CLAUDE_MODELS = {"opus": "Opus (best)", "sonnet": "Sonnet (balanced)", "haiku": "Haiku (fastest)"}


def run_job(job: dict, provider: str, fn, model: str = "", effort: str = ""):
    def work():
        with RUN_LOCK:  # one run at a time: the CLIs and the browser renderer are heavy
            if job["status"] == "cancelled":
                return
            cli_ai.CANCEL.clear()
            ACTIVE["id"] = job["id"]
            job["status"] = "running"
            os.environ["AI_PROVIDER"] = provider
            for key, val in (("CLAUDE_MODEL" if provider == "claude" else "CODEX_MODEL", model),
                             ("CLAUDE_EFFORT" if provider == "claude" else "CODEX_EFFORT", effort)):
                if val:
                    os.environ[key] = val
                else:
                    os.environ.pop(key, None)
            groq_ai.CALL_HOOK = lambda info: logger(job)(groq_ai.format_call(info))
            try:
                job["result"] = fn(job)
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
            cli_ai.CANCEL.clear()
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
def thumb_fn(body):
    def fn(job):
        job["covers"] = []

        def on_cover(png, rep):
            fid = uuid.uuid4().hex[:10]
            job["files"][fid] = str(png)
            job["covers"].append({"id": fid, "variant": rep["variant"], "headline": rep["headline"],
                                  "readable": rep["readable_small"], "crop": rep["in_grid_crop"], "t": time.time()})

        res = thumbnail.generate(
            {"source": body.get("source", ""), "idea": body.get("idea", ""), "on_cover": on_cover},
            log=logger(job), step=lambda i: set_step(job, i))
        files = {}
        for p in res["pngs"] + [res["preview"]]:
            fid = uuid.uuid4().hex[:10]
            files[fid] = str(p)
            job["files"][fid] = str(p)
        out_dir = str(Path(res["pngs"][0]).parent)
        job["out_dir"] = out_dir
        return {"saved_to": res["saved_to"], "folder_name": res["folder_name"], "report": res["report"],
                "images": [{"id": fid, "name": Path(p).name} for fid, p in files.items()]}
    return fn


# ---- scripts
def script_fn(body):
    def fn(job):
        log = logger(job)
        set_step(job, 0)
        topic = body.get("topic", "").strip()
        if len(topic) < 4:
            raise ValueError("Add a topic first.")
        fmt, length, lang = body.get("format", "youtube"), body.get("length", "8min"), body.get("language", "Hinglish")
        tone, cta = body.get("tone", "SB teaching"), body.get("cta", "")
        log(f"Settings: {length} {fmt} script · {lang} · {tone} · AI {groq_ai.describe()}")
        set_step(job, 1)
        prompt = (
            "You write video scripts for SB (Saurabh Bhatnagar), co-founder and face of FlexiFunnels, an Indian "
            "all-in-one funnel and website builder. Audience: Indian coaches, creators and small-business owners who "
            "want to sell online. Voice: warm, confident teacher; simple words; concrete examples with ₹ figures; "
            "no hype or false promises.\n"
            f"Topic: {topic}\nFormat: {fmt}\nTarget length: {length}\nLanguage: {lang} "
            "(Hinglish = natural Hindi-English mix written in Roman script)\n"
            f"Tone: {tone}\nCall to action: {cta or 'invite them to the free FlexiFunnels webinar (link in description)'}\n"
            "Structure: a hook for the first 5 seconds, a short intro (skip it for shorts), the body as clear numbered "
            "points with one example, and the CTA. Write the full spoken words, not an outline.\n"
            'Return JSON: {"sections":[{"title":"Hook · 0–5s","body":"..."},{"title":"Intro","body":"..."},'
            '{"title":"Body","body":"..."},{"title":"CTA","body":"..."}]}'
        )
        res = cli_ai.chat_json(prompt, provider=os.environ["AI_PROVIDER"])
        set_step(job, 3)
        secs = [{"title": str(s.get("title", ""))[:60], "body": str(s.get("body", ""))} for s in res.get("sections", []) if s.get("body")]
        if not secs:
            raise ValueError("The AI reply had no script sections.")
        log(f"✓ {len(secs)} sections, {sum(len(s['body'].split()) for s in secs)} words")
        return {"sections": secs}
    return fn


# ---- b-roll
def broll_fn(body):
    def fn(job):
        log = logger(job)
        set_step(job, 0)
        script = body.get("script", "").strip()
        lines = [l.strip() for l in re.split(r"(?<=[.!?।])\s+", re.sub(r"\n+", " ", script)) if len(l.strip()) > 2][:80]
        if len(lines) < 2:
            raise ValueError("Paste a script with at least two sentences.")
        pace = float(body.get("pace") or 2.5)
        t, timed = 0.0, []
        for l in lines:
            dur = max(2.0, len(l.split()) / pace)
            timed.append({"i": len(timed), "start": round(t, 1), "end": round(t + dur, 1), "line": l})
            t += dur
        set_step(job, 1)
        style, aspect, source = body.get("style", ""), body.get("aspect", "16:9"), body.get("source", "ai")
        log(f"Settings: {len(timed)} lines · {t:.0f}s total · {aspect} · AI {groq_ai.describe()}")
        set_step(job, 2)
        prompt = (
            "You are a video editor planning B-roll for a FlexiFunnels YouTube video (Indian funnel-building SaaS; "
            "presenter SB). For EVERY numbered voiceover line, choose a shot that shows what is being said.\n"
            f"Visual style: {style}. Aspect ratio: {aspect}.\n"
            "shot types: Close-up, Screen recording, Wide establishing, Over-the-shoulder, Motion graphic, Overhead flat-lay, Reaction cut, Text callout.\n"
            "Use 'Screen recording' for anything happening inside FlexiFunnels or a website, 'Motion graphic' for numbers and ₹ figures.\n"
            "ai_prompt: one vivid sentence for an AI video/image generator (subject, action, setting, light, camera). "
            "stock: 2-4 words to search on a stock site.\n"
            f"Lines: {json.dumps(timed, ensure_ascii=False)}\n"
            'Return JSON: {"shots":[{"i":0,"type":"Close-up","ai_prompt":"...","stock":"..."}]}'
        )
        res = cli_ai.chat_json(prompt, provider=os.environ["AI_PROVIDER"])
        set_step(job, 4)
        by_i = {int(s.get("i", -1)): s for s in res.get("shots", []) if isinstance(s, dict)}
        shots = []
        for row in timed:
            s = by_i.get(row["i"], {})
            shots.append({**row, "type": s.get("type") or "Close-up", "ai": s.get("ai_prompt") or row["line"],
                          "stock": s.get("stock") or "", "source": source})
        log(f"✓ {len(shots)} shots ({sum(1 for r in timed if r['i'] in by_i)} written by AI)")
        return {"shots": shots}
    return fn


THUMB_STEPS = thumbnail.STEPS
SCRIPT_STEPS = ["Angle & hook", "Outline", "Write draft", "Tone pass"]
BROLL_STEPS = ["Split script", "Time each line", "Pick shot types", "Write prompts", "Stock keywords"]


# ------------------------------------------------------------------ http
class Handler(BaseHTTPRequestHandler):
    server_version = "FlexiRunner/" + VERSION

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
        return secrets.compare_digest(given or "", TOKEN)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/health":
            info = {"ok": True, "app": "flexi-studio-runner", "version": VERSION, "paired": self._authed(q)}
            if info["paired"]:
                info.update(providers=cli_ai.installed(), busy=RUN_LOCK.locked(), platform=platform.system(), drive=drive_connected(),
                            models={"claude": CLAUDE_MODELS, "codex": {"": "Default"}})
            return self._send(200, info)
        if not self._authed(q):
            return self._send(401, {"error": "Wrong or missing pairing token"})
        if u.path == "/jobs/active":
            live = [j for j in JOBS.values() if j["status"] in ("queued", "running")]
            j = live[-1] if live else None
            return self._send(200, {"job": j and {"id": j["id"], "kind": j["kind"], "status": j["status"], "meta": j["meta"], "started": j["started"]}})
        m = re.fullmatch(r"/jobs/([a-f0-9]{12})", u.path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._send(404, {"error": "No such job"})
            since = int(q.get("since", ["0"])[0] or 0)
            out = {k: job[k] for k in ("id", "kind", "status", "step", "steps", "result", "error", "started", "ended", "step_times", "meta")}
            out["covers"] = job.get("covers", [])
            out["log"], out["log_total"] = job["log"][since:], len(job["log"])
            out["log_t"], out["log_step"], out["now"] = job["log_t"][since:], job["log_step"][since:], time.time()
            return self._send(200, out)
        if u.path == "/file":
            job = JOBS.get(q.get("job", [""])[0])
            path = job and job["files"].get(q.get("id", [""])[0])
            if not path or not Path(path).exists():
                return self._send(404, {"error": "No such file"})
            return self._send(200, raw=Path(path).read_bytes(), ctype=mimetypes.guess_type(path)[0] or "application/octet-stream")
        return self._send(404, {"error": "Not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if not self._authed():
            return self._send(401, {"error": "Wrong or missing pairing token"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            return self._send(400, {"error": "Bad JSON"})
        if u.path == "/drive":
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
        m = re.fullmatch(r"/jobs/([a-f0-9]{12})/cancel", u.path)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._send(404, {"error": "No such job"})
            if job["status"] in ("queued", "running"):
                was = job["status"]
                job["status"] = "cancelled"   # dashboard sees it at once
                job["error"] = "Stopped by you"
                if was == "running" and ACTIVE.get("id") == job["id"]:
                    cli_ai.CANCEL.set()          # kills the running claude/codex process and unwinds the run
                else:
                    _append(job, "■ Stopped by you")
                    job["ended"] = time.time()
                print(f"[{job['kind']} {job['id']}] cancel requested", flush=True)
            return self._send(200, {"ok": True, "status": job["status"]})
        provider = (body.get("provider") or "claude").lower()
        if provider not in ("claude", "codex"):
            return self._send(400, {"error": "provider must be claude or codex"})
        model = str(body.get("model") or "").strip()
        if provider == "claude" and model and model not in CLAUDE_MODELS and not re.fullmatch(r"claude-[a-z0-9.\-]+", model):
            return self._send(400, {"error": f"Unknown Claude model: {model}"})
        if provider == "codex" and model and not re.fullmatch(r"[A-Za-z0-9.\-]+", model):
            return self._send(400, {"error": f"Unknown Codex model: {model}"})
        effort = str(body.get("effort") or "").strip().lower()
        if effort and effort not in ("low", "medium", "high", "xhigh", "max"):
            return self._send(400, {"error": f"Unknown effort level: {effort}"})
        if not cli_ai.installed().get(provider):
            return self._send(400, {"error": f"`{provider}` isn't installed on this computer (or not on PATH)"})
        if RUN_LOCK.locked():
            return self._send(409, {"error": "Another run is in progress on this computer. Try again when it finishes."})
        kinds = {"/run/thumbnail": ("thumbnail", THUMB_STEPS, thumb_fn), "/run/script": ("script", SCRIPT_STEPS, script_fn),
                 "/run/broll": ("broll", BROLL_STEPS, broll_fn)}
        if u.path in kinds:
            kind, steps, make = kinds[u.path]
            job = new_job(kind, steps, {"brief": {k: body.get(k) for k in ("source", "idea", "topic", "title") if body.get(k)},
                                        "provider": provider, "model": model, "effort": effort})
            run_job(job, provider, make(body), model, effort)
            return self._send(202, {"job": job["id"]})
        if u.path == "/reveal":
            job = JOBS.get(body.get("job", ""))
            folder = job and job.get("out_dir")
            if not folder:
                return self._send(404, {"error": "Nothing to open"})
            opener = {"Darwin": ["open"], "Windows": ["explorer"]}.get(platform.system(), ["xdg-open"])
            subprocess.Popen(opener + [folder])
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "Not found"})


TOKEN = ""
ACTIVE = {"id": None}


def main():
    global TOKEN
    TOKEN = token()
    load_drive_secret()
    tools = cli_ai.installed()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    line = "─" * 58
    print(f"\n{line}\n  Flexi Studio local runner {VERSION}  ·  http://127.0.0.1:{PORT}\n{line}")
    print(f"  Claude Code CLI : {'found' if tools['claude'] else 'NOT FOUND  (npm i -g @anthropic-ai/claude-code, then run claude once to sign in)'}")
    print(f"  Codex CLI       : {'found' if tools['codex'] else 'NOT FOUND  (npm i -g @openai/codex, then run codex once to sign in)'}")
    print(f"  Google Drive    : {'connected' if drive_connected() else 'not connected  (dashboard → Settings → Local run → Google Drive access)'}")
    print(f"\n  Pairing token (paste in dashboard → Settings → Local run):\n\n      {TOKEN}\n")
    print(f"  Keep this window open while you use Local run. Ctrl+C to stop.\n{line}\n", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
