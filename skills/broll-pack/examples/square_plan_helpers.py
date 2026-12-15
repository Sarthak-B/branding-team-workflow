"""Plan helpers for Square Explainer (fast cut) reels.
A reel's builder (see examples/build_example.py) calls setup(slug), lists its shots, then build(...):
  -> src/reels/<slug>/editPlan.json  (what Remotion renders)
  -> work/<slug>/sfx.json            (the sound recipe the mixer lays over the untouched camera audio)
Assets live in public/reels/<slug>/: stills/ (page PNGs from page_record.mjs), demo/ (screen recordings), thumbs/, stock/, logos/."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = [1800, 2000]                       # page_record.mjs stills: 900x1000 viewport at 2x
GLITCH = {"type": "glitch", "dur": 0.22}
WIDE, PUNCH = 1.0, 1.13
FPS = 60
A = ST = SK = LG = TH = DM = ""
NEWS = set()                              # page names that are news headlines (they get a gentle 1.06 zoom, not a word zoom)
CROP = {}                                 # optional default crop per page name: [x, y, w, h] in source px


def setup(slug, fps=60, news=(), crops=None):
    """point the helpers at public/reels/<slug>/ and set the reel's frame rate (= the camera's)"""
    global A, ST, SK, LG, TH, DM, FPS
    A = f"reels/{slug}/"; ST, SK, LG, TH, DM = A + "stills/", A + "stock/", A + "logos/", A + "thumbs/", A + "demo/"
    FPS = fps; NEWS.update(news); CROP.update(crops or {})


def words(slug):
    return [(w["text"], w["start"]) for w in json.load(open(ROOT / f"src/reels/{slug}/transcript.json", encoding="utf-8"))["words"]]


def ov(comp, a, b, glitch=False, **props):
    o = {"component": comp, "layer": "broll" if glitch else "full", "start": round(a, 3), "end": round(b, 3), "props": props}
    if glitch: o["transitionIn"] = GLITCH
    return o


def kw(a, b, inAt, *lines, stagger=0.1, y=930):
    return ov("SqKeyword", a, b, inAt=inAt, stagger=stagger, x=540, y=y, lines=[{"text": t, "role": r} for r, t in lines])


def centre(a, b, text, at, **k):
    return ov("SqCenterWord", a, min(b, at + 1.0), text=text, inAt=at, **k)


def zoom_for(crop, w, marks, news):
    """build_v6 rule: one camera move per group of marks within 0.7 s, onto their union, capped 1.4x; news = gentle 1.06."""
    k = w / crop[2]; groups = []
    for m in sorted(marks, key=lambda m: m["in"]):
        x, y, rw, rh = m["rect"]
        if groups and m["in"] - groups[-1]["last"] < 0.7:
            g = groups[-1]; g.update(x0=min(g["x0"], x), y0=min(g["y0"], y), x1=max(g["x1"], x + rw), y1=max(g["y1"], y + rh), last=m["in"])
        else:
            groups.append({"at": m["in"], "last": m["in"], "x0": x, "y0": y, "x1": x + rw, "y1": y + rh})
    out = []
    for g in groups:
        z = 1.06 if news else max(1.12, min(1.4, 860 / max(1.0, (g["x1"] - g["x0"]) * k)))
        cx = crop[0] + crop[2] / 2 if news else (g["x0"] + g["x1"]) / 2; cy = (g["y0"] + g["y1"]) / 2
        hx, hy = crop[2] / (2 * z), crop[3] / (2 * z)
        out.append({"at": round(g["at"] - 0.1, 3), "x": round(min(max(cx, crop[0] + hx), crop[0] + crop[2] - hx)),
                    "y": round(min(max(cy, crop[1] + hy), crop[1] + crop[3] - hy)), "s": round(z, 2)})
    return out


def page(a, b, name, glitch=False, clip=False, tilt=0.0, zoom=False, crop=None, w=980, marks=(), **k):
    """a real page still. clip = torn paper clipping (tilted); zoom = camera lands on the marks (alternate pages only)."""
    crop = crop or CROP.get(name) or [0, 0, 1800, 1100]
    pr = dict(src=ST + name + ".png", sourceSize=PAGE, crop=crop, w=w, clipping=clip, marks=list(marks), **k)
    if clip: pr.update(tilt=tilt, captionTop=True)
    if zoom and marks: pr.update(zoom=zoom_for(crop, w, marks, name in NEWS), pushTo=1.0)
    else: pr["pushTo"] = 1.04
    return [ov("SqUIInsert", a, b, glitch, **pr)]


def M(at, rect, style=None):
    m = {"in": round(at, 3), "rect": rect}
    if style: m["style"] = style
    return m


def build(slug, title, dur, S):
    """S: [(id, start, end, kind, lambda a, b: [overlays])]; kind "wide" | "punch" puts his face (SqFace) under the overlays,
    None = the overlays fill the shot. Writes the plan + the SFX recipe and prints the pace / face share."""
    D = ROOT / "src/reels" / slug
    base = slug
    hi = words(base)
    segs, prev_face = [], PUNCH
    fr = lambda t: round(round(t * FPS) / FPS, 4)   # snap cuts to the frame grid: the loader rounds start and length separately,
    for sid, a, b, kind, mk in S:                 # so off-grid cuts left 1-frame gaps (bare camera flashes) between shots
        a, b = fr(a), fr(b)
        o = mk(a, b)
        if kind in ("wide", "punch"):
            p = PUNCH if kind == "punch" else WIDE
            fp = {"punch": p, "from": round(p + (prev_face - p) * 0.5, 3), "zoomDur": 0.9}
            if b - a > 2.5: fp["drift"] = 0.045
            o = [ov("SqFace", a, b, **fp)] + o
            prev_face = p
        elif kind == "hook":
            prev_face = WIDE
        segs.append({"id": sid, "start": a, "end": b, "spokenText": " ".join(t for t, s in hi if a <= s < b), "overlays": o})
    prev = 0.0
    for s in segs:
        assert abs(s["start"] - prev) < 0.002, (s["id"], s["start"], prev); prev = s["end"]
        assert s["end"] - s["start"] <= 6.0 + 1e-6, s["id"]
        for o in s["overlays"]: assert o["start"] >= s["start"] - 0.002 and o["end"] <= s["end"] + 0.002, (s["id"], o["component"])
    assert abs(prev - dur) < 0.002, prev
    meta = {"slug": slug, "title": title, "fps": FPS, "durationSec": dur, "video": A + "master.mp4", "voice": A + "voice.wav",
            "sqStage": "#4B4B4B", "sqCam": "push"}
    (D / "editPlan.json").write_text(json.dumps({"meta": meta, "segments": segs}, indent=1, ensure_ascii=False), encoding="utf-8")
    ev = sfx(segs)
    (ROOT / "work" / slug).mkdir(parents=True, exist_ok=True)
    (ROOT / "work" / slug / "sfx.json").write_text(json.dumps({"note": f"{slug}: Earshot SFX", "sfx": ev}, indent=1))
    face_t = sum(s["end"] - s["start"] for s in segs if s["overlays"][0]["component"] in ("SqFace", "SqHookCutout"))
    print("wrote", slug, len(segs), "shots,", len(ev), "sounds; face", round(100 * face_t / dur), "%; cut every", round(dur / len(segs), 2), "s")
    return segs


def sfx(segs):
    E = "public/sfx/"
    ev = []
    add = lambda f, at, v, why: ev.append({"file": E + f, "at": round(max(0.0, at), 3), "volume": v, "why": why})
    prev_face = False
    for s in segs:
        o = s["overlays"]; m = o[0]; c, pr, a = m["component"], m["props"], s["start"]
        is_face = c in ("SqFace", "SqHookCutout")
        if a > 0:
            if m.get("transitionIn"): add("glitch_short.wav", a - 0.03, 0.07, "glitch cut")
            elif not (is_face and prev_face): add("whoosh_fast.wav", a - 0.1, 0.05, "push-through")
        prev_face = is_face
        if c == "SqHookCutout":
            add("whoosh_fast.wav", 0.02, 0.12, "title from the left"); add("whoosh_soft.wav", 0.02, 0.105, "sub line from the right")
            add("slam.wav", pr["slamAt"] - 0.02, 0.15, "both hit the wall")
        elif c == "SqUIInsert":
            if pr.get("clipping"): add("swipe.wav", a + 0.02, 0.06, "paper lands"); add("pop.wav", a + 0.12, 0.035, "tape")
            for z in pr.get("zoom", []): add("whoosh_soft.wav", z["at"] - 0.2, 0.065, "camera zooms in")
            for mk in pr.get("marks", []): add("marker_short.wav", mk["in"], 0.06, "highlight")
            for q in pr.get("pointer", []):
                if q.get("click"): add("click.wav", q["at"], 0.08, "cursor click")
        elif c == "SqCounterStage":
            f0, f1 = pr["firstAt"], pr["thirdAt"] + 0.25
            for k in range(1, 17): add("tick.wav", f0 + (f1 - f0) * (1 - (1 - k / 17) ** (1 / 3)), 0.03, "counter tick")
            add("pop.wav", f1, 0.06, "count lands")
            if pr.get("stamp"): add("slam.wav", pr["stampAt"] + 0.1, 0.07, "stamp")
        elif c == "SqChipWall":
            for k in ("firstAt", "secondAt", "thirdAt", "fourthAt", "fifthAt", "sixthAt", "seventhAt", "eighthAt"):
                if pr[k] < 90: add("pop.wav", pr[k] - 0.03, 0.045, "chip")
        elif c == "SqDMPack":
            for i in range(3): add(f"key_{i % 3 + 1}.wav", pr["commentAt"] + i * 0.07, 0.045, "comment typing")
            add("pop.wav", pr["dmAt"], 0.06, "DM arrives"); add("click.wav", pr["doneAt"], 0.06, "delivered")
            for i in range(len(pr["items"])): add("pop.wav", pr["doneAt"] + 0.08 + i * 0.1, 0.04, "chip")
        elif c == "SqRoadmap":
            add("pop.wav", pr["headerAt"], 0.04, "header")
            for st in pr["steps"]: add("pop.wav", st["at"], 0.05, "step lands"); add("whoosh_soft.wav", st["at"] - 0.12, 0.04, "thumbnail slides in")
        elif c == "SqTileCarousel":
            for k in ("firstAt", "secondAt", "thirdAt", "fourthAt"):
                if pr.get(k, 99) < 90:
                    add("pop.wav", pr[k] - 0.05, 0.05, "tile")
                    for i in range(3): add(f"key_{i + 1}.wav", pr[k] + 0.06 + i * 0.06, 0.035, "label typing")
            if pr.get("zoomOutAt", 99) < 90: add("whoosh_soft.wav", pr["zoomOutAt"] - 0.05, 0.05, "zoom out to all tiles")
        elif c in ("SqScreenRec", "SqYouTube"):
            add("pop.wav", a + (pr.get("inAt", 0.0) if c == "SqYouTube" else 0.0) + 0.12, 0.04, "window lands")
            if c == "SqYouTube": add("click.wav", pr.get("inAt", a) + 0.12, 0.07, "play button")
        elif c == "SqConnect":
            for ap in pr["apps"]: add("pop.wav", ap["at"] - 0.04, 0.05, "app logo")
            add("pop.wav", pr["centreAt"], 0.045, "agent card"); add("whoosh_soft.wav", pr["connectAt"] - 0.05, 0.05, "lines connect")
        elif c == "SqChecklist":
            for k in ("firstAt", "secondAt", "thirdAt"):
                add("pop.wav", pr[k] - 0.03, 0.045, "item"); add("click.wav", pr[k] + 0.1, 0.05, "tick")
        elif c == "SqTypeFile":
            add("pop.wav", pr["folderAt"], 0.05, "folder"); add("pop.wav", pr["fileAt"], 0.05, "file")
            for i in range(3): add(f"key_{i + 1}.wav", pr["fileAt"] + 0.14 + i * 0.07, 0.045, "typing")
        elif c == "SqBRoll" and pr.get("label"):
            add("whoosh_soft.wav", pr["labelAt"] - 0.05, 0.035, "label")
        for x in o[1:]:
            if x["component"] == "SqCenterWord":
                add("slam.wav", x["props"]["inAt"], 0.075, "centre word: " + x["props"]["text"])
                if x["props"]["text"].lower() == "comment": add("rise.wav", x["props"]["inAt"] - 1.34, 0.06, "riser into the CTA")
    ev.sort(key=lambda e: e["at"])
    return ev


def rec(a, b, name, size, url, caption=None, at=0.0, credit=None, glitch=False, start=0.0, view=None):
    """a real screen recording (public/reels/<slug>/demo/<name>.mp4, H.264 at the reel's fps) in a browser window.
    size = the clip's [w, h]; view = [x, y, w, h] source-px region to show (crop into the UI that matters)."""
    return [ov("SqScreenRec", a, b, glitch, src=DM + name + ".mp4", srcSize=size, url=url, caption=caption, captionAt=at or a,
               credit=credit or f"Demo video: {url}", startSec=start, view=view)]


def yt(a, b, vid, title, channel, date):
    """a YouTube reference: thumbnails/<vid>.jpg (https://i.ytimg.com/vi/<vid>/maxresdefault.jpg) + title, channel, date"""
    return [ov("SqYouTube", a, b, thumb=TH + vid + ".jpg", title=title, channel=channel, date=date, inAt=a + 0.02)]
