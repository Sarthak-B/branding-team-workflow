"""AI accounts — several Claude and GPT (Codex) logins on one runner, picked per job.

The admin connects accounts in the dashboard (Admin settings → AI accounts). They are saved encrypted in the repo
(config/ai.json) and every dashboard hands them to its own runner over localhost (POST /ai/accounts, with the
pairing token) — never through the relay. They are kept here in ~/.creator-studio/ai_accounts.json (owner-only).

A job names an account id; while it runs, every `claude` / `codex` call of that job gets that account's login:
  * Claude: a subscription token from `claude setup-token` (sk-ant-oat…) → CLAUDE_CODE_OAUTH_TOKEN,
            or an API key (sk-ant-api…) → ANTHROPIC_API_KEY.
  * GPT:    an OpenAI API key (sk-…) → OPENAI_API_KEY / CODEX_API_KEY,
            or a ChatGPT login (the auth.json `codex login` writes) → its own CODEX_HOME folder.
No account chosen (or none connected) = the computer's own `claude` / `codex` login, exactly as before.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import threading
from pathlib import Path

HOME = Path.home() / ".creator-studio"
FILE = HOME / "ai_accounts.json"
CODEX_HOMES = HOME / "codex-accounts"
KINDS = ("claude", "gpt")
PROVIDER = {"claude": "claude", "gpt": "codex"}

_LOCK = threading.Lock()
_ACCTS: dict[str, dict] = {}
_LOCAL = threading.local()          # the account of the job running on this thread


def _load():
    try:
        data = json.loads(FILE.read_text())
        _ACCTS.clear()
        _ACCTS.update({a["id"]: a for a in data.get("accounts", []) if _valid(a)})
    except Exception:
        pass


def _valid(a) -> bool:
    return (isinstance(a, dict) and re.fullmatch(r"[a-z0-9]{4,24}", str(a.get("id", ""))) is not None
            and a.get("kind") in KINDS and isinstance(a.get("secret"), str) and 20 <= len(a["secret"]) <= 20000)


def fingerprint() -> str:
    """Changes whenever the set of accounts or any secret changes (the dashboard compares it before sending again)."""
    with _LOCK:
        raw = json.dumps(sorted((a["id"], a["kind"], a.get("name", ""), a["secret"]) for a in _ACCTS.values()))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def set_all(accounts: list) -> int:
    good = [{"id": a["id"], "kind": a["kind"], "name": str(a.get("name") or "")[:40], "secret": a["secret"].strip()}
            for a in (accounts or []) if _valid(a)]
    with _LOCK:
        _ACCTS.clear()
        _ACCTS.update({a["id"]: a for a in good})
        HOME.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"accounts": good}))
        try:
            tmp.chmod(0o600)
        except Exception:
            pass
        os.replace(tmp, FILE)
    return len(good)


def public() -> list[dict]:
    with _LOCK:
        return [{"id": a["id"], "kind": a["kind"], "name": a.get("name", ""), "tail": tail(a["secret"])} for a in _ACCTS.values()]


def tail(secret: str) -> str:
    s = secret.strip()
    if s.startswith("{"):
        try:
            acc = (json.loads(s).get("tokens") or {}).get("account_id") or ""
            return ("ChatGPT …" + acc[-4:]) if acc else "ChatGPT login"
        except Exception:
            return "ChatGPT login"
    return "…" + s[-4:]


def get(acct_id: str) -> dict | None:
    with _LOCK:
        return _ACCTS.get(acct_id or "")


# ---------------------------------------------------------------- per-job account

@contextlib.contextmanager
def use(acct_id: str):
    prev = getattr(_LOCAL, "id", "")
    _LOCAL.id = acct_id or ""
    try:
        yield
    finally:
        _LOCAL.id = prev


@contextlib.contextmanager
def own_login():
    """Run a step on the computer's own login (e.g. Captik, which is connected in this computer's Claude Code)."""
    prev = getattr(_LOCAL, "id", "")
    _LOCAL.id = ""
    try:
        yield
    finally:
        _LOCAL.id = prev


def current() -> str:
    return getattr(_LOCAL, "id", "") or ""


def bind(acct_id: str):
    """Set the account for this thread (the job's worker thread)."""
    _LOCAL.id = acct_id or ""


def env_for(cmd0: str, acct_id: str | None = None) -> dict | None:
    """Extra environment for one CLI call, or None to use the computer's own login."""
    a = get(acct_id if acct_id is not None else current())
    if not a:
        return None
    s = a["secret"].strip()
    env = dict(os.environ)
    if a["kind"] == "claude" and cmd0 == "claude":
        for k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN"):
            env.pop(k, None)
        env["ANTHROPIC_API_KEY" if s.startswith("sk-ant-api") else "CLAUDE_CODE_OAUTH_TOKEN"] = s
        return env
    if a["kind"] == "gpt" and cmd0 == "codex":
        if s.startswith("{"):
            home = CODEX_HOMES / a["id"]
            home.mkdir(parents=True, exist_ok=True)
            auth = home / "auth.json"
            # write our copy once; afterwards Codex refreshes it in place (its refresh token rotates)
            seen = home / ".source"
            src_hash = hashlib.sha256(s.encode()).hexdigest()
            if not auth.exists() or (seen.read_text() if seen.exists() else "") != src_hash:
                auth.write_text(s)
                seen.write_text(src_hash)
                try:
                    auth.chmod(0o600)
                except Exception:
                    pass
            env["CODEX_HOME"] = str(home)
            env.pop("OPENAI_API_KEY", None)
            env.pop("CODEX_API_KEY", None)
        else:
            env["OPENAI_API_KEY"] = s
            env["CODEX_API_KEY"] = s
        return env
    return None


def provider_of(acct_id: str) -> str | None:
    a = get(acct_id)
    return PROVIDER.get(a["kind"]) if a else None


_load()
