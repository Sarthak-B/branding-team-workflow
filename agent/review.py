"""Editing Studio → "Your check": before the final render, the job stops and shows the team its plan as a timeline.

The runner makes small proxies (the speaker at 360 px, every asset at 360-480 px), hands them over as job files (they
reach the Studio requester through the relay like any result), and puts the timeline on the job (job["review"], part
of /jobs/<id>). The dashboard plays a rough cut from the proxies, lets the team move B-roll in time, swap or remove it
and fix captions, then answers with POST /jobs/<id>/review (or a "review" message on the team channel for Studio jobs).
The engine applies the answer to its plan, builds, checks and renders.

Timeline sent to the dashboard:
  {state, seq, engine, duration, speaker: file id, assets: [{key, name, kind, dur, id}],
   scenes: [{i, start, end, type, label, asset, in}], captions: [{i, start, end, text}]}
Answer v1: {action: "render", scenes: [{i, start, end, asset, in}], captions: [{start, end, text}]}  (missing = unchanged)
Answer v2 (the timeline editor, dashboard ≥ runner 1.36): {action: "render", v: 2,
   timeline: [{orig, start, end, asset, in, speed, trans, motion, layout}]  — the whole B-roll track, back to back;
             orig = index of the planned scene it came from (-1 = new), asset = key ("" = speaker / the planned graphic),
   captions: [{start, end, text}] (optional, all of them), add: [{key: "new:…", file: upload spec}]}
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import threading
import time
import shutil
import uuid
from pathlib import Path

from . import cli_ai

PENDING: dict = {}          # job id → {"ev": Event, "ans": dict | None}
VID = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMG = {".png", ".jpg", ".jpeg", ".webp"}
WAIT_MAX = int(os.environ.get("REVIEW_WAIT_MAX", str(24 * 3600)))   # the cloud waits 2 h at most


def answer(job_id: str, ans) -> bool:
    p = PENDING.get(job_id)
    if not p:
        return False
    p["ans"] = ans if isinstance(ans, dict) else {"action": "render"}
    p["ev"].set()
    return True


def start_draft(job: dict, proj: Path, out_dir: Path, payload: dict, remember, log) -> None:
    """Render the plan as it stands (HyperFrames draft quality, 15 fps) in the background, so the check can show what
    Claude made — the graphics, titles and animations — not just a placeholder. Killed if the team answers first."""
    from .edit import hf_cmd
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "draft.mp4"
    out.unlink(missing_ok=True)
    payload["draft_state"] = "rendering"

    def go():
        try:
            p = subprocess.Popen(hf_cmd() + ["render", "--quality", "draft", "--fps", "15", "--output", str(out)], cwd=str(proj),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            DRAFTS[job["id"]] = p
            rc = p.wait()
            if job.get("review") is not payload:          # the team answered while it rendered
                return
            px = proxy(out, out_dir, remember, audio=False) if rc == 0 and out.exists() else None
            if not px:
                raise RuntimeError(f"render exit {rc}")
            payload["draft"], payload["draft_state"] = px["id"], "ready"
            log("✓ preview of Claude's graphics is ready in your check")
        except Exception as e:
            if job.get("review") is payload:
                payload["draft_state"] = "failed"
                log(f"Couldn't render a preview of the graphics ({str(e)[:80]}) — the check still works")
        finally:
            DRAFTS.pop(job["id"], None)
    threading.Thread(target=go, daemon=True).start()


DRAFTS: dict = {}


def wait(job: dict, payload: dict, log, draft=None) -> dict:
    """Show the timeline and block this job's thread until the team answers (or 24 hours pass)."""
    entry = {"ev": threading.Event(), "ans": None}
    PENDING[job["id"]] = entry
    payload = {**payload, "state": "waiting", "seq": int(time.time())}
    job["review"] = payload
    if draft:
        try:
            draft(payload)
        except Exception as e:
            log(f"Couldn't start the graphics preview: {e}")
    log(f"⏸ Your check: {len(payload.get('scenes', []))} scenes and {len(payload.get('captions', []))} captions are ready in "
        "Editing Studio. Move, swap or remove B-roll and fix captions, then press Render.")
    t0 = time.time()
    try:
        while not entry["ev"].wait(1):
            cli_ai.check_cancel()
            if time.time() - t0 > WAIT_MAX:
                log("Nobody checked the timeline within a day — rendering it as planned.")
                break
    finally:
        PENDING.pop(job["id"], None)
        job["review"] = {"state": "done", "seq": payload["seq"]}
        p = DRAFTS.pop(job["id"], None)
        if p and p.poll() is None:                     # the plan is about to change: stop the preview render
            try:
                p.kill(); p.wait(10)
            except Exception:
                pass
    return entry["ans"] or {"action": "render"}


# ------------------------------------------------------------------ proxies the dashboard can play
def _dur(f: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                                    capture_output=True, text=True, timeout=60).stdout.strip() or 0)
    except Exception:
        return 0.0


def proxy(src: Path, out_dir: Path, remember, audio=False) -> dict | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower()
    fid = uuid.uuid4().hex[:10]
    if ext in IMG:
        dst = out_dir / f"{fid}.jpg"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", "scale='min(480,iw)':-2", "-frames:v", "1", "-q:v", "5", str(dst)]
        kind, dur = "image", 0.0
    elif ext in VID:
        dst = out_dir / f"{fid}.mp4"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", "600" if audio else "120", "-vf", "scale=360:-2,fps=24",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "31", "-pix_fmt", "yuv420p"] + \
              (["-c:a", "aac", "-b:a", "64k"] if audio else ["-an"]) + ["-movflags", "+faststart", str(dst)]
        kind, dur = "video", _dur(src)
    else:
        return None
    try:
        subprocess.run(cmd, capture_output=True, timeout=900)
    except Exception:
        return None
    if not dst.exists() or dst.stat().st_size == 0:
        return None
    remember(fid, dst)
    return {"id": fid, "kind": kind, "dur": round(dur, 2)}


def _num(x, d=0.0):
    try:
        return float(x)
    except Exception:
        return d


def _media(folder: Path, skip=()) -> list[Path]:
    out = []
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder).parts
        if not p.is_file() or p.suffix.lower() not in VID | IMG or any(s in rel for s in skip) or any(r.startswith(".") for r in rel):
            continue
        out.append(p)
    return out[:40]


def _assets(base: Path, files: list[Path], key_of, remember, log) -> list[dict]:
    out = []
    for i, f in enumerate(files):
        cli_ai.check_cancel()
        px = proxy(f, base / "review", remember)
        if px:
            out.append({"key": key_of(f), "name": f.name, **px})
    log(f"✓ {len(out)} asset preview{'s' if len(out) != 1 else ''} made for your check")
    return out


# ------------------------------------------------------------------ any other skill (Clip Ads, Presenter ads, …)
class NoPlan(Exception):
    pass


def skill_payload(job_dir: Path, remember, log) -> dict:
    """The timeline the AI wrote in review.json (it stopped before the final render)."""
    f = job_dir / "review.json"
    try:
        plan = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        raise NoPlan("the AI didn't write its timeline (review.json)")
    spk = job_dir / "speaker.mp4"
    sp = proxy(spk, job_dir / "review", remember, audio=True)
    adir = job_dir / "assets"
    assets = _assets(job_dir, _media(adir), lambda f: f.relative_to(adir).as_posix(), remember, log) if adir.is_dir() else []
    keys = {a["key"] for a in assets}
    scenes = []
    for i, x in enumerate(plan.get("scenes") or []):
        if not isinstance(x, dict):
            continue
        a = str(x.get("asset") or "").replace("\\", "/").removeprefix("assets/")
        typ = str(x.get("type") or "")
        scenes.append({"i": i, "start": _num(x.get("start")), "end": _num(x.get("end")), "type": typ, "label": str(x.get("label") or typ)[:60],
                       "asset": a if a in keys else "", "in": _num(x.get("in")), "speed": _num(x.get("speed"), 1.0) or 1.0, "motion": "auto",
                       "trans": str(x.get("trans") or "cut"), "layout": "", "anim": not (a in keys) and typ not in ("", "speaker", "talking")})
    caps = [{"i": i, "start": _num(c.get("start")), "end": _num(c.get("end")), "text": str(c.get("text") or "")}
            for i, c in enumerate(plan.get("captions") or []) if isinstance(c, dict)]
    if not scenes:
        raise NoPlan("the AI's timeline was empty")
    dur = max(scenes[-1]["end"], _dur(spk))
    return {"engine": "skill", "v": 2, "duration": round(dur, 2), "speaker": sp and sp["id"], "assets": assets, "scenes": scenes, "captions": caps,
            "transitions": ["cut", "fade", "flash", "whip", "zoom"], "layouts": ["full", "split", "circle"]}


def skill_apply(job_dir: Path, ans: dict, log) -> bool:
    """The person's timeline, cleaned, written to review_answer.json for the AI to render. True when they changed something."""
    if not isinstance(ans, dict) or ans.get("v") != 2 or not (ans.get("timeline") or ans.get("captions")):
        return False
    try:
        plan = json.loads((job_dir / "review.json").read_text(encoding="utf-8"))
    except Exception:
        plan = {}
    adir = job_dir / "assets"
    adir.mkdir(exist_ok=True)
    added = _added(ans, adir, lambda f: f.relative_to(adir).as_posix(), log)
    orig = [x for x in (plan.get("scenes") or []) if isinstance(x, dict)]
    dur = max([_num(x.get("end")) for x in orig] + [_dur(job_dir / "speaker.mp4")])
    tl = []
    for e in _segments(ans, dur) if ans.get("timeline") else []:
        o = orig[int(e.get("orig"))] if isinstance(e.get("orig"), int) and 0 <= int(e.get("orig")) < len(orig) else {}
        a = str(e.get("asset") or "")
        a = added.get(a, a)
        tl.append({"start": e["start"], "end": e["end"], "asset": a, "in": round(_num(e.get("in")), 2), "speed": _num(e.get("speed"), 1.0) or 1.0,
                   "transition": str(e.get("trans") or "cut"), "layout": str(e.get("layout") or ""),
                   "from_planned_scene": o.get("label") or o.get("type") or ("new" if not o else ""),
                   "what": "the speaker" if not a and not o else (f"assets/{a}" if a else f"the planned {o.get('type') or 'graphic'}: {o.get('label') or ''}".strip())})
    out = {"timeline": tl or orig}
    if ans.get("captions"):
        out["captions"] = _clean_caps(ans["captions"], dur)
    (job_dir / "review_answer.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"✓ your check: {len(tl) or len(orig)} timeline parts" + (f" · {len(out['captions'])} captions" if out.get("captions") else "") + " — the AI applies them")
    return True


# ------------------------------------------------------------------ SB Ads
def sbads_payload(job_dir: Path, remember, log) -> dict:
    plan = json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
    sp = proxy(job_dir / "work" / "speaker.mp4", job_dir / "review", remember, audio=True)
    adir = job_dir / "assets"
    assets = _assets(job_dir, _media(adir), lambda f: f.relative_to(adir).as_posix(), remember, log)
    scenes = []
    for i, s in enumerate(plan.get("scenes", [])):
        a = s.get("asset") if isinstance(s.get("asset"), dict) else {}
        an = s.get("anim") if isinstance(s.get("anim"), dict) else {}
        label = s.get("title") or an.get("big") or an.get("kind") or (Path(an["file"]).stem if an.get("file") else "") or s.get("type", "")
        lay = {"asset": "full", "split": "split", "circle": "circle"}.get(s.get("type"), "")
        scenes.append({"i": i, "start": _num(s.get("start")), "end": _num(s.get("end")), "type": s.get("type", ""), "label": str(label)[:60],
                       "asset": str(a.get("file") or ""), "in": _num(a.get("in")), "speed": _num(a.get("speed"), 1.0) or 1.0,
                       "motion": str(a.get("motion") or "auto"), "trans": str(s.get("in") or "cut") if isinstance(s.get("in"), str) else "cut",
                       "layout": lay, "anim": bool(an) or s.get("type") in ("anim", "cta", "stack3")})
    caps = [{"i": i, "start": _num(c.get("start")), "end": _num(c.get("end")), "text": str(c.get("text") or "")}
            for i, c in enumerate(plan.get("captions", []))]
    dur = scenes[-1]["end"] if scenes else _dur(job_dir / "work" / "speaker.mp4")
    return {"engine": "sbads", "v": 2, "duration": round(dur, 2), "speaker": sp and sp["id"], "assets": assets, "scenes": scenes, "captions": caps,
            "transitions": ["cut", "fade", "flash", "whip", "zoom", "leak"], "layouts": ["split", "full", "circle"]}


def _clean_caps(caps, dur):
    out = []
    for c in caps if isinstance(caps, list) else []:
        a, b, t = max(0.0, _num(c.get("start"))), min(dur, _num(c.get("end"))), re.sub(r"\s+", " ", str(c.get("text") or "")).strip()[:120]
        if t and b - a >= .1:
            out.append({"start": round(a, 2), "end": round(b, 2), "text": t})
    out.sort(key=lambda c: c["start"])
    for k in range(1, len(out)):                       # no overlaps
        out[k - 1]["end"] = min(out[k - 1]["end"], out[k]["start"])
    return [c for c in out if c["end"] - c["start"] >= .1]


def sbads_apply(job_dir: Path, ans: dict, log) -> bool:
    """Write the team's changes into plan.json. True when something changed."""
    if ans.get("v") == 2:
        return sbads_apply2(job_dir, ans, log)
    p = job_dir / "plan.json"
    plan = json.loads(p.read_text(encoding="utf-8"))
    sc = plan.get("scenes", [])
    if not sc:
        return False
    dur = _num(sc[-1].get("end"))
    names = {f.relative_to(job_dir / "assets").as_posix() for f in _media(job_dir / "assets")}
    before = json.dumps(plan, sort_keys=True)
    changed = False
    for e in ans.get("scenes") or []:
        i = int(_num(e.get("i"), -1))
        if not 0 <= i < len(sc):
            continue
        s = sc[i]
        a = str(e.get("asset") if e.get("asset") is not None else (s.get("asset") or {}).get("file") or "")
        had = (s.get("asset") or {}).get("file") if isinstance(s.get("asset"), dict) else ""
        if a != (had or ""):
            changed = True
            if not a:                                   # removed: the speaker carries this stretch
                sc[i] = {"type": "speaker", "start": s.get("start"), "end": s.get("end")}
            elif a in names:
                if had:
                    s["asset"] = {"file": a, "in": round(max(0.0, _num(e.get("in"))), 2)}
                else:
                    sc[i] = {"type": "split", "start": s.get("start"), "end": s.get("end"), "asset": {"file": a, "in": round(max(0.0, _num(e.get("in"))), 2)}}
        elif a and isinstance(sc[i].get("asset"), dict) and abs(_num(e.get("in"), _num(sc[i]["asset"].get("in"))) - _num(sc[i]["asset"].get("in"))) > .05:
            sc[i]["asset"]["in"] = round(max(0.0, _num(e.get("in"))), 2); changed = True
        for k in ("start", "end"):
            if e.get(k) is not None and abs(_num(e[k]) - _num(sc[i].get(k))) > .01:
                sc[i][k] = round(min(dur, max(0.0, _num(e[k]))), 2); changed = True
    # scenes stay back to back from 0 to the end: every boundary is the end of the scene before it
    sc[0]["start"] = 0
    for k in range(1, len(sc)):
        sc[k]["start"] = sc[k - 1]["end"] = round(max(_num(sc[k - 1]["start"]) + .3, min(_num(sc[k - 1]["end"]), _num(sc[k]["end"]) - .3)), 2)
    sc[-1]["end"] = dur
    for x in sc:                                       # word-timed tags, icons and timers stay inside their (moved) scene
        lo, hi = _num(x.get("start")) + .05, max(_num(x.get("start")) + .05, _num(x.get("end")) - .1)

        def fit(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k in ("at", "until", "select_at") and isinstance(v, (int, float)):
                        o[k] = round(min(hi, max(lo, v)), 2)
                    else:
                        fit(v)
            elif isinstance(o, list):
                for v in o:
                    fit(v)
        for k, v in x.items():
            if k not in ("start", "end"):
                fit(v)
    if "captions" in ans:
        caps = _clean_caps(ans["captions"], dur)
        if caps != plan.get("captions"):
            plan["captions"] = caps
    changed = json.dumps(plan, sort_keys=True) != before
    if changed:
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        log("✓ your changes are in the plan")
    return changed



# ------------------------------------------------------------------ v2: the whole timeline from the editor
TRANS = {"cut", "fade", "flash", "whip", "zoom", "leak", "blur", "push"}
MOTIONS = {"auto", "none", "zoomin", "zoomout", "panl", "panr"}


def _added(ans: dict, folder: Path, key_of, log) -> dict:
    """Files the team added in the check (uploads / Drive): saved next to the other assets. 'new:…' key → plan key."""
    from .sbads import get_file
    out = {}
    for a in (ans.get("add") or [])[:40]:
        k, spec = str(a.get("key") or ""), a.get("file")
        if not k.startswith("new:") or not isinstance(spec, dict):
            continue
        try:
            f = get_file(spec, folder, "asset.mp4", f"your added asset {spec.get('name') or ''}".strip(), log)
        except Exception as e:                         # one bad file shouldn't stop the edit
            log(f"⚠ couldn't get {spec.get('name') or 'an added asset'}: {e}")
            continue
        out[k] = key_of(f)
        log(f"✓ added {f.name}")
    return out


def _segments(ans: dict, dur: float) -> list[dict]:
    """The editor's track, cleaned: sorted, inside the video, back to back from 0 to the end, none shorter than 0.4 s."""
    tl = []
    for e in ans.get("timeline") or []:
        if not isinstance(e, dict):
            continue
        a, b = max(0.0, min(dur, _num(e.get("start")))), max(0.0, min(dur, _num(e.get("end"))))
        if b - a >= .05:
            tl.append({**e, "start": a, "end": b})
    tl.sort(key=lambda e: e["start"])
    out = []
    for e in tl:
        if out and e["end"] - e["start"] < .4:         # too short to show: the one before keeps going
            out[-1]["end"] = max(out[-1]["end"], e["end"]); continue
        out.append(e)
    if not out:
        return []
    out[0]["start"] = 0.0
    for k in range(1, len(out)):
        out[k]["start"] = out[k - 1]["end"] = round(max(out[k - 1]["start"] + .4, min(out[k]["start"], out[k]["end"] - .4)), 2)
    out[-1]["end"] = round(dur, 2)
    while len(out) > 1 and out[-1]["end"] - out[-1]["start"] < .4:
        out[-2]["end"] = out[-1]["end"]; out.pop()
    return out


def _speed(f: Path, start_in: float, length: float, want) -> tuple[float, float]:
    """Source start and speed for a video that has to fill `length` seconds: slowed down when it's too short."""
    d = _dur(f)
    sp = min(4.0, max(.1, _num(want, 1.0) or 1.0))
    if d <= 0:
        return start_in, sp
    start_in = max(0.0, min(start_in, max(0.0, d - .3)))
    if start_in + length * sp > d - .05:
        sp = (d - .05 - start_in) / length
        if sp < .1:                                    # not enough footage after that point: start earlier
            start_in, sp = 0.0, max(.1, min(1.0, (d - .05) / length))
    return round(start_in, 2), round(sp, 3)


def _fit_tags(x: dict) -> None:
    lo, hi = _num(x.get("start")) + .05, max(_num(x.get("start")) + .05, _num(x.get("end")) - .1)

    def fit(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("at", "until", "select_at") and isinstance(v, (int, float)):
                    o[k] = round(min(hi, max(lo, v)), 2)
                else:
                    fit(v)
        elif isinstance(o, list):
            for v in o:
                fit(v)
    for k, v in x.items():
        if k not in ("start", "end"):
            fit(v)


def sbads_apply2(job_dir: Path, ans: dict, log) -> bool:
    p = job_dir / "plan.json"
    plan = json.loads(p.read_text(encoding="utf-8"))
    sc = plan.get("scenes", [])
    if not sc:
        return False
    before = json.dumps(plan, sort_keys=True)
    dur = _num(sc[-1].get("end"))
    adir = job_dir / "assets"
    new = _added(ans, adir, lambda f: f.relative_to(adir).as_posix(), log)
    names = {f.relative_to(adir).as_posix() for f in _media(adir)} | set(new.values())
    segs, out, used = _segments(ans, dur), [], set()
    if not segs:
        return False
    for e in segs:
        o = int(_num(e.get("orig"), -1))
        base = copy.deepcopy(sc[o]) if 0 <= o < len(sc) else {}
        dup = o in used and o >= 0
        used.add(o)
        if dup:                                        # the second piece of a cut scene: no repeated graphics
            for k in ("anim", "tags", "icons", "title", "lower", "assets"):
                base.pop(k, None)
            if base.get("type") not in ("split", "circle", "asset", "live", "card"):
                base = {"type": "speaker"}
        key = str(e.get("asset") or "")
        key = new.get(key, key)
        if key and key not in names:
            key = ""
        if dup and not key:
            base = {"type": "speaker"}
        had = str((base.get("asset") or {}).get("file") or "") if isinstance(base.get("asset"), dict) else ""
        lay = {"full": "asset", "split": "split", "circle": "circle"}.get(str(e.get("layout") or ""))
        if key:
            ty = lay or (base.get("type") if base.get("type") in ("split", "circle", "asset", "live") else "split")
            prev = base.get("asset") if isinstance(base.get("asset"), dict) and had == key else {}
            a = {k: v for k, v in prev.items() if k in ("crop", "fit")}
            a["file"] = key
            f = adir / key
            if f.suffix.lower() in VID:
                a["in"], a["speed"] = _speed(f, _num(e.get("in")), _num(e.get("end")) - _num(e.get("start")), e.get("speed"))
                if a["speed"] == 1:
                    a.pop("speed")
            if str(e.get("motion") or "auto") in MOTIONS - {"auto"}:
                a["motion"] = e["motion"]
            if not had:                                # B-roll put where a graphic was: the B-roll shows
                base.pop("anim", None)
            base["type"], base["asset"] = ty, a
            base.pop("assets", None)
            if ty == "asset":
                base.pop("anim", None)
        elif had and not dup:                          # B-roll taken off: a graphic still carries it, or the speaker does
            base.pop("asset", None)
            if not (base.get("type") in ("split", "circle") and base.get("anim")):
                base = {k: v for k, v in base.items() if k in ("zoom", "captions", "caption_y")}
                base["type"] = "speaker"
        elif not base:
            base = {"type": "speaker"}
        base["start"], base["end"] = round(e["start"], 2), round(e["end"], 2)
        tr = str(e.get("trans") or "cut")
        if tr == "cut" or not out:
            base.pop("in", None)
        elif tr in ("fade", "flash", "whip", "zoom", "leak"):
            base["in"] = tr
        _fit_tags(base)
        out.append(base)
    plan["scenes"] = out
    if isinstance(ans.get("captions"), list):
        plan["captions"] = _clean_caps(ans["captions"], dur)
    changed = json.dumps(plan, sort_keys=True) != before
    if changed:
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"✓ your timeline is in the plan · {len(out)} scenes" + (f" · {len(new)} new asset{'s' if len(new) != 1 else ''}" if new else ""))
    return changed


# ------------------------------------------------------------------ Reels (viral-video-editor plan)
def _reel_src(s: dict) -> str:
    if isinstance(s.get("broll"), dict) and s["broll"].get("src"):
        return str(s["broll"]["src"])
    return str(s.get("src") or "")


def _word_lines(words: list) -> list[list[int]]:
    lines, cur = [], []
    for k, w in enumerate(words):
        if cur and (len(cur) >= 4 or _num(w.get("s")) - _num(words[cur[-1]].get("e")) > .45):
            lines.append(cur); cur = []
        cur.append(k)
    if cur:
        lines.append(cur)
    return lines


def reel_payload(work: Path, remember, log) -> dict:
    plan = json.loads((work / "plan.json").read_text(encoding="utf-8"))
    dur = _num(plan.get("duration")) or _dur(work / "raw.mp4")
    sp = proxy(work / "raw.mp4", work / "review", remember, audio=True)
    files = [f for f in _media(work / "assets", skip=("review",))] if (work / "assets").is_dir() else []
    assets = _assets(work, files, lambda f: f.relative_to(work).as_posix(), remember, log)
    keys = {a["key"] for a in assets}
    for s in plan.get("scenes", []):                   # media a scene uses from elsewhere in the folder
        src = _reel_src(s)
        if src and src not in keys and (work / src).is_file() and len(assets) < 50:
            px = proxy(work / src, work / "review", remember)
            if px:
                assets.append({"key": src, "name": Path(src).name, **px}); keys.add(src)
    sc = plan.get("scenes", [])
    scenes = []
    for i, s in enumerate(sc):
        end = _num(s.get("end"), _num(sc[i + 1].get("start")) if i + 1 < len(sc) else dur)
        label = s.get("title") or s.get("headline") or s.get("text") or s.get("big") or s.get("word") or s.get("visual") or s.get("type", "")
        en = str(s.get("enter") or "cut")
        scenes.append({"i": i, "start": _num(s.get("start")), "end": end, "type": s.get("type", ""),
                       "label": re.sub(r"[*\[\]|]", "", str(label))[:60], "asset": _reel_src(s), "in": _num(s.get("from") or s.get("in")),
                       "speed": _num(s.get("speed"), 1.0) or 1.0, "motion": str(s.get("motion") or "auto"), "trans": "zoom" if en == "zoomout" else en,
                       "layout": "full" if _reel_src(s) else "", "anim": not _reel_src(s) and s.get("type") not in ("kfull", "paroll")})
    words = json.loads((work / "raw.words.json").read_text(encoding="utf-8"))
    caps = [{"i": i, "start": _num(words[g[0]].get("s")), "end": _num(words[g[-1]].get("e")), "text": " ".join(str(words[k].get("w")) for k in g)}
            for i, g in enumerate(_word_lines(words))]
    return {"engine": "edit", "v": 2, "duration": round(dur, 2), "speaker": sp and sp["id"], "assets": assets, "scenes": scenes, "captions": caps,
            "transitions": ["cut", "fade", "flash", "whip", "zoom", "blur", "push"], "layouts": ["full"]}


def reel_apply(work: Path, ans: dict, log) -> bool:
    if ans.get("v") == 2:
        return reel_apply2(work, ans, log)
    p = work / "plan.json"
    plan = json.loads(p.read_text(encoding="utf-8"))
    sc = plan.get("scenes", [])
    style = (plan.get("theme") or {}).get("style", "kallaway")
    changed = False
    for e in ans.get("scenes") or []:
        i = int(_num(e.get("i"), -1))
        if not 0 <= i < len(sc):
            continue
        s, had = sc[i], _reel_src(sc[i])
        a = str(e.get("asset") if e.get("asset") is not None else had)
        if a != had:
            changed = True
            if not a:
                sc[i] = {"start": s.get("start"), "type": "kfull" if style == "kallaway" else "paroll", **({} if style == "kallaway" else {"text": ""})}
            elif (work / a).is_file():
                if isinstance(s.get("broll"), dict):
                    s["broll"]["src"] = a
                elif s.get("src") is not None or s.get("visual") in ("image", "card", "phone"):
                    s["src"] = a
                else:
                    sc[i] = {"start": s.get("start"), "type": "pbroll", "src": a}
        if e.get("start") is not None and abs(_num(e["start"]) - _num(sc[i].get("start"))) > .01:
            sc[i]["start"] = round(max(0.0, _num(e["start"])), 2); changed = True
    if changed:
        sc.sort(key=lambda s: _num(s.get("start")))
        sc[0]["start"] = 0
    if "captions" in ans and isinstance(ans["captions"], list):
        wf = work / "raw.words.json"
        words = json.loads(wf.read_text(encoding="utf-8"))
        groups = _word_lines(words)
        wchanged = False
        for e in ans["captions"]:
            i = int(_num(e.get("i"), -1))
            if not 0 <= i < len(groups):
                continue
            g, new = groups[i], re.sub(r"\s+", " ", str(e.get("text") or "")).strip().split(" ")
            old = [str(words[k].get("w")) for k in g]
            if new == old or not new or new == [""]:
                continue
            wchanged = True
            if len(new) == len(g):
                for k, t in zip(g, new):
                    words[k]["w"] = t
            else:                                       # a different number of words: spread them over the same time
                a, b = _num(words[g[0]].get("s")), _num(words[g[-1]].get("e"))
                step = (b - a) / len(new)
                repl = [{"w": t, "s": round(a + n * step, 3), "e": round(a + (n + 1) * step, 3)} for n, t in enumerate(new)]
                for k in sorted(g, reverse=True):
                    words.pop(k)
                for n, w in enumerate(repl):
                    words.insert(g[0] + n, w)
                groups = _word_lines(words)
        if wchanged:
            wf.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
            changed = True
    if changed:
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        log("✓ your changes are in the plan")
    return changed


def _reel_words(work: Path, caps: list, log) -> bool:
    """Captions back into raw.words.json: unchanged lines keep their exact word times, edited ones are spread evenly."""
    wf = work / "raw.words.json"
    words = json.loads(wf.read_text(encoding="utf-8"))
    groups = {}
    for g in _word_lines(words):
        t = " ".join(str(words[k].get("w")) for k in g)
        groups[(t, round(_num(words[g[0]].get("s")), 1), round(_num(words[g[-1]].get("e")), 1))] = [dict(words[k]) for k in g]
    dur = max([_num(w.get("e")) for w in words] + [0]) + 30
    out = []
    for c in _clean_caps(caps, dur):
        same = groups.get((c["text"], round(c["start"], 1), round(c["end"], 1)))
        if same:
            out += same; continue
        ws = c["text"].split(" ")
        step = (c["end"] - c["start"]) / len(ws)
        out += [{"w": t, "s": round(c["start"] + n * step, 3), "e": round(c["start"] + (n + 1) * step, 3)} for n, t in enumerate(ws)]
    if out == words:
        return False
    wf.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return True


def reel_apply2(work: Path, ans: dict, log) -> bool:
    p = work / "plan.json"
    plan = json.loads(p.read_text(encoding="utf-8"))
    sc = plan.get("scenes", [])
    if not sc:
        return False
    before = json.dumps(plan, sort_keys=True)
    style = (plan.get("theme") or {}).get("style", "kallaway")
    dur = _num(plan.get("duration")) or _dur(work / "raw.mp4")
    new = _added(ans, work / "assets" / "team", lambda f: f.relative_to(work).as_posix(), log)
    speaker = lambda: {"type": "kfull"} if style == "kallaway" else {"type": "paroll", "text": ""}
    segs, out, used = _segments(ans, dur), [], set()
    if not segs:
        return False
    for e in segs:
        o = int(_num(e.get("orig"), -1))
        base = copy.deepcopy(sc[o]) if 0 <= o < len(sc) else {}
        dup = o in used and o >= 0
        used.add(o)
        had = _reel_src(base)
        key = str(e.get("asset") or "")
        key = new.get(key, key)
        if key and not (work / key).is_file():
            key = ""
        mo = str(e.get("motion") or "auto")
        if key:
            if not dup and base and key == had and base.get("type") != "pbroll":
                pass                                        # the planned scene as it was
            elif not dup and base and had and base.get("type") != "pbroll":
                if isinstance(base.get("broll"), dict):     # the planned layout keeps its look, with the new media
                    base["broll"]["src"] = key
                else:
                    base["src"] = key
            else:
                if dup or not base or base.get("type") != "pbroll":
                    base = {"type": "pbroll", "fx": ["none"], "look": "clean"}
                base["src"] = key
                for k in ("from", "speed", "motion"):
                    base.pop(k, None)
                f = work / key
                if f.suffix.lower() in VID:
                    base["from"], base["speed"] = _speed(f, _num(e.get("in")), e["end"] - e["start"], e.get("speed"))
                    if base["speed"] == 1:
                        base.pop("speed")
                if mo in MOTIONS - {"auto"}:
                    base["motion"] = mo
        elif dup or had or not base:
            base = speaker()
        base.pop("end", None)
        base["start"] = round(e["start"], 2)
        tr = str(e.get("trans") or "cut")
        tr = "zoomout" if tr == "zoom" else tr
        if tr == "cut" or not out:
            base.pop("enter", None)
        elif tr in ("fade", "flash", "whip", "zoomout", "blur", "push"):
            base["enter"] = tr
        out.append(base)
    plan["scenes"] = out
    changed = json.dumps(plan, sort_keys=True) != before
    if isinstance(ans.get("captions"), list) and _reel_words(work, ans["captions"], log):
        changed = True
    if changed:
        p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        log(f"✓ your timeline is in the plan · {len(out)} scenes" + (f" · {len(new)} new asset{'s' if len(new) != 1 else ''}" if new else ""))
    return changed


# ------------------------------------------------------------------ captions styled in the caption editor
# "Open in the caption editor" → style the captions → "Finalize · back to the edit" → Render: the answer then carries a
# caption pack (cues with word times, the editor's style and its own painter code — the same pack the caption editor's
# Export uses). The builder's own captions are switched off and the pack is burned onto the final video with
# agent/caption_export.py, so the result looks exactly like the editor.
def take_caption_pack(work: Path, ans: dict, log, engine: str) -> bool:
    pk = ans.get("caption_pack") if isinstance(ans, dict) else None
    if not (isinstance(pk, dict) and isinstance(pk.get("cues"), list) and pk["cues"] and isinstance(pk.get("code"), str)
            and isinstance(pk.get("style"), dict) and len(json.dumps(pk)) < 4_000_000):
        return False
    (work / "work").mkdir(exist_ok=True)
    (work / "work" / "caption_pack.json").write_text(json.dumps(pk, ensure_ascii=False), encoding="utf-8")
    p = work / "plan.json"
    if engine == "skill" or not p.exists():   # any other skill: the AI renders without captions, these go on afterwards
        log(f"✓ your captions keep the look you made in the caption editor ({len(pk['cues'])} captions · {pk['style'].get('font', '')})")
        return True
    plan = json.loads(p.read_text(encoding="utf-8"))
    if engine == "sbads":
        plan.setdefault("options", {})["captions"] = False
    else:   # reels: the one-word captions and the premium caption trio make way for the editor's captions
        for s in plan.get("scenes", []):
            if s.get("type") in ("kstack", "kfull", "kend"):
                s["caption"] = False
            if s.get("type") == "paroll":
                s["text"] = ""
    p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"✓ your captions keep the look you made in the caption editor ({len(pk['cues'])} captions · {pk['style'].get('font', '')})")
    return True


def burn_caption_pack(work: Path, video: Path, log) -> Path:
    """The final video with the caption editor's captions on it (or the video as it is when there is no pack)."""
    f = work / "work" / "caption_pack.json"
    if not f.exists():
        return video
    from . import caption_export as CE, compress as C
    pack = json.loads(f.read_text(encoding="utf-8"))
    tmp = work / "work" / "caption_burn"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    log("Putting your captions on the video with the caption editor's look…")
    info = C.probe(video)
    last = {"t": 0.0}

    def tick(stage):
        def on(x):
            if time.time() - last["t"] > 8:
                last["t"] = time.time()
                log(f"  captions · {stage} {round(x * 100)}%")
        return on
    lst = CE.render_frames(pack, info, tmp, tick("drawing"), log)
    out = video.with_name(video.stem + " · captions" + video.suffix)
    CE.encode(video, lst, info, out, "max", tick("encoding"))
    shutil.rmtree(tmp, ignore_errors=True)
    final = video.with_name(video.name)
    video.unlink(missing_ok=True)
    out.replace(final)
    log(f"✓ captions on · {final.stat().st_size / 1e6:.1f} MB")
    return final
