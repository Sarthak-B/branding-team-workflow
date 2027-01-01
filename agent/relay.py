"""
The team relay: live progress, team jobs, the Studio device, "Your check" answers.

Firebase Realtime Database (the team's own project, set in Admin → Run places → Team relay) — every message is a child
of /r/<topic> (pushed with a server timestamp, so keys are in time order), long messages and files are kept under
/a/<topic>/<id>/<n> as base64 chunks. A topic is a random, unguessable name; the database rules let anyone read or write
a topic they know the name of, and nobody list them.

Everything here hands out messages in the same shape the rest of the code already reads:
    {"id", "time", "event": "message", "topic", "message", "attachment": {"name", "size", "url"}}
so worker.py, progress.py and the cloud jobs don't care which relay carries them. A plain ntfy server still works when
the relay address isn't a Firebase database (kept for old setups only).

A channel can carry its relay: "fb~<database host>~<topic>" (used for cloud jobs, which only get a channel name).
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import uuid

import requests

PUSH = "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
CHUNK = 3 * 1024 * 1024
KEEP_H = 24          # messages older than this are cleared now and then


def base() -> str:
    return os.environ.get("STUDIO_RELAY", "https://ntfy.sh").rstrip("/")


def is_fb(url: str) -> bool:
    host = re.sub(r"^https://", "", str(url or "")).split("/")[0]
    return host.endswith(".firebaseio.com") or host.endswith(".firebasedatabase.app")


def split(ch: str) -> tuple[str, str]:
    """(relay base, topic) for a channel that may carry its relay ("fb~host~topic")."""
    ch = str(ch or "")
    if ch.startswith("fb~") and ch.count("~") >= 2:
        _, host, topic = ch.split("~", 2)
        return f"https://{host}", topic
    return base(), ch


def tag(topic: str, relay: str | None = None) -> str:
    relay = relay or base()
    return f"fb~{re.sub(r'^https://', '', relay)}~{topic}" if is_fb(relay) else topic


def prefix(ms: int) -> str:
    """The first 8 characters of a Firebase push id made at time ms — keys sort by time."""
    out = ""
    for _ in range(8):
        out = PUSH[ms % 64] + out
        ms //= 64
    return out


def _since_ms(since) -> int | None:
    if since in (None, "", "all"):
        return 0
    s = str(since)
    m = re.fullmatch(r"(\d+)([smhd])", s)
    if m:
        return int(time.time() * 1000) - int(m.group(1)) * {"s": 1000, "m": 60000, "h": 3600000, "d": 86400000}[m.group(2)]
    if re.fullmatch(r"\d{9,11}", s):
        return int(s) * 1000
    return None      # a message id


def _cleanup(rb: str, topic: str):
    """Now and then: clear the topic's messages (and their files) older than KEEP_H hours."""
    if random.random() > 1 / 40:
        return
    try:
        old = prefix(int(time.time() * 1000) - KEEP_H * 3600000)
        for node in ("r", "a"):
            r = requests.get(f"{rb}/{node}/{topic}.json", params={"shallow": "true"}, timeout=15)   # keys only, never the files
            keys = [k for k in ((r.json() or {}).keys() if r.ok and isinstance(r.json(), dict) else []) if k < old][:300]
            if keys:
                requests.patch(f"{rb}/{node}/{topic}.json", data=json.dumps({k: None for k in keys}), timeout=15)
    except Exception:
        pass


class _Resp:
    def __init__(self, status: int, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data or {}, headers or {}

    def json(self):
        return self._data


def post(ch: str, text: str | bytes, timeout: int = 10):
    """Send one message. Returns a response with .status_code (like requests)."""
    rb, topic = split(ch)
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    if not is_fb(rb):
        return requests.post(f"{rb}/{topic}", data=text.encode(), timeout=timeout, headers={"Firebase": "no"})
    if len(text.encode()) > 60000:      # long: as an attachment
        return put(ch, text.encode(), "message.json", json.dumps({"t": "big"}), timeout=timeout)
    r = requests.post(f"{rb}/r/{topic}.json", data=json.dumps({"m": text, "t": {".sv": "timestamp"}}), timeout=timeout)
    if r.ok:
        _cleanup(rb, topic)
    return r


def put(ch: str, data: bytes, filename: str, message: str = "", timeout: int = 60):
    """Send a file (or a long message) with a short message next to it. Returns a response whose .json() has
    {"attachment": {"url"}} like ntfy's."""
    rb, topic = split(ch)
    if not is_fb(rb):
        return requests.put(f"{rb}/{topic}", data=data, timeout=timeout,
                            headers={"Filename": filename, "Message": message or filename, "Firebase": "no"})
    aid = prefix(int(time.time() * 1000)) + uuid.uuid4().hex[:12]
    b64 = base64.b64encode(data).decode()
    parts = [b64[i:i + CHUNK] for i in range(0, len(b64), CHUNK)] or [""]
    for i, part in enumerate(parts):
        r = requests.put(f"{rb}/a/{topic}/{aid}/{i}.json", data=json.dumps(part), timeout=timeout)
        if not r.ok:
            return r
    att = {"id": aid, "n": len(parts), "name": filename, "size": len(data)}
    r = requests.post(f"{rb}/r/{topic}.json", data=json.dumps({"m": message or "", "a": att, "t": {".sv": "timestamp"}}), timeout=timeout)
    url = f"fbatt:{tag(topic, rb)}:{aid}:{len(parts)}"
    return _Resp(r.status_code, {"attachment": {"url": url, "name": filename, "size": len(data)}})


def fetch(url: str, timeout: int = 60) -> bytes:
    """The bytes of an attachment (a relay file link, or any https link)."""
    if url.startswith("fbatt:"):
        ch, aid, n = url[6:].rsplit(":", 2)
        rb, topic = split(ch)
        out = []
        for i in range(int(n)):
            r = requests.get(f"{rb}/a/{topic}/{aid}/{i}.json", timeout=timeout)
            r.raise_for_status()
            out.append(r.json() or "")
        return base64.b64decode("".join(out))
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.content


def _msg(topic: str, rb: str, key: str, v: dict) -> dict:
    m = {"id": key, "time": int((v.get("t") or time.time() * 1000) / 1000), "event": "message", "topic": topic, "message": v.get("m", "")}
    a = v.get("a")
    if isinstance(a, dict) and a.get("id"):
        m["attachment"] = {"name": a.get("name", ""), "size": a.get("size", 0), "url": f"fbatt:{tag(topic, rb)}:{a['id']}:{a.get('n', 1)}"}
    return m


def _lines(r):
    """The stream's lines as soon as their bytes arrive. requests' iter_lines waits for a whole chunk — or, when a server
    streams without chunked encoding, for the connection to end — so a listener could sit forever on a job that came."""
    raw, buf = r.raw, b""
    read = getattr(raw, "read1", None)
    while True:
        try:
            data = read(65536, decode_content=True) if read else raw.read(1, decode_content=True)
        except TypeError:
            data = raw.read(1)
        if not data:
            if buf:
                yield buf.decode("utf-8", "replace")
            return
        buf += data
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            yield line.rstrip(b"\r").decode("utf-8", "replace")


def listen(ch: str, since=None, timeout=(10, 120)):
    """Messages as they arrive (a generator of dicts in the shape above). Ends when the connection drops — the caller
    reconnects with since=<the last id>."""
    rb, topic = split(ch)
    if not is_fb(rb):
        q = f"?since={since}" if since not in (None, "") else ""
        with requests.get(f"{rb}/{topic}/json{q}", stream=True, timeout=timeout) as r:
            r.raise_for_status()
            for line in r.iter_lines(chunk_size=None):
                if line:
                    yield json.loads(line)
        return
    ms = _since_ms(since)
    params = {"orderBy": '"$key"'}
    after = None
    if ms is None:
        params["startAt"], after = f'"{since}"', str(since)
    elif ms:
        params["startAt"] = f'"{prefix(ms)}"'
    else:
        if since in (None, ""):
            params["startAt"] = f'"{prefix(int(time.time() * 1000) - 2000)}"'
        # "all": no startAt at all — Firebase answers 400 to an empty one
    seen = set()
    with requests.get(f"{rb}/r/{topic}.json", params=params, headers={"Accept": "text/event-stream", "Accept-Encoding": "identity"}, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        ev = None
        for raw in _lines(r):
            if raw is None:
                continue
            if raw.startswith("event:"):
                ev = raw[6:].strip()
                continue
            if not raw.startswith("data:") or ev not in ("put", "patch"):
                if ev in ("cancel", "auth_revoked"):
                    raise requests.ConnectionError("the relay closed the stream")
                continue
            try:
                d = json.loads(raw[5:].strip())
            except ValueError:
                continue
            path, data = d.get("path", "/"), d.get("data")
            if path == "/":
                items = sorted((data or {}).items()) if isinstance(data, dict) else []
            elif path.count("/") == 1:
                items = [(path[1:], data)]
            else:
                continue
            for key, v in items:
                if not isinstance(v, dict) or key in seen or key == after:
                    continue
                seen.add(key)
                yield _msg(topic, rb, key, v)
