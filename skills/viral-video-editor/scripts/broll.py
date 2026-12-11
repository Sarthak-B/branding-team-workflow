#!/usr/bin/env python3
"""B-roll library + auto-fetch for edits. 100% free sources.

A persistent LIBRARY (default ~/.vve/broll, override with $VVE_BROLL_LIB) of clips and photos with tags,
credits and thumbnails. Every clip you download or import stays reusable across edits, and searches hit the
library first, then the free stock APIs.

  python broll.py search "ai phone call" [-n 6] [--photos]     # online → downloads into the library (Pexels, Pixabay)
  python broll.py find "phone call"                            # search the local library only (offline)
  python broll.py import ~/footage/office/*.mp4 --tags "office,team,flexifunnels"   # add your own clips
  python broll.py list                                         # what's in the library
  python broll.py resolve plan.json                            # fill every scene that has "broll": {...} (see below)

In a plan, any scene can ask for B-roll instead of giving a file:
  {"start": 12.4, "type": "pbroll", "fx": "text", "big": "19,567 calls",
   "broll": {"query": "call center headset night", "line": "we made 19,567 calls", "photos": false}}
`resolve` picks the best match (library → Pexels → Pixabay), cuts a clip of exactly the scene's length
(1080-wide, 30 fps, muted, best part of the clip), saves it to <plan dir>/broll/, sets scene.src, and writes
broll/CREDITS.txt. Works for kstack visuals too ("visual": "image" / "phone").

Keys (all free): PEXELS_API_KEY (pexels.com/api), PIXABAY_API_KEY (pixabay.com/api/docs).
Optional GROQ_API_KEY (console.groq.com, free): a vision model looks at each candidate's middle frame and
scores how well it matches the spoken line, so the best clip wins instead of the first one.
"""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

LIB = Path(os.environ.get("VVE_BROLL_LIB", Path.home() / ".vve" / "broll"))
IDX = LIB / "index.json"
UA = {"User-Agent": "viral-video-editor/2 (+broll)"}
_WARNED = False
STOP = set("a an the and or of to in on for with at by from is are was were be this that it as your you our we".split())


# ------------------------------------------------------------------ library
def load():
    return json.loads(IDX.read_text()) if IDX.exists() else {"items": []}


def save(db):
    LIB.mkdir(parents=True, exist_ok=True)
    tmp = IDX.with_suffix(".tmp"); tmp.write_text(json.dumps(db, indent=1)); tmp.replace(IDX)


def words(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in STOP]


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type:format=duration", "-of", "json", str(p)], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout); v = [s for s in j["streams"] if s.get("codec_type") == "video"][0]
        return float(j["format"].get("duration") or 0), int(v["width"]), int(v["height"])
    except Exception:
        return 0.0, 0, 0


def thumb(p, out):
    d, w, h = probe(p)
    t = max(0, d / 2) if d > 0.5 else 0
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(p), "-frames:v", "1", "-vf", "scale=360:-2", str(out)])
    return out if Path(out).exists() else None


def add_item(db, file, **meta):
    d, w, h = probe(file)
    iid = meta.get("id") or hashlib.md5(str(file).encode()).hexdigest()[:10]
    if any(i["id"] == iid for i in db["items"]):
        return next(i for i in db["items"] if i["id"] == iid)
    (LIB / "thumbs").mkdir(parents=True, exist_ok=True)
    th = thumb(file, LIB / "thumbs" / f"{iid}.jpg")
    item = {"id": iid, "file": str(file), "kind": "photo" if Path(file).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else "video",
            "duration": round(d, 2), "w": w, "h": h, "thumb": str(th) if th else None, "added": time.strftime("%Y-%m-%d"),
            "tags": sorted(set(meta.get("tags", []))), "query": meta.get("query", ""), "title": meta.get("title", ""),
            "provider": meta.get("provider", "own"), "author": meta.get("author", ""), "page": meta.get("page", ""),
            "license": meta.get("license", "own footage")}
    db["items"].append(item)
    return item


def score_local(item, q):
    qs = set(words(q)); tags = set(words(" ".join(item["tags"]) + " " + item["query"] + " " + item["title"]))
    return len(qs & tags) / max(1, len(qs))


# ------------------------------------------------------------------ providers (free)
def http_json(url, headers=None):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=30).read())


def download(url, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(dst, "wb") as f:
        shutil.copyfileobj(r, f)
    return dst


def pexels(q, n, photos, portrait):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    o = "&orientation=portrait" if portrait else ""
    if photos:
        js = http_json(f"https://api.pexels.com/v1/search?query={urllib.parse.quote(q)}&per_page={n}{o}", {"Authorization": key})
        return [{"id": f"px-p{p['id']}", "url": p["src"]["large2x"], "ext": ".jpg", "provider": "pexels", "author": p.get("photographer", ""),
                 "page": p.get("url", ""), "thumb": p["src"]["medium"], "title": p.get("alt", ""), "license": "Pexels License (free, no attribution required)"} for p in js.get("photos", [])]
    js = http_json(f"https://api.pexels.com/videos/search?query={urllib.parse.quote(q)}&per_page={n}{o}", {"Authorization": key})
    out = []
    for v in js.get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            continue
        # best file ≤ 1920 on the long side (enough for 1080x1920, small download)
        files.sort(key=lambda f: (max(f["width"], f["height"]) > 1920, -max(f["width"], f["height"])))
        f = files[0]
        out.append({"id": f"px-v{v['id']}", "url": f["link"], "ext": ".mp4", "provider": "pexels", "author": v.get("user", {}).get("name", ""),
                    "page": v.get("url", ""), "thumb": v.get("image"), "duration": v.get("duration"), "w": f["width"], "h": f["height"],
                    "title": " ".join(re.findall(r"[a-z]+", (v.get("url") or "").split("/video/")[-1].lower()))[:80], "license": "Pexels License (free, no attribution required)"})
    return out


def pixabay(q, n, photos, portrait):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    if photos:
        js = http_json(f"https://pixabay.com/api/?key={key}&q={urllib.parse.quote(q)}&image_type=photo&per_page={max(3, n)}" + ("&orientation=vertical" if portrait else ""))
        return [{"id": f"pb-p{h['id']}", "url": h["largeImageURL"], "ext": ".jpg", "provider": "pixabay", "author": h.get("user", ""), "page": h.get("pageURL", ""),
                 "thumb": h.get("webformatURL"), "title": h.get("tags", ""), "license": "Pixabay Content License (free, no attribution required)"} for h in js.get("hits", [])]
    js = http_json(f"https://pixabay.com/api/videos/?key={key}&q={urllib.parse.quote(q)}&per_page={max(3, n)}")
    out = []
    for h in js.get("hits", []):
        vs = h.get("videos", {}); f = vs.get("large") if vs.get("large", {}).get("url") else vs.get("medium", {})
        if not f.get("url"):
            continue
        out.append({"id": f"pb-v{h['id']}", "url": f["url"], "ext": ".mp4", "provider": "pixabay", "author": h.get("user", ""), "page": h.get("pageURL", ""),
                    "thumb": f.get("thumbnail"), "duration": h.get("duration"), "w": f.get("width"), "h": f.get("height"), "title": h.get("tags", ""),
                    "license": "Pixabay Content License (free, no attribution required)"})
    return out


PROVIDERS = {"pexels": pexels, "pixabay": pixabay}


# ------------------------------------------------------------------ optional ranking with a free vision model (Groq)
def vision_score(img_path, line):
    key = os.environ.get("GROQ_API_KEY")
    if not key or not img_path or not Path(img_path).exists():
        return None
    b64 = base64.b64encode(Path(img_path).read_bytes()).decode()
    body = {"model": os.environ.get("VVE_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct"), "temperature": 0, "max_tokens": 5,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": f"A short-form video editor needs B-roll for this spoken line: \"{line}\". "
                                         "Rate 0-10 how well this frame illustrates it (relevance, clarity, looks professional, no visible text/watermark). Reply with the number only."},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]}
    try:
        req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={**UA, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        txt = json.loads(urllib.request.urlopen(req, timeout=40).read())["choices"][0]["message"]["content"]
        m = re.search(r"\d+(\.\d+)?", txt)
        return float(m.group()) if m else None
    except Exception as e:
        print("  (vision ranking skipped:", e, ")")
        return None


# ------------------------------------------------------------------ commands
def online(db, q, n=6, photos=False, portrait=True, providers=("pexels", "pixabay")):
    got = []
    for name in providers:
        try:
            res = PROVIDERS[name](q, n, photos, portrait)
        except Exception as e:
            print(f"  {name}: {e}"); res = []
        for r in res:
            if any(i["id"] == r["id"] for i in db["items"]):
                got.append(next(i for i in db["items"] if i["id"] == r["id"])); continue
            dst = LIB / r["provider"] / f"{r['id']}{r['ext']}"
            try:
                download(r["url"], dst)
            except Exception as e:
                print("  download failed", r["id"], e); continue
            it = add_item(db, dst, id=r["id"], tags=words(q) + words(r.get("title", "")), query=q, title=r.get("title", ""),
                          provider=r["provider"], author=r.get("author", ""), page=r.get("page", ""), license=r["license"])
            got.append(it); print(f"  + {it['id']}  {it['duration']}s {it['w']}x{it['h']}  {it['title'][:50]}")
        save(db)
        if len(got) >= n:
            break
    global _WARNED
    if not got and not any(os.environ.get(k) for k in ("PEXELS_API_KEY", "PIXABAY_API_KEY")) and not _WARNED:
        _WARNED = True
        print("  (library only: set PEXELS_API_KEY / PIXABAY_API_KEY, both free, to search online)")
    return got


def pick(db, q, dur=2.5, line="", photos=False, portrait=True, min_local=0.5):
    kind = "photo" if photos else "video"
    cands = [i for i in db["items"] if i["kind"] == kind and score_local(i, q) >= min_local and Path(i["file"]).exists()]
    if len(cands) < 2:
        cands += [c for c in online(db, q, 6, photos, portrait) if c not in cands]
    if not cands:
        return None
    def base(i):
        s = score_local(i, q) * 3
        if i["kind"] == "video":
            s += 1.5 if i["duration"] >= dur + 0.6 else -3
        s += 1 if i["h"] >= i["w"] else 0      # portrait fits 9:16 without heavy cropping
        s -= 0.4 * len(i.get("used_in", []))   # prefer fresh clips
        return s
    cands.sort(key=base, reverse=True)
    top = cands[:4]
    if os.environ.get("GROQ_API_KEY") and len(top) > 1:
        for i in top:
            v = vision_score(i.get("thumb"), line or q)
            i["_v"] = v if v is not None else 5
            print(f"  vision {i['id']}: {i['_v']}")
        top.sort(key=lambda i: i["_v"] + base(i) * 0.3, reverse=True)
    return top[0]


def best_window(path, dur):
    """Start time of the most visually active window of length `dur` (skips static intros/outros)."""
    d, w, h = probe(path)
    if d <= dur + 0.4:
        return 0.0
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "fps=4,scale=64:-2,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    import numpy as np
    hh = int(round(64 * h / w / 2) * 2) if w else 36
    try:
        f = np.frombuffer(raw, np.uint8).reshape(-1, hh, 64).astype(np.int16)
    except Exception:
        return max(0.0, (d - dur) / 2)
    m = np.abs(np.diff(f, axis=0)).mean((1, 2))
    win = max(1, int(dur * 4))
    lo, hi = int(0.4 * 4), max(int(0.4 * 4) + 1, len(m) - win - 2)
    best = max(range(lo, hi), key=lambda k: m[k:k + win].mean()) if hi > lo else 0
    return round(best / 4, 2)


def cut(item, dur, out, still_motion=True):
    out.parent.mkdir(parents=True, exist_ok=True)
    if item["kind"] == "photo":  # photos → Ken Burns clip so they move like video
        n = int(dur * 30) + 6
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", item["file"], "-t", f"{dur + 0.2:.2f}", "-vf",
                        f"scale=1600:-2,zoompan=z='min(zoom+0.0008,1.08)':d={n}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1350:fps=30,format=yuv420p",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-an", str(out)], check=True)
        return out
    ss = best_window(item["file"], dur)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ss:.2f}", "-i", item["file"], "-t", f"{dur + 0.3:.2f}",
                    "-vf", "scale='if(gt(iw,ih),-2,1080)':'if(gt(iw,ih),1080,-2)',fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-an", str(out)], check=True)
    return out


def resolve(plan_path, out_path=None):
    plan_path = Path(plan_path).resolve(); base = plan_path.parent
    plan = json.loads(plan_path.read_text()); db = load()
    S = sorted(plan["scenes"], key=lambda s: s["start"]); credits = []
    dur_total = plan.get("duration") or (S[-1]["start"] + 3)
    for i, s in enumerate(S):
        req = s.get("broll")
        if not req:
            continue
        req = {"query": req} if isinstance(req, str) else req
        end = s.get("end", S[i + 1]["start"] if i + 1 < len(S) else dur_total)
        dur = max(0.8, end - s["start"])
        print(f"[broll] scene {i} @{s['start']}s ({dur:.1f}s): {req['query']}")
        it = pick(db, req["query"], dur, req.get("line", ""), req.get("photos", False), req.get("portrait", True))
        if not it:
            print("  nothing found: keep a designed scene instead"); continue
        out = base / "broll" / f"s{i:02d}_{it['id']}.mp4"
        cut(it, dur, out)
        key = "center" if s.get("visual") == "orbit" else "src"
        s[key] = str(out.relative_to(base))
        it.setdefault("used_in", []).append(f"{plan_path.parent.name}:{i}")
        credits.append(f"{out.name}: {it.get('title') or it['query']}, by {it.get('author') or 'own'} ({it['provider']}) {it.get('page', '')}, {it['license']}")
    save(db)
    (base / "broll").mkdir(exist_ok=True)
    (base / "broll" / "CREDITS.txt").write_text("\n".join(credits) + "\n")
    plan["scenes"] = S
    dst = Path(out_path) if out_path else plan_path
    dst.write_text(json.dumps(plan, indent=1)); print(dst)


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("search"); a.add_argument("query"); a.add_argument("-n", type=int, default=6); a.add_argument("--photos", action="store_true"); a.add_argument("--landscape", action="store_true")
    b = sp.add_parser("find"); b.add_argument("query")
    c = sp.add_parser("import"); c.add_argument("files", nargs="+"); c.add_argument("--tags", default="")
    sp.add_parser("list")
    d = sp.add_parser("resolve"); d.add_argument("plan"); d.add_argument("-o", "--out")
    x = ap.parse_args()
    db = load()
    if x.cmd == "search":
        online(db, x.query, x.n, x.photos, not x.landscape)
    elif x.cmd == "find":
        hits = sorted(db["items"], key=lambda i: score_local(i, x.query), reverse=True)
        for i in hits[:12]:
            if score_local(i, x.query) > 0:
                print(f"{i['id']:14s} {score_local(i, x.query):.2f} {i['kind']:5s} {i['duration']:5.1f}s {i['w']}x{i['h']}  {', '.join(i['tags'][:8])}")
    elif x.cmd == "import":
        tags = [t.strip() for t in x.tags.split(",") if t.strip()]
        for f in x.files:
            p = Path(f)
            for q in (sorted(p.glob("*")) if p.is_dir() else [p]):
                if q.suffix.lower() not in (".mp4", ".mov", ".m4v", ".webm", ".jpg", ".jpeg", ".png", ".webp"):
                    continue
                dst = LIB / "own" / q.name
                dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(q, dst)
                it = add_item(db, dst, tags=tags + words(q.stem), title=q.stem); print("  +", it["id"], q.name)
        save(db)
    elif x.cmd == "list":
        for i in db["items"]:
            print(f"{i['id']:14s} {i['provider']:8s} {i['kind']:5s} {i['duration']:5.1f}s {i['w']}x{i['h']}  {', '.join(i['tags'][:8])}")
        print(len(db["items"]), "items in", LIB)
    elif x.cmd == "resolve":
        resolve(x.plan, x.out)


if __name__ == "__main__":
    main()
