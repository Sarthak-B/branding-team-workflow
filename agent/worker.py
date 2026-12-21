"""Studio laptop sharing — lets phones and other computers run jobs on this laptop's runner.

How it works (no server of our own):
  * The team's private live channel on ntfy.sh (name derived from the team's GitHub key by the dashboard) carries
    small JSON messages. This laptop listens to it and says hello every 40 s ("worker" message: name, AI tools, busy).
  * A phone posts a "job" message (tool + the same settings a local run would send + a one-off progress channel).
  * Every free shared laptop answers with a "claim". ntfy delivers messages to everyone in the same order, so all
    laptops agree that the first claim wins — no double runs, no central server.
  * The winner runs the job exactly like a local run (Claude Code / Codex / Antigravity / FFmpeg on this laptop),
    and every few seconds posts the job's state (the same data /jobs/<id> returns) to the job's progress channel,
    plus finished images as small attachments. The phone's dashboard reads that like it reads a local runner.
  * A "cancel" message stops it.
  * One laptop can be the team's **Studio device** (the office Mac). Its hellos carry "primary": every teammate's
    dashboard then sends Thumbnails, B-roll and Script jobs straight to it ("to": its id). Jobs wait in line while
    it is busy, and up to 3 hours while it is offline. Only one device holds the role: the newest one wins.

Only people with the team key (admin) or a team code can work out the channel name. Turning sharing off stops it.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import requests

RELAY = os.environ.get("STUDIO_RELAY", "https://ntfy.sh")
ST_GAP = 12      # seconds between progress messages while a job runs (keeps the office under ntfy.sh's limit)
ST_BEAT = 30     # heartbeat even when nothing changed (the dashboard calls a laptop offline after 90 s of silence)
HOME = Path.home() / ".creator-studio"
CONF = HOME / "worker.json"
CH_RE = re.compile(r"^ffst[a-f0-9]{28}$")
JOB_CH_RE = re.compile(r"^ffj[a-z0-9]{16,40}$")
TOOLS = {"thumbnail", "broll", "script", "compress", "captions", "debug"}
ATTACH_MAX = 14 * 1024 * 1024
ANY_WINDOW = 30 * 60          # jobs for "any free laptop" go stale after 30 min
DIRECT_WINDOW = 3 * 60 * 60   # jobs sent to this device by name wait up to 3 h (Studio device queue)

CFG = {"enabled": False, "channel": "", "name": "", "id": "", "primary": False, "primary_at": 0.0}
STATE = {"connected": False, "running": None, "served": 0, "last_error": "", "seen": []}
RUNS: dict = {}   # every team job running here now, by request id (several at a time); STATE["running"] shows the first
API: dict = {}
_seen_jobs: dict = {}     # job id -> job message (+ "_t" server time)
_claims: dict = {}        # job id -> first claimer worker id
_cancelled: set = set()   # jobs the requester stopped before they started
_mine: set = set()        # jobs this laptop has started (never start twice)
_lock = threading.Lock()
_gen = {"n": 0}           # bumps when sharing is reconfigured, so old threads stop
_started_at = {"t": 0.0}
_pending = {"id": None, "t": 0.0}   # the one claim this laptop is waiting to hear back on


def _save():
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        CONF.write_text(json.dumps(CFG))
    except Exception:
        pass


# ---------------------------------------------------------------- who may run jobs here
# The channel name is not a password: guests who were approved for a few runs know it too. So every job proves itself:
#   * a teammate's job carries auth = HMAC(team key, "job:<id>")  (only people with the dashboard passcode have the key)
#   * a guest's job carries the approval the admin signed: grant + gsig = HMAC(team key, canonical grant).
#     This laptop checks it, keeps the account and tool inside it, and counts the runs — a browser can't raise its own limit.
def _team_key() -> bytes | None:
    try:
        tok = (HOME / "github.key").read_text().strip()
    except Exception:
        return None
    return hashlib.sha256(("studio-grant-v1:" + tok).encode()).digest() if tok else None


def _mac(key: bytes, text: str) -> str:
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def canonical(g: dict) -> str:
    return json.dumps(g, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def check_job(msg: dict, count: bool = False) -> str:
    """'' if this job may run here, else the reason it may not."""
    key = _team_key()
    g = msg.get("grant")
    if not g:
        if key is None:
            return ""            # this laptop hasn't got the team key yet: teammates' jobs run as before
        return "" if hmac.compare_digest(str(msg.get("auth") or ""), _mac(key, "job:" + str(msg.get("id")))) else \
            "This job didn't come from a teammate's dashboard — refresh the dashboard (or ask the admin for access) and run it again."
    if key is None:
        return "The Studio device hasn't got the team key yet — the admin opens the dashboard on it once."
    if not isinstance(g, dict) or not hmac.compare_digest(str(msg.get("gsig") or ""), _mac(key, canonical(g))):
        return "That access approval isn't valid — ask for access again."
    gid = str(g.get("gid") or "")
    if gid in (CFG.get("revoked") or []):
        return "The admin has taken this access back — ask for access again."
    if float(g.get("exp") or 0) < time.time() * 1000:
        return "This access has run out — ask for access again."
    if msg.get("tool") not in (g.get("tools") or []):
        return "Your access doesn't include this tool — ask the admin."
    acct = str((msg.get("body") or {}).get("account") or "")
    if g.get("accts") and acct not in g["accts"]:
        return "Your access doesn't include that AI account — pick one you were given."
    used = int((CFG.get("grants") or {}).get(gid, 0))
    if used >= int(g.get("builds") or 0):
        return f"You've used all {int(g.get('builds') or 0)} runs you were given — ask for access again."
    if count:
        CFG.setdefault("grants", {})[gid] = used + 1
        _save()
    return ""


RELAY_RE = re.compile(r"^https://[a-z0-9.-]+\.[a-z]{2,}(:\d{2,5})?$")


def _use_relay(url):
    """The team relay (Admin → Run places → Team relay): every message of the team goes through it."""
    global RELAY
    url = str(url or "").rstrip("/")
    if RELAY_RE.match(url) and url != RELAY:
        RELAY = url
        os.environ["STUDIO_RELAY"] = url     # the modules that read it from the environment follow too
        return True
    return False


def init(**api):
    API.update(api)
    try:
        CFG.update(json.loads(CONF.read_text()))
    except Exception:
        pass
    _use_relay(CFG.get("relay"))
    if not CFG.get("id"):
        CFG["id"] = "w" + uuid.uuid4().hex[:12]
        _save()
    if CFG.get("enabled") and CH_RE.match(CFG.get("channel", "")):
        _start()


def public_state() -> dict:
    return {"enabled": bool(CFG.get("enabled")), "name": CFG.get("name", ""), "id": CFG.get("id", ""), "channel": CFG.get("channel", ""),
            "primary": bool(CFG.get("enabled") and CFG.get("primary")), "queue": _queue_len(), "relay": RELAY,
            "connected": STATE["connected"], "running": STATE["running"], "served": STATE["served"], "error": STATE["last_error"],
            "seen": STATE["seen"][-8:]}


def _note(jid: str, outcome: str, msg: dict | None = None):
    """What happened to each team job this laptop saw — shown on its dashboard, so a job never vanishes silently."""
    with _lock:
        for x in STATE["seen"]:
            if x["id"] == jid:
                x["outcome"], x["t"] = outcome, time.time()
                return
        msg = msg or {}
        STATE["seen"].append({"id": jid, "tool": msg.get("tool", ""), "from": msg.get("fromName", ""), "outcome": outcome, "t": time.time()})
        del STATE["seen"][:-12]


def configure(body: dict) -> dict:
    """Called by the dashboard on this laptop: turn sharing on/off, set the team channel and the laptop's name."""
    enabled = bool(body.get("enabled"))
    ch = str(body.get("channel") or CFG.get("channel") or "")
    if enabled and not CH_RE.match(ch):
        return {"error": "This browser isn't connected to the team (Cloud run key or team code needed)."}
    name = re.sub(r"[^\w .'·\-]", "", str(body.get("name") or CFG.get("name") or "Studio laptop"))[:40] or "Studio laptop"
    CFG.update(enabled=enabled, channel=ch if enabled else CFG.get("channel", ""), name=name)
    if body.get("relay") and RELAY_RE.match(str(body["relay"]).rstrip("/")):
        CFG["relay"] = str(body["relay"]).rstrip("/")
        _use_relay(CFG["relay"])
    if "primary" in body:
        want = bool(body.get("primary")) and enabled
        if want and not CFG.get("primary"):
            CFG["primary_at"] = time.time()
        CFG["primary"] = want
    if not enabled:
        CFG["primary"] = False
    _save()
    _gen["n"] += 1
    STATE["connected"] = False
    if enabled:
        _start()
        print(f"  Studio sharing ON as “{name}” — teammates can run jobs on this laptop."
              + (" This is the team's Studio device." if CFG.get("primary") else ""), flush=True)
    else:
        if CH_RE.match(CFG.get("channel") or ""):
            threading.Thread(target=_post, args=(CFG["channel"], {"t": "worker", "id": CFG["id"], "name": name, "off": True}, 2), daemon=True).start()
        print("  Studio sharing OFF.", flush=True)
    return public_state()


# ---------------------------------------------------------------- relay helpers
def _post(ch: str, obj: dict, tries: int = 8) -> bool:
    body = json.dumps(obj, ensure_ascii=False).encode()
    for k in range(tries):
        try:
            if len(body) > 3800:   # long states go as a small attachment; the dashboard fetches it
                r = requests.put(f"{RELAY}/{ch}", data=body, timeout=20,
                                 headers={"Filename": "state.json", "Message": json.dumps({"t": "big"}), "Firebase": "no"})
            else:
                r = requests.post(f"{RELAY}/{ch}", data=body, timeout=10, headers={"Firebase": "no"})
            if r.status_code < 300:
                return True
            if r.status_code not in (429,) and r.status_code < 500:
                return False
            if r.status_code == 429:
                try:
                    time.sleep(min(30, max(2, float(r.headers.get("Retry-After") or 0))))
                except ValueError:
                    pass
        except requests.RequestException:
            pass
        time.sleep(min(20, 3 * (k + 1)))
    return False


def _put_file(ch: str, path: str, meta: dict) -> str:
    p = Path(path)
    for k in range(5):
        try:
            r = requests.put(f"{RELAY}/{ch}", data=p.read_bytes(), timeout=60,
                             headers={"Filename": p.name, "Message": json.dumps(meta), "Firebase": "no"})
            if r.status_code < 300:
                return ((r.json() or {}).get("attachment") or {}).get("url", "")
        except Exception:
            pass
        time.sleep(6)
    return ""


def _payload(m: dict):
    """A message's JSON, fetching it from the attachment when it was too long for a plain message."""
    att = m.get("attachment") or {}
    try:
        meta = json.loads(m.get("message") or "{}")
    except Exception:
        meta = {}
    if att.get("url") and meta.get("t") == "big":
        return _fetch_big(att["url"], tries=1)
    return meta


def _fetch_big(url: str, tries: int):
    for k in range(tries):
        try:
            r = requests.get(url, timeout=30)
            if r.ok:
                return r.json()
            if r.status_code == 404:
                return None          # expired on the relay: nothing to retry
        except Exception:
            pass
        if k + 1 < tries:
            time.sleep(min(60, 5 * (k + 1)))
    return None


def _big_later(m: dict, gen):
    """A long message (an uploaded video's job is one) couldn't be fetched — usually the relay saying "too many
    requests" to the office connection. Keep trying for about 20 minutes instead of losing the job."""
    key = "big:" + str(m.get("id") or "")[:12]
    _note(key, "A teammate's job arrived but the relay was busy — fetching it again…", {"tool": "", "fromName": ""})
    msg = _fetch_big((m.get("attachment") or {}).get("url", ""), tries=25)
    with _lock:
        STATE["seen"][:] = [x for x in STATE["seen"] if x["id"] != key]
    if not _alive(gen):
        return
    if isinstance(msg, dict):
        _handle(msg, float(m.get("time") or time.time()))
    else:
        _note(key, "A teammate's job couldn't be fetched from the relay — ask them to run it again.", {})


# ---------------------------------------------------------------- threads
def _start():
    gen = _gen["n"]
    _started_at["t"] = time.time()
    threading.Thread(target=_listen, args=(gen,), daemon=True).start()
    threading.Thread(target=_hello_loop, args=(gen,), daemon=True).start()


def _alive(gen) -> bool:
    return gen == _gen["n"] and CFG.get("enabled")


def _hello(gen):
    if API.get("only"):
        return            # a cloud machine runs one job and isn't a laptop teammates can pick
    h = API["health"]() if API.get("health") else {}
    _post(CFG["channel"], {"t": "worker", "id": CFG["id"], "name": CFG["name"], "at": time.time(), **h,
                           "running": STATE["running"], "running_n": len(RUNS), "slots": int(API.get("parallel") or 1), "served": STATE["served"], "queue": _queue_len(),
                           "primary": bool(CFG.get("primary")), "primary_at": CFG.get("primary_at") or 0}, tries=2)


def _hello_now():
    threading.Thread(target=_hello, args=(_gen["n"],), daemon=True).start()


def _hello_loop(gen):
    while _alive(gen):
        _hello(gen)
        _maybe_claim()        # picks up anything missed while busy or offline
        for _ in range(40):
            if not _alive(gen):
                return
            time.sleep(1)


def _listen(gen):
    # catch jobs posted before this laptop came online: the Studio device keeps a 3-hour queue
    since = "3h" if CFG.get("primary") else "30m" if API.get("only") else "10m"
    while _alive(gen):
        try:
            with requests.get(f"{RELAY}/{CFG['channel']}/json?since={since}", stream=True, timeout=(10, 120)) as r:
                STATE["connected"] = r.ok
                for line in r.iter_lines(chunk_size=None):
                    if not _alive(gen):
                        return
                    if not line:
                        continue
                    m = json.loads(line)
                    if m.get("event") != "message":
                        continue
                    since = m.get("id") or since
                    msg = _payload(m)
                    if msg is None and (m.get("attachment") or {}).get("url"):
                        threading.Thread(target=_big_later, args=(m, gen), daemon=True).start()
                        continue
                    if isinstance(msg, dict):
                        _handle(msg, float(m.get("time") or time.time()))
        except Exception as e:
            STATE["connected"] = False
            STATE["last_error"] = relay_why(e)
            time.sleep(5)


def relay_why(e: Exception) -> str:
    """Why the team relay can't be reached, in plain words (requests hides the real cause deep inside its error)."""
    chain, x = [], e
    while x is not None and len(chain) < 8:
        chain.append(x)
        x = x.__cause__ or x.__context__ or next((a for a in getattr(x, "args", ()) if isinstance(a, BaseException)), None)
        r = getattr(chain[-1], "reason", None)
        if isinstance(r, BaseException) and r not in chain:
            x = r
    names = " ".join(type(c).__name__ for c in chain)
    text = " ".join(str(c) for c in chain)
    host = RELAY.split("//")[-1].split("/")[0]
    if "SSL" in names or "CERTIFICATE" in text.upper():
        return (f"{host}: the secure connection was refused (certificate check failed). A VPN, antivirus or company proxy "
                "is intercepting HTTPS on this computer — allow " + host + " in it, or turn it off and press Fix now.")
    if "NameResolution" in names or "gaierror" in names or "nodename nor servname" in text or "Name or service not known" in text:
        return f"{host}: can't look the name up — this computer has no internet right now, or its DNS / network blocks it."
    if "ConnectTimeout" in names or "timed out" in text.lower():
        return f"{host}: no answer — a firewall, VPN or the office network is blocking it, or it is down for a moment."
    if "Refused" in names or "refused" in text.lower():
        return f"{host}: the connection was refused — a firewall or VPN on this computer is blocking it."
    if "ProxyError" in names:
        return f"{host}: this computer's proxy setting won't pass it through — check System Settings → Network → Proxies."
    return f"{host}: " + (str(chain[-1]) or type(chain[-1]).__name__)[:200]


def _window(j: dict) -> float:
    return DIRECT_WINDOW if j.get("to") == CFG["id"] else ANY_WINDOW


def _queue_len() -> int:
    """Jobs sent to this device by name that are still waiting for it."""
    now = time.time()
    with _lock:
        return sum(1 for jid, j in _seen_jobs.items() if j.get("to") == CFG["id"] and jid not in _claims and jid not in _mine
                   and jid not in _cancelled and j["_t"] > now - DIRECT_WINDOW)


def _handle(msg: dict, at: float):
    t = msg.get("t")
    if t == "worker" and msg.get("id") and msg["id"] != CFG["id"] and msg.get("primary") and CFG.get("primary"):
        # another device became the team's Studio device after this one: hand the role over
        if float(msg.get("primary_at") or 0) > float(CFG.get("primary_at") or 0):
            CFG["primary"] = False
            _save()
            print(f"  {msg.get('name') or 'Another laptop'} is now the team's Studio device — this laptop still takes “any free laptop” jobs.", flush=True)
        return
    if t == "revoke" and msg.get("gid"):
        key = _team_key()
        if key and hmac.compare_digest(str(msg.get("sig") or ""), _mac(key, "revoke:" + str(msg["gid"]))):
            rv = CFG.setdefault("revoked", [])
            if msg["gid"] not in rv:
                rv.append(str(msg["gid"])[:40])
                del rv[:-500]
                _save()
        return
    if t == "job" and API.get("only") and msg.get("id") != API["only"]:
        return            # a cloud machine only takes the job it was started for
    if t == "job" and msg.get("tool") in TOOLS and msg.get("id") and JOB_CH_RE.match(str(msg.get("ch") or "")):
        if msg.get("to") not in ("any", CFG["id"]):
            if msg.get("toName") and msg.get("toName") == CFG.get("name"):
                msg = {**msg, "to": CFG["id"]}   # sent to this computer's name under an older id (e.g. after a reinstall)
            else:
                if at > time.time() - DIRECT_WINDOW:
                    _note(msg["id"], f"Sent to another computer ({msg.get('toName') or str(msg.get('to'))[:8]})", msg)
                return
        if msg["id"] in _mine or msg["id"] in _claims:
            return            # sent again by the dashboard while waiting: already handled
        why = check_job(msg)
        if why:
            _note(msg["id"], "Refused: " + why, msg)
            with _lock:
                _cancelled.add(msg["id"])
            if msg.get("to") == CFG["id"] and at > time.time() - DIRECT_WINDOW:   # tell the sender, once, why it won't run here
                threading.Thread(target=_refuse, args=(msg["ch"], why), daemon=True).start()
            return
        fresh = at > time.time() - _window(msg)
        with _lock:
            known = msg["id"] in _seen_jobs
            old = _seen_jobs.get(msg["id"]) or {}
            _seen_jobs[msg["id"]] = {**old, **msg, "_t": max(at, old.get("_t", 0))}
        if fresh and not known:
            _note(msg["id"], "Waiting for this computer" if msg.get("to") == CFG["id"] else "Waiting for any free computer", msg)
        if fresh:
            _maybe_claim()
    elif t == "claim" and msg.get("id"):
        with _lock:
            first = msg["id"] not in _claims
            if first:
                _claims[msg["id"]] = msg.get("worker")
            lost = _pending["id"] == msg["id"] and _claims[msg["id"]] != CFG["id"]
            if _pending["id"] == msg["id"]:
                _pending["id"] = None
        if lost:              # another laptop got there first — try the next waiting job
            threading.Thread(target=_maybe_claim, daemon=True).start()
        # the first claim in the channel's order wins; start only jobs claimed while this laptop is listening now
        if first and msg.get("worker") == CFG["id"] and at >= _started_at["t"] - 5 and msg["id"] not in _mine:
            job = _seen_jobs.get(msg["id"])
            if job and msg["id"] in _cancelled:
                _mine.add(msg["id"])
                _post(job["ch"], {"t": "st", "worker": CFG["name"], "st": {"status": "cancelled", "error": "Stopped by you", "log": [], "log_total": 0}})
                _post(job["ch"], {"t": "end", "status": "cancelled"})
            elif job:
                _mine.add(msg["id"])
                threading.Thread(target=_run, args=(job,), daemon=True).start()
    elif t == "review" and msg.get("id"):          # Editing Studio's "Your check" answer, from whoever sent the job
        if (_seen_jobs.get(msg["id"]) or {}).get("from") not in (None, msg.get("from")):
            return
        run = RUNS.get(msg["id"])
        if run:
            job = (API.get("jobs") or {}).get(run.get("job"))
            if job and API.get("review"):
                API["review"](job, msg.get("answer") if isinstance(msg.get("answer"), dict) else {"action": "render"})
    elif t == "cancel" and msg.get("id") and (_seen_jobs.get(msg["id"]) or {}).get("from") not in (None, msg.get("from")):
        return                    # only whoever sent a job can stop it
    elif t == "cancel" and msg.get("id") and msg["id"] not in RUNS:
        _cancelled.add(msg["id"])
    elif t == "cancel" and msg.get("id"):
        jid = RUNS[msg["id"]].get("job")
        job = (API.get("jobs") or {}).get(jid)
        if job:
            API["cancel_job"](job)


def inject(msg: dict, at) -> dict:
    """A job this computer's dashboard saw on the team channel (a backup for the relay stream). Checked like any other."""
    if not CFG.get("enabled") or not isinstance(msg, dict) or msg.get("t") not in ("job", "claim", "cancel", "review"):
        return {"ok": False}
    try:
        at = float(at or time.time())
    except (TypeError, ValueError):
        at = time.time()
    _handle(msg, min(at, time.time()))
    with _lock:
        x = next((x for x in STATE["seen"] if x["id"] == msg.get("id")), None)
    return {"ok": True, "outcome": x and x["outcome"]}


def _refuse(ch: str, why: str):
    _post(ch, {"t": "st", "worker": CFG["name"], "st": {"status": "error", "error": why, "log": [], "log_total": 0}})
    _post(ch, {"t": "end", "status": "error"})


def _maybe_claim():
    """Claim the oldest waiting job if this laptop is free."""
    h = API["health"]() if API.get("health") else {}
    if len(RUNS) >= int(API.get("parallel") or 1) or h.get("busy"):
        return
    with _lock:
        if _pending["id"] and time.time() - _pending["t"] < 20:
            return            # one claim at a time; its echo decides what happens next
        waiting = sorted((j for jid, j in _seen_jobs.items() if jid not in _claims and jid not in _mine and jid not in _cancelled
                          and j["_t"] > time.time() - _window(j) and _can_do(j, h)), key=lambda j: (j.get("to") != CFG["id"], j["_t"]))
        cant = [j for jid, j in _seen_jobs.items() if j.get("to") == CFG["id"] and jid not in _claims and jid not in _mine
                and jid not in _cancelled and j["_t"] > time.time() - DIRECT_WINDOW and not _can_do(j, h) and not j.get("_told")]
        for j in cant:
            j["_told"] = True
    for j in cant:
        why = _cant_why(j, h)
        _note(j["id"], "Can't run here: " + why, j)
        threading.Thread(target=_post, args=(j["ch"], {"t": "note", "text": f"{CFG['name']} got your job but can't run it yet: {why}"}, 4),
                         daemon=True).start()
    if waiting:
        j = waiting[0]
        with _lock:
            _pending.update(id=j["id"], t=time.time())
        _post(CFG["channel"], {"t": "claim", "id": j["id"], "worker": CFG["id"], "name": CFG["name"], "at": time.time()}, tries=3)


def _wants_heygen(j: dict) -> bool:
    b = j.get("body") or {}
    return b.get("engine") in ("heygen", "flow") and (j["tool"] == "thumbnail" or int(b.get("clips") or b.get("flow_clips") or 0) > 0)


def _cant_why(j: dict, h: dict) -> str:
    if _picked(j) and not (h.get("providers") or {}).get(_picked(j)):
        return {"codex": "GPT (Codex)", "claude": "Claude Code", "antigravity": "Antigravity"}.get(_picked(j), _picked(j)) + " — the AI picked for this run — isn't set up on it." 
    if _wants_heygen(j) and not (h.get("heygen") or {}).get("ok"):
        return (h.get("heygen") or {}).get("why") or "HeyGen isn't set up on it (the team's HeyGen key, Node.js)."
    if j["tool"] == "compress":
        return "FFmpeg isn't installed on it."
    if j["tool"] == "captions":
        st = (j.get("body") or {}).get("settings") or {}
        if not (h.get("providers") or {}).get("claude"):
            return "Claude Code isn't signed in on it."
        return "the on-device speech model isn't ready on it." if (st.get("engine") if isinstance(st, dict) else "") == "claude" \
            else "Captik isn't set up in its Claude Code."
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "edit":
        return "the video editor (Claude Code + Node 22 + FFmpeg) isn't ready on it."
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "sbads":
        return (h.get("sbads") or {}).get("why") or "SB Ads (Claude Code + Node 22 + FFmpeg + the speech model) isn't ready on it."
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "skill":
        return "Claude Code isn't signed in on it."
    return f"{(j.get('body') or {}).get('provider') or 'claude'} isn't signed in on it."


def _picked(j: dict) -> str:
    """The AI the sender picked for this run (only that one may do it)."""
    b = j.get("body") or {}
    return str(b.get("provider") or "claude") if j["tool"] not in ("compress",) else ""


def _can_do(j: dict, h: dict) -> bool:
    if _picked(j) and not (h.get("providers") or {}).get(_picked(j)):   # this laptop doesn't have the picked AI: never another
        return False
    if _wants_heygen(j) and not (h.get("heygen") or {}).get("ok"):   # HeyGen pictures / clips: the team key must be here
        return False
    if j["tool"] == "compress":
        return bool(h.get("ffmpeg"))
    if j["tool"] == "captions":   # needs Claude Code, plus Captik or the on-device speech model
        st = (j.get("body") or {}).get("settings") or {}
        engine = "claude" if API.get("only") else st.get("engine", "captik") if isinstance(st, dict) else "captik"
        return bool((h.get("providers") or {}).get("claude") and (h.get("asr") if engine == "claude" else h.get("captic")))
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "edit":   # video edits: Claude Code + Node 22 + FFmpeg
        return bool((h.get("edit") or {}).get("ok"))
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "sbads":  # SB Ads: Claude Code + Node 22 + FFmpeg + speech model
        return bool((h.get("sbads") or {}).get("ok"))
    if j["tool"] == "broll" and (j.get("body") or {}).get("engine") == "skill":  # any other skill shown as a B-roll option
        return bool((h.get("providers") or {}).get("claude"))
    prov = (j.get("body") or {}).get("provider") or "claude"
    return bool((h.get("providers") or {}).get(prov))


def _run(req: dict):
    ch, rid = req["ch"], req["id"]
    RUNS[rid] = {"req": rid, "job": None, "tool": req["tool"], "from": req.get("fromName", "")}
    STATE["running"] = next(iter(RUNS.values()))
    _note(rid, "Running here", req)
    _hello_now()   # teammates see "busy" at once, not at the next 40-second hello
    print(f"  Studio job from {req.get('fromName') or 'a teammate'}: {req['tool']} ({rid})", flush=True)
    try:
        why = check_job(req, count=True)   # checked again now (and a guest's run is counted)
        if why:
            _refuse(ch, why)
            return
        body = dict(req.get("body") or {})
        body.pop("local", None)   # only this laptop's own browser can hand over files on disk
        if API.get("only") and req["tool"] == "captions" and isinstance(body.get("settings"), dict):
            body["settings"] = {**body["settings"], "engine": "claude"}   # the cloud transcribes with the speech model
        if req.get("grant"):
            body["account_strict"] = True
        body["_team"] = True   # a teammate's run: its account must be on this device (never this device's own login instead)
        if req["tool"] == "debug":
            if req.get("grant"):
                _refuse(ch, "Guests can't use the debugger.")
                return
            body["mode"] = "analyze"   # a teammate's error is only analyzed here: fixes run on their own computer
        code, payload = API["start_tool"]("/run/" + req["tool"], body)
        if code != 202:
            _post(ch, {"t": "st", "worker": CFG["name"], "st": {"status": "error", "error": payload.get("error", "Couldn't start"), "log": [], "log_total": 0}})
            _post(ch, {"t": "end", "status": "error"})
            return
        jid = payload["job"]
        RUNS[rid]["job"] = jid
        threading.Thread(target=_after, daemon=True).start()   # a free slot left: take the next waiting job too
        with _lock:
            for x in STATE["seen"]:
                if x["id"] == rid:
                    x["job"] = jid   # this computer's own copy of the job: its dashboard can open the result here too
        job = API["jobs"][jid]
        k = e = 0
        sent_files: set = set()
        last_post, last_sig = 0.0, None
        while True:
            view = API["job_view"](job, k, e)
            for fid, path in list(API["files"](jid).items()):
                if fid in sent_files or req["tool"] == "compress":   # videos stay on the laptop + Drive, never the relay
                    continue
                sent_files.add(fid)
                size = Path(path).stat().st_size if Path(path).exists() else 0
                if 0 < size <= ATTACH_MAX:
                    url = _put_file(ch, path, {"t": "file", "id": fid, "name": Path(path).name})
                    _post(ch, {"t": "file", "id": fid, "url": url, "name": Path(path).name}) if url else None
                elif size and API.get("blob"):            # the cloud has no disk to keep it on: a git blob of the repo
                    sha = API["blob"](path)
                    _post(ch, {"t": "file", "id": fid, "name": Path(path).name, "bytes": size, **({"blob": sha} if sha else {"big": True})})
                else:
                    _post(ch, {"t": "file", "id": fid, "big": True, "name": Path(path).name, "bytes": size})
            # ntfy.sh allows each internet connection a short burst, then about one message every 5 s — shared by
            # everyone in the office. So: send progress only when something changed, at most every ST_GAP seconds,
            # plus a heartbeat every ST_BEAT seconds so the dashboard knows this laptop is still alive.
            finished = view["status"] in ("done", "error", "cancelled") and (req["tool"] == "compress" or set(API["files"](jid)) <= sent_files)
            sig = (view["status"], view.get("step"), view["log_total"], view.get("events_total", 0))
            now = time.time()
            if not finished and ((sig != last_sig and now - last_post >= ST_GAP) or now - last_post >= ST_BEAT):
                if _post(ch, {"t": "st", "worker": CFG["name"], "st": view}):
                    k, e = view["log_total"], view.get("events_total", 0)
                    last_post, last_sig = now, sig
            if finished:
                _note(rid, {"done": "Done — sent back", "error": "Failed: " + str(view.get("error") or "")[:140], "cancelled": "Stopped by the sender"}.get(view["status"], view["status"]))
                _post(ch, {"t": "st", "worker": CFG["name"], "st": API["job_view"](job, 0, 0)})   # the whole log, once
                _post(ch, {"t": "end", "status": view["status"]})
                break
            time.sleep(2)
        STATE["served"] += 1
    except Exception as ex:
        _post(ch, {"t": "st", "worker": CFG["name"], "st": {"status": "error", "error": str(ex)[:300], "log": [], "log_total": 0}})
        _post(ch, {"t": "end", "status": "error"})
    finally:
        RUNS.pop(rid, None)
        STATE["running"] = next(iter(RUNS.values()), None)
        _hello_now()
        threading.Thread(target=_after, daemon=True).start()


def _after():
    time.sleep(3)
    _maybe_claim()
