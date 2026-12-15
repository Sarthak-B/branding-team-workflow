"""Live progress for cloud runs.

GitHub doesn't stream a job's log while it runs, so the agent publishes small JSON events to a
one-off ntfy.sh topic chosen by the dashboard (a random, unguessable name passed as the
`progress_channel` input). The dashboard listens to that topic and shows steps, analysis and the
final headlines live. Best effort: if the relay is slow or down, the run itself is unaffected.

Events: {"t":"step","i":3} · {"t":"log","lines":[...]} · {"t":"done",...} · {"t":"error","msg":"..."}
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time

import requests

RELAY = os.environ.get("STUDIO_RELAY", "https://ntfy.sh")
VALID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class Relay:
    def __init__(self, channel: str | None):
        self.channel = channel if channel and VALID.match(channel) else None
        self.q: queue.Queue = queue.Queue()
        self.lines: list[str] = []
        self.lock = threading.Lock()
        self.last_flush = 0.0
        self._prog_sent: dict = {}
        if self.channel:
            threading.Thread(target=self._sender, daemon=True).start()

    @property
    def on(self) -> bool:
        return bool(self.channel)

    def _post(self, event: dict):
        body = json.dumps(event, ensure_ascii=False)
        if len(body.encode()) > 3800:  # ntfy turns long messages into attachments
            body = json.dumps({**event, **({"lines": [l[:200] for l in event.get("lines", [])][:12]} if "lines" in event else {})}, ensure_ascii=False)[:3800]
        # ntfy.sh allows a short burst, then about one message per 5 s per machine. Live progress ticks are
        # throwaway (the next one replaces them); everything else is retried until it gets through.
        droppable = self._droppable(event)
        for attempt in range(2 if droppable else 14):
            try:
                r = requests.post(f"{RELAY}/{self.channel}", data=body.encode(), timeout=8,
                                  headers={"Firebase": "no"})
                if r.status_code < 500 and r.status_code != 429:
                    return
                if r.status_code == 429 and droppable:
                    return
            except requests.RequestException:
                pass
            time.sleep(6 if attempt else 2)

    TICKS = ("prog", "render", "encode")   # live progress: the next tick replaces this one

    def _droppable(self, ev) -> bool:
        return isinstance(ev, dict) and ev.get("k") in self.TICKS and (ev.get("pct") or 0) < 100

    def _sender(self):
        while True:
            ev = self.q.get()
            if self._droppable(ev) and not self.q.empty():   # something newer is waiting — skip the stale tick
                self.q.task_done()
                continue
            if ev is None:
                self.q.task_done()
                return
            if isinstance(ev, tuple) and ev[0] == "file":
                self._put_file(ev[1], ev[2])
            else:
                self._post(ev)
            self.q.task_done()

    def _put_file(self, path: str, meta: dict):
        from pathlib import Path as _P
        for _ in range(3):
            try:
                r = requests.put(f"{RELAY}/{self.channel}", data=_P(path).read_bytes(), timeout=30,
                                 headers={"Filename": _P(path).name, "Message": json.dumps(meta), "Firebase": "no"})
                if r.status_code < 500 and r.status_code != 429:
                    return
            except requests.RequestException:
                pass
            time.sleep(2)

    def _send(self, ev: dict):
        if self.on:
            self.q.put(ev)

    def flush_lines(self):
        with self.lock:
            lines, self.lines = self.lines, []
            self.last_flush = time.time()
        if lines:
            self._send({"t": "log", "lines": lines})

    # ---- API used by the pipeline
    def log(self, msg: str, public: bool = True):
        """public=False keeps the line out of the GitHub log (which is public for this repo) and sends it
        only to the dashboard's private channel — used for file names and links."""
        if public:
            print(msg, flush=True)
        if not self.on:
            return
        with self.lock:
            self.lines.append(str(msg)[:300])
            due = time.time() - self.last_flush > 2.5 or len(self.lines) >= 8
        if due:
            self.flush_lines()

    PROG_EVERY = 10.0   # seconds between live-progress ticks from one machine (keeps under ntfy's rate limit)

    def event(self, ev: dict):
        """Any small JSON event. Live progress ("prog") is thinned to one tick per 10 s per part, except phase changes."""
        if not self.on:
            return
        if ev.get("k") in self.TICKS:
            key = (ev.get("k"), ev.get("i"), ev.get("p"))
            last = self._prog_sent.get(key)
            now = time.time()
            if last and now - last[0] < self.PROG_EVERY and last[1] == ev.get("phase") and ev.get("pct", 0) < 100:
                return
            self._prog_sent[key] = (now, ev.get("phase"))
            self._send(ev)
            return
        self.flush_lines()
        self._send(ev)

    def step(self, i: int):
        self.flush_lines()
        self._send({"t": "step", "i": i})

    def image(self, path, meta: dict):
        """Publish a preview image as a relay attachment (kept ~3 hours by ntfy.sh at an unguessable URL)."""
        if not self.on:
            return
        self.flush_lines()
        self.q.put(("file", str(path), meta))

    def done(self, **data):
        self.flush_lines()
        self._send({"t": "done", **data})

    def error(self, msg: str):
        self.flush_lines()
        self._send({"t": "error", "msg": str(msg)[:400]})

    def close(self, wait: float = 150):
        """Let queued events go out before the process exits."""
        if not self.on:
            return
        self.flush_lines()
        self.q.put(None)
        end = time.time() + wait
        while self.q.unfinished_tasks and time.time() < end:
            time.sleep(0.2)
