"""Minimal Groq client (OpenAI-compatible chat completions) with image support and JSON mode."""
from __future__ import annotations

import threading
import base64
import io
import json
import os
import re
import time
from pathlib import Path

import requests
from PIL import Image

API_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_IMAGES_PER_REQUEST = 3  # qwen/qwen3.8-27b limit on Groq


class GroqError(RuntimeError):
    pass


# Called after every AI call with {provider, model, effort, secs, purpose, ok} so the dashboard can show it.
CALL_HOOK = None
_TL = threading.local()


def set_hook(fn):
    """Where this thread's AI-call reports go (each runner job logs its own calls)."""
    _TL.hook = fn
PURPOSES = [("final trim of talking-head", "tightening the clips"), ("stand-alone Instagram Reels", "choosing the best moments"), ("write Instagram Reel text", "writing the post"), ("Score each", "ranking references"), ("measuring a", "reading a reference layout"),
            ("photos of the same presenter", "describing SB photos"), ("Pick the presenter photo", "matching SB poses"),
            ("cover headlines", "writing headlines"), ("thumbnail headlines", "writing headlines"),
            ("video scripts", "writing the script"), ("B-roll", "planning shots")]


def purpose_of(prompt: str) -> str:
    return next((p for k, p in PURPOSES if k in prompt), "thinking")


def report_call(info: dict):
    hook = getattr(_TL, "hook", None) or CALL_HOOK
    if hook:
        try:
            hook(info)
        except Exception:
            pass


def vision_model() -> str:
    return os.environ.get("GROQ_VISION_MODEL") or "qwen/qwen3.8-27b"


def text_model() -> str:
    return os.environ.get("GROQ_TEXT_MODEL") or vision_model()


def provider() -> str:
    """groq (cloud run) or claude / codex (local run through the signed-in CLI)."""
    try:
        from . import cli_ai
        p = getattr(cli_ai._JOB, "p", None)   # the provider of the job running on this thread (jobs run side by side)
    except Exception:
        p = None
    return (p or os.environ.get("AI_PROVIDER") or "groq").lower()


def available() -> bool:
    return provider() in ("claude", "codex", "antigravity") or bool(os.environ.get("GROQ_API_KEY"))


def format_call(i: dict) -> str:
    """One readable line per AI call for the live log."""
    who = {"claude": "Claude", "codex": "Codex", "antigravity": "Antigravity", "groq": "Groq"}.get(i.get("provider"), i.get("provider", "AI"))
    model = i.get("used") or i.get("model") or ""
    eff = i.get("effort")
    bits = [f"AI · {who} {model}".strip()]
    if eff and eff != "default":
        bits.append(f"{eff} effort")
    bits.append(i.get("purpose", "thinking"))
    if i.get("images"):
        bits.append(f"{i['images']} image{'s' if i['images'] > 1 else ''}")
    bits.append(f"{i.get('secs', 0)}s " + ("✓" if i.get("ok") else "✗ failed"))
    return " · ".join(bits)


def describe() -> str:
    p = provider()
    if p in ("claude", "codex", "antigravity"):
        from .cli_ai import NAMES, job_model, job_effort
        model = job_model(p) or "default model"
        effort = job_effort(p) or "default"
        return f"{NAMES[p]} · model {model} · effort {effort} (this computer)"
    return f"groq ({vision_model()})" if available() else "OFF — using measured fallbacks only"


def image_part(path_or_img, max_side: int = 768) -> dict:
    img = path_or_img if isinstance(path_or_img, Image.Image) else Image.open(path_or_img)
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}


def _extract_json(text: str):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}|\[.*\]", text, flags=re.S)
        if m:
            return json.loads(m.group(0))
        raise


def chat_json(prompt: str, images: list | None = None, model: str | None = None,
              system: str | None = None, temperature: float = 0.3, retries: int = 4) -> dict:
    if provider() in ("claude", "codex", "antigravity"):
        from . import cli_ai
        return cli_ai.chat_json((system + "\n\n" + prompt) if system else prompt, images, provider=provider())
    t0 = time.time()
    try:
        out = _groq_chat(prompt, images, model, system, temperature, retries)
        report_call({"provider": "groq", "model": model or (vision_model() if images else text_model()), "effort": "",
                     "secs": round(time.time() - t0, 1), "purpose": purpose_of(prompt), "images": len(images or []), "ok": True})
        return out
    except Exception:
        report_call({"provider": "groq", "model": model or vision_model(), "effort": "", "secs": round(time.time() - t0, 1),
                     "purpose": purpose_of(prompt), "images": len(images or []), "ok": False})
        raise


def _track_groq(r, model):
    """Record tokens and the free-tier limits Groq reports on every reply (for the credit meter)."""
    from . import usage
    try:
        u = r.json().get("usage") or {}
        usage.record("groq", u.get("prompt_tokens", 0), u.get("completion_tokens", 0), model=model)
        h = r.headers
        q = {}
        for k, name in (("x-ratelimit-remaining-requests", "requests_left"), ("x-ratelimit-limit-requests", "requests_limit"),
                        ("x-ratelimit-remaining-tokens", "tokens_left"), ("x-ratelimit-limit-tokens", "tokens_limit"),
                        ("x-ratelimit-reset-requests", "requests_reset")):
            if h.get(k) is not None:
                v = h.get(k)
                q[name] = int(v) if v.isdigit() else v
        if q:
            usage.set_quota("groq", **q)
    except Exception:
        pass


def _groq_chat(prompt, images, model, system, temperature, retries) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise GroqError("GROQ_API_KEY is not set")
    images = images or []
    if len(images) > MAX_IMAGES_PER_REQUEST:
        raise GroqError(f"At most {MAX_IMAGES_PER_REQUEST} images per request")
    content = [{"type": "text", "text": prompt}] + [image_part(i) for i in images]
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": content if images else prompt})
    body = {
        "model": model or (vision_model() if images else text_model()),
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "max_completion_tokens": 1500,
    }
    last = None
    for attempt in range(retries):
        try:
            r = requests.post(API_URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=90)
        except requests.RequestException as e:
            last = str(e)
            time.sleep(2 * (attempt + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            wait = float(r.headers.get("retry-after") or 0) or 3 * (attempt + 1)
            last = f"HTTP {r.status_code}"
            time.sleep(min(wait, 30))
            continue
        if r.status_code != 200:
            # JSON mode can reject a reply that isn't valid JSON; retry once without it.
            if r.status_code == 400 and "json" in r.text.lower() and "response_format" in body:
                body.pop("response_format")
                last = "json_validate_failed"
                continue
            raise GroqError(f"Groq HTTP {r.status_code}: {r.text[:300]}")
        _track_groq(r, body["model"])
        try:
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as e:
            last = f"bad JSON: {e}"
            continue
    raise GroqError(f"Groq request failed after {retries} tries ({last})")
