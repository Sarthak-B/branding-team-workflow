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


CANCEL = threading.Event()   # set by the local runner when the user presses Cancel


def check_cancel():
    if CANCEL.is_set():
        raise Cancelled("Stopped by you")


class _Result:
    def __init__(self, rc, out, err):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _run(cmd, cwd, stdin=None):
    """Run a CLI with a timeout, but stop it at once when CANCEL is set."""
    check_cancel()
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         stdin=stdin, start_new_session=True)
    t0 = time.time()
    while True:
        try:
            out, err = p.communicate(timeout=0.25)
            return _Result(p.returncode, out, err)
        except subprocess.TimeoutExpired:
            if CANCEL.is_set() or time.time() - t0 > TIMEOUT:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except Exception:
                    p.kill()
                p.communicate()
                if CANCEL.is_set():
                    raise Cancelled("Stopped by you")
                raise subprocess.TimeoutExpired(cmd, TIMEOUT)


def installed() -> dict:
    return {"claude": bool(shutil.which("claude")), "codex": bool(shutil.which("codex"))}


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


JSON_RULE = "\n\nReply with ONLY the JSON object, no markdown fences and no extra text."


LAST_MODEL = {"name": ""}


def _claude(prompt: str, paths: list[Path], cwd: Path, model: str | None, effort: str | None = None) -> str:
    if paths:
        listing = "\n".join(f"- image {i}: {p.name}" for i, p in enumerate(paths))
        prompt = (f"Use the Read tool to look at these image files in the current folder, in this order "
                  f"(index starts at 0):\n{listing}\n\n{prompt}")
    base = ["claude", "-p", prompt + JSON_RULE, "--output-format", "json", "--allowedTools", "Read", "--max-turns", "8"]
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
    if out.get("is_error") or out.get("subtype") not in (None, "success"):
        raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
    return out.get("result", "")


def _codex(prompt: str, paths: list[Path], cwd: Path, model: str | None, effort: str | None = None) -> str:
    last = cwd / "last_message.txt"
    if paths:
        prompt = f"The attached images are in order (index starts at 0).\n\n{prompt}"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-o", str(last)]
    for p in paths:
        cmd += ["-i", str(p)]
    if model:
        cmd += ["-m", model]
    if effort:
        cmd += ["-c", f"model_reasoning_effort={effort}"]
    cmd.append(prompt + JSON_RULE)
    LAST_MODEL["name"] = model or "codex default"
    r = _run(cmd, cwd, stdin=subprocess.DEVNULL)
    if last.exists() and last.read_text().strip():
        return last.read_text()
    raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")


def chat_json(prompt: str, images: list | None = None, provider: str | None = None, **_) -> dict:
    provider = provider or os.environ.get("AI_PROVIDER", "claude")
    if not installed().get(provider):
        raise LocalAIError(f"`{provider}` is not installed or not on PATH on this computer")
    from .groq_ai import purpose_of, report_call
    model = os.environ.get("CLAUDE_MODEL" if provider == "claude" else "CODEX_MODEL") or None
    effort = os.environ.get("CLAUDE_EFFORT" if provider == "claude" else "CODEX_EFFORT") or None
    t0 = __import__("time").time()
    info = {"provider": provider, "model": model or "default", "effort": effort or "default",
            "purpose": purpose_of(prompt), "images": len(images or [])}
    with tempfile.TemporaryDirectory(prefix="flexi_ai_") as tmp:
        cwd = Path(tmp)
        paths = _save_images(images or [], cwd)
        last_err = None
        for _attempt in range(2):
            try:
                text = _claude(prompt, paths, cwd, model, effort) if provider == "claude" else _codex(prompt, paths, cwd, model, effort)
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
    provider = provider or os.environ.get("AI_PROVIDER", "claude")
    if not installed().get(provider):
        raise LocalAIError(f"`{provider}` is not installed or not on PATH on this computer")
    from .groq_ai import report_call
    model = os.environ.get("CLAUDE_MODEL" if provider == "claude" else "CODEX_MODEL") or None
    effort = os.environ.get("CLAUDE_EFFORT" if provider == "claude" else "CODEX_EFFORT") or None
    t0 = time.time()
    info = {"provider": provider, "model": model or "default", "effort": effort or "default",
            "purpose": purpose, "images": len(images or [])}
    ok, text = False, ""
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
            # running out of turns still leaves the files it wrote, so only hard errors fail
            if out.get("is_error") and out.get("subtype") not in ("error_max_turns",):
                raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
            text = out.get("result", "") or ""
        else:
            last = cwd / "last_message.txt"
            cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "--ephemeral",
                   "-C", str(cwd), "-o", str(last)]
            for p in images or []:
                cmd += ["-i", str(p)]
            if model:
                cmd += ["-m", model]
            if effort:
                cmd += ["-c", f"model_reasoning_effort={effort}"]
            cmd.append(prompt)
            LAST_MODEL["name"] = model or "codex default"
            r = _run(cmd, cwd, stdin=subprocess.DEVNULL)
            text = last.read_text() if last.exists() else ""
            if r.returncode != 0 and not text:
                raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
        ok = True
        return text
    finally:
        report_call({**info, "used": LAST_MODEL.get("name", ""), "secs": round(time.time() - t0, 1), "ok": ok})
