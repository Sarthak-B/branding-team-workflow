"""Credit / usage ledger behind the dashboard's credit meters.

Every AI call and Flow generation is recorded here (provider, tool, tokens, cost, credits). The local runner
saves the ledger to ~/.creator-studio/usage.json; cloud runs send each record to the dashboard over the relay.
Remaining-quota facts that a provider reports (Groq rate-limit headers, Codex limit percentages, Flow credit
balance, Antigravity/Claude usage panels) are kept in QUOTA with the time they were read.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

_LOCK = threading.Lock()
LEDGER: list[dict] = []
QUOTA: dict[str, dict] = {}
class _Context(threading.local):
    """Which tool / job an AI call belongs to — per runner thread, so jobs running side by side are counted apart."""
    def __init__(self):
        self.d = {"tool": "", "job": ""}

    def update(self, **k):
        self.d.update(k)

    def get(self, k, default=None):
        return self.d.get(k, default)


CONTEXT = _Context()                    # set by the runner for each job
HOOK = None                             # cloud: sends records to the dashboard
_FILE: Path | None = None
KEEP_DAYS = 35


def use_file(path: Path):
    """Persist the ledger (local runner only)."""
    global _FILE
    _FILE = path
    try:
        data = json.loads(path.read_text())
        LEDGER[:] = [r for r in data.get("ledger", []) if r.get("t", 0) > time.time() - KEEP_DAYS * 86400]
        QUOTA.update(data.get("quota", {}))
    except Exception:
        pass


def _save():
    if not _FILE:
        return
    try:
        _FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = _FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ledger": LEDGER[-5000:], "quota": QUOTA}))
        os.replace(tmp, _FILE)
    except Exception:
        pass


def record(provider: str, tokens_in: int = 0, tokens_out: int = 0, cost_usd: float = 0.0,
           credits: float = 0, calls: int = 1, model: str = "", note: str = ""):
    try:
        from . import ai_accounts
        acct = ai_accounts.current()
    except Exception:
        acct = ""
    r = {"t": time.time(), "provider": provider, "tool": CONTEXT.get("tool", ""), "job": CONTEXT.get("job", ""), "acct": acct,
         "in": int(tokens_in or 0), "out": int(tokens_out or 0), "cost": round(float(cost_usd or 0), 5),
         "credits": float(credits or 0), "calls": calls, "model": model, "note": note}
    with _LOCK:
        LEDGER.append(r)
        _save()
    if HOOK:
        try:
            HOOK({"t": "usage", "rec": r})
        except Exception:
            pass
    return r


def set_quota(provider: str, **info):
    info["t"] = time.time()
    with _LOCK:
        QUOTA[provider] = {**QUOTA.get(provider, {}), **info}
        _save()
    if HOOK:
        try:
            HOOK({"t": "quota", "provider": provider, "quota": QUOTA[provider]})
        except Exception:
            pass


def _sum(rows):
    return {"calls": sum(r["calls"] for r in rows), "tokens": sum(r["in"] + r["out"] for r in rows),
            "cost": round(sum(r["cost"] for r in rows), 4), "credits": sum(r["credits"] for r in rows)}


def job_total(job: str) -> dict:
    """One job's AI use, for the run record: tokens, $ (API-equivalent), calls, which account and model."""
    with _LOCK:
        rows = [r for r in LEDGER if r.get("job") == job and r["provider"] != "flow"]
    t = _sum(rows) if rows else {"calls": 0, "tokens": 0, "cost": 0, "credits": 0}
    t["acct"] = next((r.get("acct") for r in reversed(rows) if r.get("acct")), "")
    t["provider"] = rows[-1]["provider"] if rows else ""
    t["model"] = next((r.get("model") for r in reversed(rows) if r.get("model")), "")
    return t


def accounts(days: int = 31) -> dict:
    """Per account (\"\" = this computer's own login): tokens, $, calls and jobs per day, plus when it was last used."""
    since = time.time() - days * 86400
    out: dict = {}
    with _LOCK:
        rows = [r for r in LEDGER if r["t"] >= since and r["provider"] != "flow"]
    for r in rows:
        a = out.setdefault(r.get("acct", ""), {"days": {}, "last": 0, "provider": r["provider"]})
        d = time.strftime("%Y-%m-%d", time.localtime(r["t"]))
        x = a["days"].setdefault(d, {"tokens": 0, "cost": 0.0, "calls": 0, "jobs": set()})
        x["tokens"] += r["in"] + r["out"]; x["cost"] += r["cost"]; x["calls"] += r["calls"]
        if r.get("job"):
            x["jobs"].add(r["job"])
        a["last"] = max(a["last"], r["t"])
    for a in out.values():
        for x in a["days"].values():
            x["jobs"] = len(x["jobs"]); x["cost"] = round(x["cost"], 4)
    return out


def summary(job: str = "", jobs: list | None = None) -> dict:
    now = time.time()
    lt = time.localtime(now)
    day0 = now - (lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec)
    week0 = day0 - lt.tm_wday * 86400
    out = {}
    with _LOCK:
        rows = list(LEDGER)
    for p in sorted({r["provider"] for r in rows} | set(QUOTA)):
        pr = [r for r in rows if r["provider"] == p]
        out[p] = {"today": _sum([r for r in pr if r["t"] >= day0]), "week": _sum([r for r in pr if r["t"] >= week0]),
                  "five_h": _sum([r for r in pr if r["t"] >= now - 5 * 3600]),
                  "by_tool": {t: _sum([r for r in pr if r["tool"] == t and r["t"] >= day0]) for t in ("thumbnail", "broll", "script")},
                  "quota": QUOTA.get(p, {})}
        if job:
            out[p]["job"] = _sum([r for r in pr if r["job"] == job])
        if jobs:
            out[p]["jobs"] = {j: _sum([r for r in pr if r["job"] == j]) for j in jobs if j}
    return out
