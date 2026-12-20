"""HeyGen generation: pictures (thumbnail covers) and video shots (B-roll clips), on the team's HeyGen API key.

The work is done by the HyperFrames CLI (`hyperframes media-use generate`), which calls HeyGen's models with
HEYGEN_API_KEY and bills the key's API credits: images on Nano Banana (with reference pictures), video shots on
heygen-video-1 (5-15 s, 768p). The key comes from the admin panel: the dashboard hands it to this computer's runner
over localhost (~/.creator-studio/heygen.key), or the shell sets HEYGEN_API_KEY. It is never logged.

`generate()` has the same shape as the old Google Flow `flow.generate()`, so the thumbnail and B-roll engines call it
the same way.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import cli_ai, edit

HF_GEN_VERSION = os.environ.get("HYPERFRAMES_GEN_VERSION", "0.10.49")   # `media-use generate` as tested with this release
IMAGE_MODEL = os.environ.get("HEYGEN_IMAGE_MODEL", "")                     # empty = HyperFrames' default (Nano Banana)


class HeygenError(RuntimeError):
    pass


def _npx() -> str | None:
    return shutil.which("npx") or shutil.which("npx.cmd")


def status() -> dict:
    """What /health reports: can this computer make HeyGen pictures and clips right now?"""
    if not edit.heygen_key():
        return {"ok": False, "why": "The team's HeyGen key isn't on this computer yet — the admin adds it in Admin → AI accounts → HeyGen, then open the dashboard here once."}
    if not _npx():
        return {"ok": False, "why": "Node.js isn't installed on this computer (HeyGen runs through it). Install Node 22 or newer from nodejs.org."}
    return {"ok": True, "why": ""}


def _safe(name: str) -> str:
    return re.sub(r"[^\w .-]+", "", name).strip()[:60] or "heygen"


def _last_json(text: str) -> dict:
    """The CLI prints one JSON object (sometimes after warnings): take the last {...} block that parses."""
    for m in reversed(list(re.finditer(r"\{", text))):
        try:
            return json.loads(text[m.start():])
        except Exception:
            continue
    return {}


def _friendly(res: dict, raw: str) -> str:
    msg = str(res.get("error") or res.get("message") or res.get("reason") or "").strip()
    code = str(res.get("code") or "")
    low = (msg + " " + code + " " + raw[-400:]).lower()
    if "401" in low or "unauthor" in low or "invalid api" in low or "api key" in low and "invalid" in low:
        return "HeyGen didn't accept the team's API key — the admin checks it in Admin → AI accounts → HeyGen."
    if "402" in low or "insufficient" in low or "credit" in low and ("exhaust" in low or "not enough" in low):
        return "The HeyGen account is out of API credits — add credits on heygen.com, then run it again."
    if "429" in low or "rate" in low and "limit" in low:
        return "HeyGen is busy (too many requests) — wait a minute and run it again."
    return msg[:300] or "HeyGen couldn't make it (no reason given)."


def generate(kind: str, prompt: str, out_dir: Path, refs: list[Path] | None = None, aspect: str = "9:16",
             name: str = "heygen", log=print, seconds: int = 5, timeout_s: int = 900) -> Path:
    """Make one picture ('image') or video shot ('video') on HeyGen and save it in out_dir. Returns the file."""
    if kind not in ("image", "video"):
        raise ValueError(kind)
    key = edit.heygen_key()
    if not key:
        raise HeygenError(status()["why"])
    npx = _npx()
    if not npx:
        raise HeygenError(status()["why"])
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fname = _safe(name) + (".png" if kind == "image" else ".mp4")
    cmd = [npx, "--yes", f"hyperframes@{HF_GEN_VERSION}", "media-use", "generate", "--type", kind,
           "--prompt", prompt[:3800], "--out", fname]
    if kind == "image":
        if refs:
            names = []
            for i, r in enumerate(refs[:4]):     # references are read from inside the project folder
                r = Path(r)
                if not r.exists():
                    continue
                local = out_dir / f"ref{i + 1}{r.suffix.lower() or '.jpg'}"
                if r.resolve() != local.resolve():
                    shutil.copy(r, local)
                names.append(local.name)
            if names:
                cmd += ["--reference", ",".join(names)]
        cmd += ["--aspect", aspect]
        if IMAGE_MODEL:
            cmd += ["--model", IMAGE_MODEL]
    else:
        cmd += ["--seconds", str(max(5, min(15, int(seconds or 5)))), "--aspect", aspect]
    env = {**os.environ, "HEYGEN_API_KEY": key}
    env.setdefault("NODE_USE_ENV_PROXY", "1")    # follow HTTPS_PROXY where the network needs one (harmless otherwise)
    log(f"HeyGen: making {'a picture' if kind == 'image' else f'a {max(5, min(15, int(seconds or 5)))} s clip'} ({aspect})…")
    t0 = time.time()
    flags = 0x08000000 if os.name == "nt" else 0     # no console window on Windows
    proc = subprocess.Popen(cmd, cwd=str(out_dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", creationflags=flags)
    buf = []
    try:
        while True:
            try:
                out, _ = proc.communicate(timeout=1)
                buf.append(out or "")
                break
            except subprocess.TimeoutExpired:
                cli_ai.check_cancel()
                if time.time() - t0 > timeout_s:
                    proc.kill()
                    raise HeygenError(f"HeyGen took longer than {timeout_s // 60} minutes — run it again.")
    except cli_ai.Cancelled:
        proc.kill()
        raise
    raw = "".join(buf).replace(key, "•••")
    res = _last_json(raw)
    f = out_dir / fname
    if proc.returncode != 0 or res.get("ok") is False or not f.exists() or f.stat().st_size == 0:
        raise HeygenError(_friendly(res, raw))
    log(f"✓ HeyGen {kind} ready ({time.time() - t0:.0f} s)")
    return f


def check_key(key: str | None = None, timeout: int = 15) -> dict:
    """Admin 'Test key': ask HeyGen for the key's remaining API quota (no charge)."""
    import requests
    key = (key or edit.heygen_key() or "").strip()
    if not key:
        return {"ok": False, "error": "No HeyGen key to test."}
    try:   # v3 is current; v2 (remaining_quota) is HeyGen's legacy API and only a fallback
        r = requests.get("https://api.heygen.com/v3/users/me", headers={"X-Api-Key": key, "Accept": "application/json"}, timeout=timeout)
        if r.status_code == 404:
            r = requests.get("https://api.heygen.com/v2/user/remaining_quota", headers={"X-Api-Key": key, "Accept": "application/json"}, timeout=timeout)
    except Exception as e:
        return {"ok": False, "error": f"Couldn't reach HeyGen ({type(e).__name__})."}
    if r.status_code in (401, 403):
        return {"ok": False, "error": "HeyGen didn't accept this key."}
    if not r.ok:
        return {"ok": False, "error": f"HeyGen answered {r.status_code}."}
    try:
        j = r.json() or {}
    except Exception:
        j = {}
    return {"ok": True, "quota": _credits(j)}


def _credits(j):
    """The first number under a key that names credits / quota / balance, wherever HeyGen puts it."""
    stack = [j]
    while stack:
        x = stack.pop(0)
        if isinstance(x, dict):
            for k, v in x.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool) and any(w in k.lower() for w in ("credit", "quota", "balance")):
                    return v
                if isinstance(v, (dict, list)):
                    stack.append(v)
        elif isinstance(x, list):
            stack.extend(x)
    return None
