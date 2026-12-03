"""Minimal Groq client (OpenAI-compatible chat completions) with image support and JSON mode."""
from __future__ import annotations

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
PURPOSES = [("Score each", "ranking references"), ("measuring a", "reading a reference layout"),
            ("photos of the same presenter", "describing SB photos"), ("Pick the presenter photo", "matching SB poses"),
            ("cover headlines", "writing headlines"), ("thumbnail headlines", "writing headlines"),
            ("video scripts", "writing the script"), ("B-roll", "planning shots")]


def purpose_of(prompt: str) -> str:
    return next((p for k, p in PURPOSES if k in prompt), "thinking")


def report_call(info: dict):
    if CALL_HOOK:
        try:
            CALL_HOOK(info)
        except Exception:
            pass


def vision_model() -> str:
    return os.environ.get("GROQ_VISION_MODEL") or "qwen/qwen3.8-27b"


def text_model() -> str:
    return os.environ.get("GROQ_TEXT_MODEL") or vision_model()


def provider() -> str:
    """groq (cloud run) or claude / codex (local run through the signed-in CLI)."""
    return (os.environ.get("AI_PROVIDER") or "groq").lower()


def available() -> bool:
    return provider() in ("claude", "codex") or bool(os.environ.get("GROQ_API_KEY"))


def format_call(i: dict) -> str:
    """One readable line per AI call for the live log."""
    who = {"claude": "Claude", "codex": "Codex", "groq": "Groq"}.get(i.get("provider"), i.get("provider", "AI"))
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
    if p in ("claude", "codex"):
        model = os.environ.get("CLAUDE_MODEL" if p == "claude" else "CODEX_MODEL") or "default model"
        effort = os.environ.get("CLAUDE_EFFORT" if p == "claude" else "CODEX_EFFORT") or "default"
        return f"{'Claude Code' if p == 'claude' else 'Codex'} · model {model} · effort {effort} (this computer)"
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
    if provider() in ("claude", "codex"):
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
        try:
            return _extract_json(r.json()["choices"][0]["message"]["content"])
        except Exception as e:
            last = f"bad JSON: {e}"
            continue
    raise GroqError(f"Groq request failed after {retries} tries ({last})")
