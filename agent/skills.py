"""Skills the AI reads before it works (dashboard: Settings → Skills).

Built-in skills ship in the repo's skills/ folder. Skills the team adds are saved encrypted in config/skills.json and
handed by each dashboard to its own runner over localhost (POST /ai/skills); they are kept in ~/.creator-studio/skills.
A job names the skill ids its tool / AI must read; cli_ai copies those folders next to every AI call of the job.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

BUILTIN = Path(__file__).resolve().parent.parent / "skills"
HOME = Path.home() / ".creator-studio" / "skills"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,59}$")
MAX_FILE = 400_000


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
        for base in (HOME, BUILTIN):
            if (base / sid / "SKILL.md").exists():
                out.append(base / sid)
                break
    return out[:8]


def names(dirs) -> list[str]:
    out = []
    for d in dirs:
        m = re.search(r"^name:\s*(.+)$", (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")[:2000], re.M)
        out.append((m.group(1).strip() if m else d.name)[:60])
    return out
