"""Local AI backends: Claude Code (`claude -p`) and Codex CLI (`codex exec`), using the
subscriptions already signed in on this computer. Same interface as groq_ai.chat_json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import signal
import tempfile
import threading
import time
from pathlib import Path

from PIL import Image

from .groq_ai import GroqError, _extract_json

TIMEOUT = int(os.environ.get("LOCAL_AI_TIMEOUT", "240"))


class LocalAIError(GroqError):
    pass


class Cancelled(BaseException):
    """Raised when the user stops a run. BaseException so `except Exception` fallbacks can't swallow it."""


class _Cancel:
    """Stop switch, one per job: each runner thread binds its own, so stopping one caption job never stops another
    that runs alongside it. Threads without a binding share the old global switch."""
    def __init__(self):
        self._all = threading.Event()
        self._tl = threading.local()

    def _ev(self):
        return getattr(self._tl, "ev", None) or self._all

    def bind(self, ev):
        self._tl.ev = ev

    def is_set(self):
        return self._ev().is_set()

    def set(self):
        self._ev().set()

    def clear(self):
        self._ev().clear()


CANCEL = _Cancel()   # set by the local runner when the user presses Cancel


def check_cancel():
    if CANCEL.is_set():
        raise Cancelled("Stopped by you")


class _Result:
    def __init__(self, rc, out, err):
        self.returncode, self.stdout, self.stderr = rc, out, err


WINDOWS = os.name == "nt"


def _win_cmd(cmd):
    """Windows: npm installs CLIs as .cmd shims, which cmd.exe runs with an 8k line limit and mangles quotes and
    new lines. Resolve the real file and send the (long) prompt on stdin instead of the command line."""
    cmd = list(cmd)
    cmd[0] = shutil.which(cmd[0]) or cmd[0]
    name, text_in = Path(cmd[0]).stem.lower(), None
    if name == "claude" and "-p" in cmd:
        i = cmd.index("-p")
        if i + 1 < len(cmd) and not cmd[i + 1].startswith("--"):
            text_in = cmd.pop(i + 1)
    elif name == "codex" and len(cmd) > 2 and cmd[1] == "exec" and not cmd[-1].startswith("-"):
        text_in, cmd[-1] = cmd[-1], "-"
    elif name == "agy" and "-p" in cmd:
        i = cmd.index("-p")
        if i + 1 < len(cmd) and len(cmd[i + 1]) > 6000:
            raise LocalAIError("This prompt is too long for Antigravity on Windows. Pick Claude Code or Codex for this run.")
    return cmd, text_in


def _kill(p):
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def _run(cmd, cwd, stdin=None, timeout=None):
    """Run a CLI with a timeout, but stop it at once when CANCEL is set."""
    limit = timeout or TIMEOUT
    check_cancel()
    from . import ai_accounts
    env = ai_accounts.env_for(Path(str(cmd[0])).stem.lower())   # this job's chosen Claude / GPT account, if any
    text_in = None
    if WINDOWS:
        cmd, text_in = _win_cmd(cmd)
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace",
                         stdin=subprocess.PIPE if text_in is not None else stdin, env=env,
                         **({} if WINDOWS else {"start_new_session": True}))
    t0, first = time.time(), True
    while True:
        try:
            out, err = p.communicate(input=text_in if first else None, timeout=0.25)
            return _Result(p.returncode, out, err)
        except subprocess.TimeoutExpired:
            first = False
            if CANCEL.is_set() or time.time() - t0 > limit:
                _kill(p)
                p.communicate()
                if CANCEL.is_set():
                    raise Cancelled("Stopped by you")
                raise subprocess.TimeoutExpired(cmd, limit)


# ---------------------------------------------------------------- skills for this job
# The dashboard says which skills a tool / AI must read before it works (Settings → Skills). The runner sets them for the
# job's thread; every AI call of that job gets the skill folders copied next to it and is told to read them first.
_SK = threading.local()


# ---------------------------------------------------------------- this job's AI (jobs run side by side)
# The provider, model and effort a job was started with live on the job's own thread (not in os.environ, which every
# job shares). os.environ still holds a default someone set by hand.
_JOB = threading.local()


def set_job_ai(provider=None, model=None, effort=None):
    _JOB.p, _JOB.m, _JOB.e = provider or None, model or None, effort or None


def job_provider(default: str = "claude") -> str:
    return getattr(_JOB, "p", None) or os.environ.get("AI_PROVIDER") or default


def job_model(p: str):
    m = getattr(_JOB, "m", None)
    return m if m and getattr(_JOB, "p", None) == p else (os.environ.get(model_env(p)) or None)


def job_effort(p: str):
    e = getattr(_JOB, "e", None)
    return e if e and getattr(_JOB, "p", None) == p else (os.environ.get(effort_env(p)) or None)


def carry(fn):
    """fn, run in a helper thread with this job's AI, account, stop switch, skills and call log."""
    from . import ai_accounts, groq_ai, usage
    snap = (getattr(_JOB, "p", None), getattr(_JOB, "m", None), getattr(_JOB, "e", None), ai_accounts.current(),
            getattr(CANCEL._tl, "ev", None), list(getattr(_SK, "dirs", []) or []), getattr(groq_ai._TL, "hook", None),
            dict(usage.CONTEXT.d))

    def run(*a, **k):
        p, m, e, acct, ev, sk, hook, ctx = snap
        set_job_ai(p, m, e)
        ai_accounts.bind(acct)
        if ev is not None:
            CANCEL.bind(ev)
        _SK.dirs = sk
        groq_ai.set_hook(hook)
        usage.CONTEXT.update(**ctx)
        return fn(*a, **k)
    return run


def set_skills(dirs):
    _SK.dirs = [Path(d) for d in (dirs or []) if (Path(d) / "SKILL.md").exists()]


def skills_now() -> list:
    return list(getattr(_SK, "dirs", []) or [])


def with_skills(prompt: str, cwd: Path) -> str:
    dirs = skills_now()
    if not dirs:
        return prompt
    dst = Path(cwd) / ".skills"
    listing = []
    for d in dirs:
        tgt = dst / d.name
        if not tgt.exists():
            shutil.copytree(d, tgt, ignore=shutil.ignore_patterns("*.mp4", "*.mov", "*.zip", "__pycache__"))
        listing.append(f"- .skills/{d.name}/SKILL.md")
    many = len(listing) > 1
    return ("BEFORE YOU START — " + ("these skills apply" if many else "this skill applies") + " to this job. Open and read "
            + ("every SKILL.md below completely" if many else "the SKILL.md below completely")
            + " (and any file inside its folder that it tells you to read) before you plan anything, then follow "
            + ("all of them together: combine their rules and use the best of each for the best possible result; where two "
               "skills disagree, follow the one that fits this exact task more closely" if many else "it")
            + ". Where a skill and the task below disagree, the task's exact output format wins.\n"
            + "\n".join(listing) + "\n\n" + prompt)


LOCAL_PROVIDERS = ("claude", "codex", "antigravity")
_ENV = {"claude": ("CLAUDE_MODEL", "CLAUDE_EFFORT"), "codex": ("CODEX_MODEL", "CODEX_EFFORT"),
        "antigravity": ("AGY_MODEL", "AGY_EFFORT")}
NAMES = {"claude": "Claude Code", "codex": "Codex", "antigravity": "Antigravity"}


def model_env(p: str) -> str:
    return _ENV.get(p, _ENV["claude"])[0]


def effort_env(p: str) -> str:
    return _ENV.get(p, _ENV["claude"])[1]


def installed() -> dict:
    return {"claude": bool(shutil.which("claude")), "codex": bool(shutil.which("codex")),
            "antigravity": bool(shutil.which("agy"))}


def _record_claude(out: dict, model):
    from . import usage
    u = out.get("usage") or {}
    tin = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
    usage.record("claude", tin, u.get("output_tokens") or 0, out.get("total_cost_usd") or 0, model=LAST_MODEL.get("name") or model or "")


def _find(obj, key):
    """Last value of `key` anywhere inside nested JSON (event formats change between CLI versions)."""
    found = None
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                found = v
            r = _find(v, key)
            if r is not None:
                found = r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r is not None:
                found = r
    return found


def _record_codex(stdout: str, model):
    """codex exec --json prints events; token_count events carry usage and the plan's rate-limit percentages."""
    from . import usage
    tin = tout = 0
    limits = None
    for line in (stdout or "").splitlines():
        try:
            ev = json.loads(line)
        except Exception:
            continue
        tu = _find(ev, "last_token_usage") or _find(ev, "usage")
        if isinstance(tu, dict) and ("input_tokens" in tu or "output_tokens" in tu):
            tin += int(tu.get("input_tokens") or 0)
            tout += int(tu.get("output_tokens") or 0) + int(tu.get("reasoning_output_tokens") or 0)
        rl = _find(ev, "rate_limits")
        if isinstance(rl, dict):
            limits = rl
    usage.record("codex", tin, tout, model=model or "")
    if limits:
        q = {}
        for name in ("primary", "secondary"):
            w = limits.get(name) or {}
            if isinstance(w, dict) and w.get("used_percent") is not None:
                q[name] = {"used_percent": float(w["used_percent"]), "window_minutes": w.get("window_minutes"),
                           "resets_in_seconds": w.get("resets_in_seconds") or w.get("resets_at")}
        if q:
            usage.set_quota("codex", **q)


def _save_images(images: list, folder: Path) -> list[Path]:
    paths = []
    for i, im in enumerate(images):
        img = im if isinstance(im, Image.Image) else Image.open(im)
        img = img.convert("RGB")
        img.thumbnail((1024, 1024))
        p = folder / f"image_{i + 1}.jpg"
        img.save(p, "JPEG", quality=88)
        paths.append(p)
    return paths


CODEX_EFFORT = {"max": "xhigh"}   # Codex has no "max": its deepest level is xhigh

JSON_RULE = "\n\nReply with ONLY the JSON object, no markdown fences and no extra text."


LAST_MODEL = {"name": ""}


def _claude(prompt: str, paths: list[Path], cwd: Path, model: str | None, effort: str | None = None) -> str:
    if paths:
        listing = "\n".join(f"- image {i}: {p.name}" for i, p in enumerate(paths))
        prompt = (f"Use the Read tool to look at these image files in the current folder, in this order "
                  f"(index starts at 0):\n{listing}\n\n{prompt}")
    base = ["claude", "-p", prompt + JSON_RULE, "--output-format", "json", "--allowedTools", "Read", "--max-turns", str(8 + 3 * len(skills_now()))]
    if model:
        base += ["--model", model]
    cmd = base + (["--effort", effort] if effort else [])
    r = _run(cmd, cwd)
    if effort and r.returncode != 0 and "effort" in (r.stderr + r.stdout).lower():
        r = _run(base, cwd)  # model doesn't take that effort level
    try:
        out = json.loads(r.stdout)
    except Exception:
        raise LocalAIError(f"claude -p failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    used = list((out.get("modelUsage") or {}).keys())
    LAST_MODEL["name"] = ", ".join(used) if used else (model or "")
    _record_claude(out, model)
    if out.get("is_error") or out.get("subtype") not in (None, "success"):
        raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
    return out.get("result", "")


def _codex(prompt: str, paths: list[Path], cwd: Path, model: str | None, effort: str | None = None) -> str:
    last = cwd / "last_message.txt"
    if paths:
        prompt = f"The attached images are in order (index starts at 0).\n\n{prompt}"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "--json", "-o", str(last)]
    for p in paths:
        cmd += ["-i", str(p)]
    if model:
        cmd += ["-m", model]
    if effort:
        cmd += ["-c", f"model_reasoning_effort={CODEX_EFFORT.get(effort, effort)}"]
    cmd.append(prompt + JSON_RULE)
    LAST_MODEL["name"] = model or "codex default"
    r = _run(cmd, cwd, stdin=subprocess.DEVNULL)
    _record_codex(r.stdout, model)
    if last.exists() and last.read_text().strip():
        return last.read_text()
    raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")


def _agy(prompt: str, paths: list[Path], cwd: Path, model: str | None, effort: str | None = None, want_json=True) -> str:
    """Antigravity CLI in headless mode (agy -p … --output-format json). It reads image files from the folder itself."""
    from . import usage
    if paths:
        listing = "\n".join(f"- image {i}: {p.name}" for i, p in enumerate(paths))
        prompt = (f"Open and look at these image files in the current folder, in this order (index starts at 0):\n"
                  f"{listing}\n\n{prompt}")
    base = ["agy", "-p", prompt + (JSON_RULE if want_json else ""), "--output-format", "json", "--print-timeout", f"{TIMEOUT}s"]
    if model:
        base += ["--model", model]
    cmd = base + (["--effort", effort] if effort else [])
    r = _run(cmd, cwd, stdin=subprocess.DEVNULL)
    if effort and r.returncode != 0 and "effort" in (r.stderr + r.stdout).lower():
        r = _run(base, cwd, stdin=subprocess.DEVNULL)
    out = None
    for line in reversed((r.stdout or "").strip().splitlines()):
        try:
            out = json.loads(line)
            break
        except Exception:
            continue
    if not isinstance(out, dict):
        err = (r.stderr or r.stdout or "").strip()[-300:]
        if "auth" in err.lower():
            err = "Antigravity isn't signed in on this computer. Open Terminal, run agy once and sign in. " + err
        raise LocalAIError(f"agy -p failed (exit {r.returncode}): {err}")
    u = out.get("usage") or {}
    LAST_MODEL["name"] = model or "antigravity default"
    usage.record("antigravity", (u.get("input_tokens") or 0) + (u.get("cache_read_tokens") or 0),
                 (u.get("output_tokens") or 0) + (u.get("thinking_tokens") or 0), model=LAST_MODEL["name"])
    if str(out.get("status", "SUCCESS")).upper() != "SUCCESS":
        raise LocalAIError(f"agy -p: {out.get('status')} {str(out.get('error') or out.get('response') or '')[:300]}")
    return out.get("response") or ""


def chat_json(prompt: str, images: list | None = None, provider: str | None = None, **_) -> dict:
    provider = provider or job_provider()
    if not installed().get(provider):
        raise LocalAIError(f"`{provider}` is not installed or not on PATH on this computer")
    from .groq_ai import purpose_of, report_call
    model = job_model(provider)
    effort = job_effort(provider)
    t0 = __import__("time").time()
    info = {"provider": provider, "model": model or "default", "effort": effort or "default",
            "purpose": purpose_of(prompt), "images": len(images or [])}
    with tempfile.TemporaryDirectory(prefix="studio_ai_") as tmp:
        cwd = Path(tmp)
        paths = _save_images(images or [], cwd)
        prompt = with_skills(prompt, cwd)
        last_err = None
        for _attempt in range(2):
            try:
                text = {"claude": _claude, "codex": _codex, "antigravity": _agy}[provider](prompt, paths, cwd, model, effort)
                out = _extract_json(text)
                report_call({**info, "used": LAST_MODEL["name"], "secs": round(__import__("time").time() - t0, 1), "ok": True})
                return out
            except subprocess.TimeoutExpired:
                last_err = f"{provider} took longer than {TIMEOUT}s"
            except (ValueError, json.JSONDecodeError) as e:
                last_err = f"{provider} reply was not valid JSON ({e})"
            except LocalAIError as e:
                last_err = str(e)
                break
        report_call({**info, "used": LAST_MODEL["name"], "secs": round(__import__("time").time() - t0, 1), "ok": False})
        raise LocalAIError(last_err or f"{provider} failed")


# ---------------------------------------------------------------- agent tasks
def agent_task(prompt: str, cwd: Path, purpose: str, images: list[Path] | None = None,
               max_turns: int = 30, provider: str | None = None) -> str:
    """Let Claude Code / Codex work inside `cwd` like a designer: read the images there, write and edit files.
    Returns the final text reply. Same model/effort settings and call logging as chat_json."""
    provider = provider or job_provider()
    if not installed().get(provider):
        raise LocalAIError(f"`{provider}` is not installed or not on PATH on this computer")
    from .groq_ai import report_call
    model = job_model(provider)
    effort = job_effort(provider)
    t0 = time.time()
    info = {"provider": provider, "model": model or "default", "effort": effort or "default",
            "purpose": purpose, "images": len(images or [])}
    ok, text = False, ""
    prompt = with_skills(prompt, Path(cwd))
    max_turns += 3 * len(skills_now())
    try:
        if provider == "claude":
            base = ["claude", "-p", prompt, "--output-format", "json", "--allowedTools", "Read,Write,Edit",
                    "--max-turns", str(max_turns)]
            if model:
                base += ["--model", model]
            cmd = base + (["--effort", effort] if effort else [])
            r = _run(cmd, cwd)
            if effort and r.returncode != 0 and "effort" in (r.stderr + r.stdout).lower():
                r = _run(base, cwd)
            try:
                out = json.loads(r.stdout)
            except Exception:
                raise LocalAIError(f"claude -p failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
            used = list((out.get("modelUsage") or {}).keys())
            LAST_MODEL["name"] = ", ".join(used) if used else (model or "")
            _record_claude(out, model)
            # running out of turns still leaves the files it wrote, so only hard errors fail
            if out.get("is_error") and out.get("subtype") not in ("error_max_turns",):
                raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
            text = out.get("result", "") or ""
        elif provider == "antigravity":
            text = _agy(prompt, [], cwd, model, effort, want_json=False)
        else:
            last = cwd / "last_message.txt"
            cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "--ephemeral", "--json",
                   "-C", str(cwd), "-o", str(last)]
            for p in images or []:
                cmd += ["-i", str(p)]
            if model:
                cmd += ["-m", model]
            if effort:
                cmd += ["-c", f"model_reasoning_effort={CODEX_EFFORT.get(effort, effort)}"]
            cmd.append(prompt)
            LAST_MODEL["name"] = model or "codex default"
            r = _run(cmd, cwd, stdin=subprocess.DEVNULL)
            _record_codex(r.stdout, model)
            text = last.read_text() if last.exists() else ""
            if r.returncode != 0 and not text:
                raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
        ok = True
        return text
    finally:
        report_call({**info, "used": LAST_MODEL.get("name", ""), "secs": round(time.time() - t0, 1), "ok": ok})


# ---------------------------------------------------------------- MCP connectors (Captik for captions)
_MCP = {"t": 0.0, "list": []}


def mcp_servers(max_age: float = 600) -> list[dict]:
    """The MCP servers Claude Code has on this computer (`claude mcp list`), cached for 10 minutes.
    [{"name": "captic", "tool": "captic", "ok": True}] — "tool" is the name Claude Code uses in mcp__<tool>__… ."""
    if time.time() - _MCP["t"] < max_age:
        return _MCP["list"]
    out = []
    if shutil.which("claude"):
        try:
            try:   # it health-checks every connector, which can take a while with several connected
                stdout = subprocess.run(["claude", "mcp", "list"], capture_output=True, text=True, timeout=180, cwd=str(Path.home()),
                                        encoding="utf-8", errors="replace").stdout
            except subprocess.TimeoutExpired as te:   # keep whatever it listed before the time ran out
                stdout = te.stdout.decode("utf-8", "replace") if isinstance(te.stdout, bytes) else (te.stdout or "")
            import re as _re
            for line in (stdout or "").splitlines():
                m = _re.match(r"^\s*(.+?):\s+\S.*\s-\s*(✓|✗|!|⚠)?\s*(.*)$", line)
                if not m or line.lower().startswith("checking"):
                    continue
                name = m.group(1).strip()
                out.append({"name": name, "tool": _re.sub(r"[^A-Za-z0-9_-]", "_", name), "remote": "http" in line.lower(),
                            "ok": (m.group(2) == "✓") or "connected" in (m.group(3) or "").lower() and "fail" not in (m.group(3) or "").lower()})
        except Exception:
            pass
    _MCP.update(t=time.time(), list=out)
    return out


def captic_server() -> str:
    """The Captik connector's tool prefix in Claude Code ('' if Claude Code here doesn't have it).
    STUDIO_CAPTIC_SERVER overrides the name when it's called something else."""
    import re
    want = os.environ.get("STUDIO_CAPTIC_SERVER", "").strip()
    for s in mcp_servers():
        if (want and s["name"] == want) or (not want and re.search(r"capti[kc]", s["name"], re.I)):
            return s["tool"]
    return want


def captic_remote() -> bool:
    """True when Captik runs on its own servers (claude.ai connector or an HTTP connector): it can't open files on
    this computer, so it gets a temporary web link to the audio instead."""
    tool = captic_server()
    return any(s["tool"] == tool and (s.get("remote") or s["name"].lower().startswith("claude.ai")) for s in mcp_servers())


def claude_tools(prompt: str, cwd: Path, allowed: str, max_turns: int = 30, timeout: int = 1800, purpose: str = "",
                 own_login: bool = False) -> str:
    """The run's AI works in `cwd` with tools (read, write, run commands) and a longer time limit. Returns its reply.
    HARD RULE: only the AI picked for this run — its Claude account, GPT (Codex) or Antigravity. Never another AI and
    never this computer's own Claude login instead (`own_login` only for the Captik connector, which lives there, and
    only when Claude is the picked AI)."""
    from . import ai_accounts
    p = job_provider()
    if p == "claude":
        if own_login:
            with ai_accounts.own_login():
                return _claude_tools(prompt, cwd, allowed, max_turns, timeout, purpose)
        return _claude_tools(prompt, cwd, allowed, max_turns, timeout, purpose)
    if own_login:
        raise LocalAIError("Captik listens through Claude Code — pick Claude for this run, or switch Captions to the on-device speech model.")
    if not installed().get(p):
        raise LocalAIError(f"{NAMES.get(p, p)} isn't installed on this computer — this run uses only the AI you picked ({NAMES.get(p, p)}).")
    return _cli_tools(p, prompt, Path(cwd), timeout, purpose)


ai_tools = claude_tools


def _cli_tools(provider: str, prompt: str, cwd: Path, timeout: int, purpose: str) -> str:
    """GPT (Codex) or Antigravity doing the same agent work Claude Code does in claude_tools."""
    from .groq_ai import report_call
    model, effort = job_model(provider), job_effort(provider)
    t0, ok = time.time(), False
    if skills_now():
        prompt = with_skills(prompt, cwd)
    prompt += ("\n\nYou work in this folder; you may read and write files and run commands (python, node, npx, ffmpeg). "
               "Files under .claude/skills/<name>/ are skills: open their SKILL.md and follow it.")
    try:
        if provider == "antigravity":
            text = _agy(prompt, [], cwd, model, effort, want_json=False)
        else:
            last = cwd / ".codex_last_message.txt"
            last.unlink(missing_ok=True)
            cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "danger-full-access", "--ephemeral", "--json",
                   "-C", str(cwd), "-o", str(last)]
            if model:
                cmd += ["-m", model]
            if effort:
                cmd += ["-c", f"model_reasoning_effort={CODEX_EFFORT.get(effort, effort)}"]
            cmd.append(prompt)
            LAST_MODEL["name"] = model or "codex default"
            try:
                r = _run(cmd, cwd, stdin=subprocess.DEVNULL, timeout=timeout)
            except subprocess.TimeoutExpired:
                raise LocalAIError(f"Codex took longer than {timeout // 60} minutes")
            _record_codex(r.stdout, model)
            text = last.read_text() if last.exists() else ""
            if r.returncode != 0 and not text:
                raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
        ok = True
        return text
    finally:
        report_call({"provider": provider, "model": model or "default", "effort": effort or "default", "purpose": purpose or "working",
                     "images": 0, "used": LAST_MODEL.get("name", ""), "secs": round(time.time() - t0, 1), "ok": ok})


def _claude_tools(prompt: str, cwd: Path, allowed: str, max_turns: int = 30, timeout: int = 1800, purpose: str = "") -> str:
    if skills_now():
        prompt = with_skills(prompt, Path(cwd))
        allowed = allowed if "Read" in allowed.split(",") else allowed + ",Read"
        max_turns += 3 * len(skills_now())
    if not installed().get("claude"):
        raise LocalAIError("Claude Code isn't installed on this computer")
    from .groq_ai import report_call
    model = job_model("claude")
    t0, ok = time.time(), False
    try:
        cmd = ["claude", "-p", prompt, "--output-format", "json", "--allowedTools", allowed, "--max-turns", str(max_turns)]
        if model:
            cmd += ["--model", model]
        try:
            r = _run(cmd, cwd, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise LocalAIError(f"Claude Code took longer than {timeout // 60} minutes")
        try:
            out = json.loads(r.stdout)
        except Exception:
            raise LocalAIError(f"claude -p failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
        used = list((out.get("modelUsage") or {}).keys())
        LAST_MODEL["name"] = ", ".join(used) if used else (model or "")
        _record_claude(out, model)
        if out.get("is_error") and out.get("subtype") not in ("error_max_turns",):
            raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
        ok = True
        return out.get("result", "") or ""
    finally:
        report_call({"provider": "claude", "model": model or "default", "effort": "default", "purpose": purpose or "working",
                     "images": 0, "used": LAST_MODEL.get("name", ""), "secs": round(time.time() - t0, 1), "ok": ok})
