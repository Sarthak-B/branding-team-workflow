"""Local AI backends: Claude Code (`claude -p`) and Codex CLI (`codex exec`), using the
subscriptions already signed in on this computer. Same interface as groq_ai.chat_json.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .groq_ai import GroqError, _extract_json

TIMEOUT = int(os.environ.get("LOCAL_AI_TIMEOUT", "240"))


class LocalAIError(GroqError):
    pass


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


def _claude(prompt: str, paths: list[Path], cwd: Path, model: str | None) -> str:
    if paths:
        listing = "\n".join(f"- image {i}: {p.name}" for i, p in enumerate(paths))
        prompt = (f"Use the Read tool to look at these image files in the current folder, in this order "
                  f"(index starts at 0):\n{listing}\n\n{prompt}")
    cmd = ["claude", "-p", prompt + JSON_RULE, "--output-format", "json", "--allowedTools", "Read", "--max-turns", "8"]
    if model:
        cmd += ["--model", model]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
    try:
        out = json.loads(r.stdout)
    except Exception:
        raise LocalAIError(f"claude -p failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    if out.get("is_error") or out.get("subtype") not in (None, "success"):
        raise LocalAIError(f"claude -p: {str(out.get('result') or out.get('subtype'))[:300]}")
    return out.get("result", "")


def _codex(prompt: str, paths: list[Path], cwd: Path, model: str | None) -> str:
    last = cwd / "last_message.txt"
    if paths:
        prompt = f"The attached images are in order (index starts at 0).\n\n{prompt}"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--ephemeral", "-o", str(last)]
    for p in paths:
        cmd += ["-i", str(p)]
    if model:
        cmd += ["-m", model]
    cmd.append(prompt + JSON_RULE)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    if last.exists() and last.read_text().strip():
        return last.read_text()
    raise LocalAIError(f"codex exec failed (exit {r.returncode}): {(r.stderr or r.stdout)[-300:]}")


def chat_json(prompt: str, images: list | None = None, provider: str | None = None, **_) -> dict:
    provider = provider or os.environ.get("AI_PROVIDER", "claude")
    if not installed().get(provider):
        raise LocalAIError(f"`{provider}` is not installed or not on PATH on this computer")
    model = os.environ.get("CLAUDE_MODEL" if provider == "claude" else "CODEX_MODEL") or None
    with tempfile.TemporaryDirectory(prefix="flexi_ai_") as tmp:
        cwd = Path(tmp)
        paths = _save_images(images or [], cwd)
        last_err = None
        for _attempt in range(2):
            try:
                text = _claude(prompt, paths, cwd, model) if provider == "claude" else _codex(prompt, paths, cwd, model)
                return _extract_json(text)
            except subprocess.TimeoutExpired:
                last_err = f"{provider} took longer than {TIMEOUT}s"
            except (ValueError, json.JSONDecodeError) as e:
                last_err = f"{provider} reply was not valid JSON ({e})"
        raise LocalAIError(last_err or f"{provider} failed")
