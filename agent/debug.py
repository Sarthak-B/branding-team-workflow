"""
AI debugger: the dashboard's "Analyze" and "Debug & fix" buttons on every error.

The dashboard sends the error (code, message, why, fix), what was going on (page, tool, run place, versions, recent
errors, the run's last steps) and, when the error belongs to a run on this computer, that run's id. Claude Code — on the
account the admin picked as the debugger (Admin → Security) — then:
  * analyze: reads the error, the run's log and this runner's code, and explains what happened, why, and how to fix it.
             It changes nothing (read-only tools).
  * fix:     does the same, then fixes what it can on this computer (installs, settings, caches, broken plugin copies)
             and says what it did. It never prints secrets, never pushes code and never deletes the user's media.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import cli_ai

AGENT = Path(__file__).resolve().parent
STEPS = ["Read the error", "Look into it", "Answer"]
FIX_STEPS = ["Read the error", "Find the cause", "Fix it", "Answer"]
SECRETISH = re.compile(r"(sk-ant-[A-Za-z0-9_\-]{8,}|github_pat_[A-Za-z0-9_]{12,}|ghp_[A-Za-z0-9]{12,}|gho_[A-Za-z0-9]{12,}"
                       r"|xox[bap]-[A-Za-z0-9\-]{10,}|AIza[0-9A-Za-z_\-]{20,}|(?:api[_-]?key|token|secret)[\"' :=]+[A-Za-z0-9_\-\.]{16,})", re.I)


def scrub(text: str) -> str:
    return SECRETISH.sub("[hidden]", str(text or ""))


def _clip(x, n):
    s = scrub(json.dumps(x, ensure_ascii=False, indent=1) if not isinstance(x, str) else x)
    return s if len(s) <= n else s[:n] + " …"


def run(job: dict, body: dict, log, set_step, run_log: list[str] | None = None) -> dict:
    mode = "fix" if body.get("mode") == "fix" else "analyze"
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    ctx = body.get("context") if isinstance(body.get("context"), dict) else {}
    if not str(err.get("msg") or "").strip():
        raise ValueError("No error to look at.")
    if not cli_ai.installed().get("claude"):
        raise RuntimeError("Claude Code isn't installed on this computer — Settings → AI CLIs shows the one-line install.")
    set_step(job, 0)
    work = Path.home() / ".creator-studio" / "debug" / job["id"]
    work.mkdir(parents=True, exist_ok=True)
    (work / "error.json").write_text(_clip(err, 6000), "utf-8")
    (work / "context.json").write_text(_clip(ctx, 20000), "utf-8")
    if run_log:
        (work / "run_log.txt").write_text(_clip("\n".join(run_log[-400:]), 60000), "utf-8")
    log(f"{'Debugging' if mode == 'fix' else 'Analyzing'} {err.get('code') or 'the error'}: {str(err.get('msg'))[:160]}")
    set_step(job, 1)
    common = f"""You are the debugger for "Creator Studio", a team dashboard (one web page) with a Python runner on this computer
that runs its jobs with AI command-line tools, FFmpeg, HyperFrames and Google Drive.

The files in this folder describe the error the person just saw:
- error.json — the error code, the exact message, and the dashboard's own guess at why and what to do
- context.json — the page, the tool, where the run ran, versions, the browser, recent errors and the run's last steps
{'- run_log.txt — the full log of the run that failed on this computer' if run_log else ''}
The runner's code is in {AGENT} (local_server.py serves the dashboard, worker.py takes team jobs, one file per tool).
The runner keeps its data in {Path.home() / '.creator-studio'}. Secrets live there too: never print, copy or quote a key,
token or password — say "the key" instead.
"""
    if mode == "analyze":
        prompt = common + """
Find the real cause. Read the files above, then whatever code, logs or settings on this computer you need (read only:
change nothing). Then answer in this exact form, in plain words a non-technical creator understands:

WHAT HAPPENED: one or two sentences.
WHY: the root cause, concretely (which file, setting, tool or service, and what about it is wrong).
HOW TO FIX: numbered steps the person can follow. Mark a step "(admin)" if it needs the admin or a terminal.
CAN THE DEBUGGER FIX IT: yes / partly / no — and what "Debug & fix" would do.
"""
        tools = "Read,Grep,Glob"
        turns, limit = 40, 15 * 60
    else:
        prompt = common + """
Find the real cause, then FIX IT on this computer, and check that it's fixed (run the failing step again when it is safe
to, e.g. the same check or command). You may run commands, install or update tools, change this computer's settings for
Creator Studio, clear caches and move broken plugin copies aside (rename, don't delete).
Never: print or move secrets, push or commit code, delete the person's videos, images or projects, change other apps'
data, or touch other user accounts. If the real fix is a bug in the dashboard or runner code, don't patch the installed
copy (updates overwrite it): describe the exact change instead.
Nobody can answer questions during this run: decide yourself and stay on the safe side.

Answer at the end in this exact form, in plain words:
WHAT WAS WRONG: one or two sentences.
WHAT I DID: a short list of the changes you made (or "nothing").
STATUS: fixed / partly fixed / not fixed.
NEXT: what the person should do now (e.g. "press Try again"), and anything the admin must do.
"""
        tools = "Read,Grep,Glob,Edit,Write,Bash"
        turns, limit = 80, 40 * 60
    if mode == "fix":
        set_step(job, 2)
    t0 = time.time()
    reply = cli_ai._claude_tools(prompt, work, tools, max_turns=turns, timeout=limit, purpose=f"debug {mode}")   # the debugger account, not the computer's own login
    set_step(job, len(FIX_STEPS if mode == "fix" else STEPS) - 1)
    answer = scrub(reply).strip() or "The debugger finished without an answer."
    log(f"✓ the debugger answered in {time.time() - t0:.0f} s")
    status = ""
    m = re.search(r"STATUS:\s*([^\n]+)", answer)
    if m:
        status = m.group(1).strip().lower()
    return {"mode": mode, "answer": answer, "status": status, "code": err.get("code") or ""}
