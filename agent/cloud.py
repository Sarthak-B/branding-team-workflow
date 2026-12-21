"""Cloud run — one job of the dashboard, run on a GitHub Actions machine with the same runner code.

The dashboard posts the job on the team's relay channel addressed to "cloud-<job id>" (exactly like a job for the
Studio device) and starts the `cloud-run` workflow with that id. This module turns the Actions machine into a
short-lived Studio device: it signs the CLIs in from the repository secrets, listens on the team channel, runs that
one job, streams progress and results back through the relay, and exits.

Secrets (set from Admin settings → Cloud):
  STUDIO_CHANNEL   the team's relay channel (ffst…)
  STUDIO_GH_KEY    the team's GitHub key (its hash is the team key that signs every job)
  STUDIO_AI        JSON list of AI accounts [{id, kind: claude|gpt, name, secret}] (subscription logins)
  GDRIVE_OAUTH_JSON / GDRIVE_SA_JSON, STUDIO_HOME (optional: the team Drive and its output folder)
Results bigger than the relay's attachment limit go back as a git blob of this repository (GITHUB_TOKEN).
"""
from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
from pathlib import Path

import requests

from . import worker

JOB = os.environ.get("CLOUD_JOB", "")
WAIT_FOR_JOB = int(os.environ.get("CLOUD_WAIT", "900"))        # the job message should already be there; give it 15 min
MAX_RUN = int(os.environ.get("CLOUD_MAX", str(5 * 3600)))       # GitHub stops a job at 6 h
REPO = os.environ.get("GITHUB_REPOSITORY", "")
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "")


def _log(msg: str):
    print(f"[cloud] {msg}", flush=True)       # public run page: never print job contents


def put_blob(path: str) -> str:
    """A result too big for the relay → a git blob in this repo (the dashboard downloads it by its sha)."""
    if not (REPO and GH_TOKEN):
        return ""
    data = base64.b64encode(Path(path).read_bytes()).decode()
    for k in range(4):
        try:
            r = requests.post(f"{os.environ.get('GITHUB_API_URL', 'https://api.github.com').rstrip('/')}/repos/{REPO}/git/blobs", timeout=300,
                              headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"},
                              json={"content": data, "encoding": "base64"})
            if r.status_code < 300:
                return r.json().get("sha", "")
        except requests.RequestException:
            pass
        time.sleep(5 * (k + 1))
    return ""


def setup() -> str:
    """Sign in, connect Drive, configure the worker. Returns '' or why the cloud can't run jobs."""
    home = worker.HOME
    home.mkdir(parents=True, exist_ok=True)
    ch, key = os.environ.get("STUDIO_CHANNEL", "").strip(), os.environ.get("STUDIO_GH_KEY", "").strip()
    from agent import relay as _relay
    rb, ch = _relay.split(ch)          # "fb~<database>~<topic>": the team's Firebase relay
    worker._use_relay(rb)
    if not worker.CH_RE.match(ch):
        return "The cloud isn't set up yet (team channel missing) — the admin finishes Admin settings → Cloud."
    if key:
        (home / "github.key").write_text(key)
        os.chmod(home / "github.key", 0o600)
    try:
        accts = json.loads(os.environ.get("STUDIO_AI") or "[]")
    except ValueError:
        accts = []
    from . import ai_accounts
    n = ai_accounts.set_all(accts if isinstance(accts, list) else [])
    _log(f"{n} AI account(s) ready")
    cj = Path.home() / ".claude.json"           # headless: skip Claude Code's first-run screens
    if not cj.exists():
        cj.write_text(json.dumps({"hasCompletedOnboarding": True}))
    if os.environ.get("STUDIO_HOME"):
        (home / "team.json").write_text(json.dumps({"home": os.environ["STUDIO_HOME"].strip()}))
    worker.CFG.update(enabled=True, channel=ch, name="Cloud", id="cloud-" + JOB, primary=False, primary_at=0.0, cloud=True)
    return ""


def main():
    if not JOB or not JOB.startswith("w"):
        _log("no job id")
        sys.exit(2)
    why = setup()
    from . import local_server as ls, review
    ls._extend_path()
    ls.TOKEN = ls.token()
    ls.load_drive_secret()
    ls.usage.use_file(worker.HOME / "usage.json")
    if why:
        _log(why)
        # tell the dashboard instead of leaving it waiting
        from agent import relay as _relay
        rb, ch = _relay.split(os.environ.get("STUDIO_CHANNEL", ""))
        worker._use_relay(rb)
        if worker.CH_RE.match(ch):
            worker._post(ch, {"t": "cloudfail", "id": JOB, "why": why}, tries=3)
        sys.exit(1)
    worker.API.update(start_tool=ls.start_tool, job_view=ls.job_view, cancel_job=ls.cancel_job,
                      review=lambda job, ans: review.answer(job["id"], ans), jobs=ls.JOBS, health=ls.worker_health,
                      files=lambda jid: (ls.JOBS.get(jid) or {}).get("files", {}), blob=put_blob, only=JOB)
    worker._start()
    _log("listening for the job")
    t0 = time.time()
    told = ""
    while True:
        time.sleep(3)
        seen = "; ".join(str(x.get("outcome")) for x in worker.STATE["seen"][-3:])
        if seen != told:
            told = seen
            _log("status: " + (seen or "waiting") + ("" if worker.STATE["connected"] else " (relay not connected)"))
        started = JOB in worker._mine
        if not started and time.time() - t0 > WAIT_FOR_JOB:
            _log("the job never arrived (cancelled, or sent elsewhere)")
            worker._post(worker.CFG["channel"], {"t": "cloudfail", "id": JOB, "why": "The job didn't reach the cloud machine — run it again."}, tries=2)
            break
        if JOB in worker._cancelled and not started:
            _log("cancelled before it started")
            break
        if started and not worker.STATE["running"]:
            _log("finished")
            break
        if time.time() - t0 > MAX_RUN:
            _log("time limit")
            for job in list(ls.JOBS.values()):
                ls.cancel_job(job)
            time.sleep(10)
            break
    worker._gen["n"] += 1
    worker.CFG["enabled"] = False
    time.sleep(2)


if __name__ == "__main__":
    main()
