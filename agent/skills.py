"""Skills the AI reads before it works (dashboard: Settings → Skills).

Every skill is a public folder in the repo: skills/<id>/SKILL.md plus its scripts, references and images, listed in
skills/index.json. The dashboard adds and removes them with one commit each. This computer gets them two ways:
  - the whole repo, every time the runner starts (local-runner/update.*), into the project's skills/ folder;
  - fresh, when a job needs one (ensure): the folder is fetched from GitHub at the newest commit and kept in
    ~/.creator-studio/skills-repo/<id>, so a skill added a minute ago works without restarting anything.
Older dashboards handed team skills over localhost instead (POST /ai/skills → ~/.creator-studio/skills); still read.
A job names the skill ids its tool / AI must read; cli_ai copies those folders next to every AI call of the job.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

BUILTIN = Path(__file__).resolve().parent.parent / "skills"
HOME = Path.home() / ".creator-studio" / "skills"
PUB = Path.home() / ".creator-studio" / "skills-repo"
REPO = os.environ.get("STUDIO_REPO", "Sarthak-B/branding-team-workflow")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,59}$")
MAX_FILE = 400_000
MAX_SKILL = 60 * 1024 * 1024        # a fetched skill folder: at most 60 MB and 400 files
_LOCK = threading.Lock()
_MEMO = {"t": 0.0, "commit": "", "dirs": {}}   # newest commit + skills/<id> tree shas, re-checked every 2 minutes


def _safe(rel: str) -> Path | None:
    rel = str(rel or "").replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/") or len(rel) > 200:
        return None
    return Path(rel)


def set_custom(skills: list) -> int:
    """Replace the team's added skills on this computer. Each: {id, files: [{path, text}]} with a SKILL.md."""
    HOME.mkdir(parents=True, exist_ok=True)
    keep = set()
    for sk in skills or []:
        sid = str(sk.get("id") or "")
        files = [f for f in (sk.get("files") or []) if isinstance(f, dict)]
        if not ID_RE.match(sid) or not any(str(f.get("path", "")).endswith("SKILL.md") for f in files):
            continue
        tmp = HOME / (sid + ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        main = min((str(f.get("path", "")).replace("\\", "/") for f in files if str(f.get("path", "")).endswith("SKILL.md")), key=len)
        top = main[:-len("SKILL.md")]          # a skill uploaded as a folder: keep its own layout under the SKILL.md
        for f in files[:60]:
            p = str(f.get("path") or "").replace("\\", "/").lstrip("/")
            rel, text = _safe(p[len(top):] if top and p.startswith(top) else p), f.get("text")
            if rel is None or not isinstance(text, str) or len(text) > MAX_FILE:
                continue
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(text, encoding="utf-8")
        if (tmp / "SKILL.md").exists():
            shutil.rmtree(HOME / sid, ignore_errors=True)
            tmp.rename(HOME / sid)
            keep.add(sid)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    for d in HOME.iterdir():
        if d.is_dir() and d.name not in keep:
            shutil.rmtree(d, ignore_errors=True)
    return len(keep)


def custom_ids() -> list[str]:
    return sorted(d.name for d in HOME.iterdir() if (d / "SKILL.md").exists()) if HOME.exists() else []


def fingerprint() -> str:
    h = hashlib.sha256()
    for sid in custom_ids():
        for f in sorted((HOME / sid).rglob("*")):
            if f.is_file():
                h.update(str(f.relative_to(HOME)).encode()); h.update(f.read_bytes())
    return h.hexdigest()[:16]


def resolve(ids) -> list[Path]:
    out = []
    for sid in ids or []:
        sid = str(sid)
        if not ID_RE.match(sid):
            continue
        p = find(sid)
        if p:
            out.append(p)
    return out[:8]


def find(sid: str) -> Path | None:
    """Where skill <sid> is on this computer: an older dashboard's hand-over, the fresh copy from GitHub, the project."""
    if not ID_RE.match(str(sid)):
        return None
    for base in (HOME, PUB, BUILTIN):
        if (base / sid / "SKILL.md").exists():
            return base / sid
    return None


# ---------------------------------------------------------------- fresh copies from GitHub
def _headers(raw=False) -> dict:
    h = {"Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
         "User-Agent": "CreatorStudio/1.0"}
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if not tok:   # the team key this computer's own dashboard handed over: 5,000 calls an hour instead of 60
        try:
            tok = (Path.home() / ".creator-studio" / "github.key").read_text().strip()
        except Exception:
            tok = ""
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _listing(force=False) -> dict:
    """{id: tree sha} of skills/ at the newest commit of main (one or two GitHub calls, memoised for 2 minutes)."""
    import requests
    if not force and time.time() - _MEMO["t"] < 120 and _MEMO["commit"]:
        return _MEMO["dirs"]
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    r = requests.get(f"{api}/repos/{REPO}/commits/main", headers={**_headers(), "Accept": "application/vnd.github.sha"}, timeout=20)
    r.raise_for_status()
    commit = r.text.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise RuntimeError("GitHub didn't say which commit is newest")
    r = requests.get(f"{api}/repos/{REPO}/contents/skills?ref={commit}", headers=_headers(), timeout=20)
    r.raise_for_status()
    dirs = {x["name"]: x["sha"] for x in r.json() if x.get("type") == "dir" and ID_RE.match(x.get("name", ""))}
    _MEMO.update(t=time.time(), commit=commit, dirs=dirs)
    return dirs


def ensure(ids, log=None) -> list[str]:
    """Make sure every skill in ids is on this computer at the repo's newest version. Never fails a job: when GitHub
    can't be reached, the copy already here is used. Returns the ids that were updated."""
    import requests
    say = log or (lambda m: None)
    want = [str(s) for s in (ids or []) if ID_RE.match(str(s))]
    if not want:
        return []
    updated = []
    with _LOCK:
        try:
            dirs = _listing()
        except Exception as e:
            say(f"couldn't check GitHub for newer skills ({str(e)[:80]}) — using the copies on this computer")
            return []
        api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        for sid in want:
            tree = dirs.get(sid)
            mark = PUB / f".{sid}.tree"
            if not tree:
                continue          # not a repo skill (an older dashboard's hand-over), or removed from the repo
            try:
                if mark.exists() and mark.read_text().strip() == tree and (PUB / sid / "SKILL.md").exists():
                    continue
                r = requests.get(f"{api}/repos/{REPO}/git/trees/{tree}?recursive=1", headers=_headers(), timeout=30)
                r.raise_for_status()
                files = [x for x in r.json().get("tree", []) if x.get("type") == "blob"]
                if len(files) > 400 or sum(int(x.get("size") or 0) for x in files) > MAX_SKILL:
                    raise RuntimeError("the skill folder is too big to fetch (over 400 files or 60 MB)")
                tmp = PUB / (sid + ".new")
                shutil.rmtree(tmp, ignore_errors=True)
                got = 0
                for x in files:
                    rel = _safe(x.get("path", ""))
                    if rel is None:
                        continue
                    local = BUILTIN / sid / rel        # unchanged files come from the project copy, no download
                    data = local.read_bytes() if local.is_file() and local.stat().st_size == int(x.get("size") or -1) else b""
                    if not data or _blob_sha(data) != x["sha"]:
                        q = requests.get(f"https://raw.githubusercontent.com/{REPO}/{_MEMO['commit']}/skills/{sid}/{rel.as_posix()}",
                                         headers={"User-Agent": "CreatorStudio/1.0"}, timeout=60)
                        if q.status_code != 200 or _blob_sha(q.content) != x["sha"]:
                            q = requests.get(f"{api}/repos/{REPO}/git/blobs/{x['sha']}", headers=_headers(raw=True), timeout=60)
                            q.raise_for_status()
                        data = q.content
                        if _blob_sha(data) != x["sha"]:
                            raise RuntimeError(f"{rel} arrived damaged")
                        got += 1
                    (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                    (tmp / rel).write_bytes(data)
                if not (tmp / "SKILL.md").exists():
                    shutil.rmtree(tmp, ignore_errors=True)
                    raise RuntimeError("it has no SKILL.md")
                shutil.rmtree(PUB / sid, ignore_errors=True)
                tmp.rename(PUB / sid)
                mark.write_text(tree)
                updated.append(sid)
                say(f"skill {sid}: newest version from GitHub ({got} file{'s' if got != 1 else ''} downloaded)")
            except Exception as e:
                say(f"couldn't fetch the skill {sid} from GitHub ({str(e)[:120]}) — using the copy on this computer")
    return updated


def names(dirs) -> list[str]:
    out = []
    for d in dirs:
        m = re.search(r"^name:\s*(.+)$", (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")[:2000], re.M)
        out.append((m.group(1).strip() if m else d.name)[:60])
    return out
