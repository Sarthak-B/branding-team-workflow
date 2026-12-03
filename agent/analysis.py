"""Reference analysis: ranking, layout extraction, SB pose matching and headline writing.

Every Groq step has a deterministic fallback, so a rate-limit or bad reply degrades quality
instead of failing the run.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import groq_ai, imaging

LOG = print

FONT_STYLES = {"condensed", "heavy", "rounded", "serif", "handwritten"}
BG_TYPES = {"solid", "linear", "radial", "split", "photo"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _hex(v, default):
    if isinstance(v, str):
        v = v.strip()
        if re.fullmatch(r"#[0-9a-fA-F]{3}", v):
            v = "#" + "".join(c * 2 for c in v[1:])
        if HEX.match(v):
            return v.lower()
    return default


def _box(b, default):
    try:
        x, y, w, h = (float(b[k]) for k in ("x", "y", "w", "h"))
    except Exception:
        return dict(default)
    if max(x, y, w, h) > 1.5:  # model answered in percent
        x, y, w, h = x / 100, y / 100, w / 100, h / 100
    x, y = min(max(x, 0), 0.95), min(max(y, 0), 0.95)
    w, h = min(max(w, 0.05), 1 - x), min(max(h, 0.05), 1 - y)
    return {"x": x, "y": y, "w": w, "h": h}


def _overlap(a, b) -> float:
    ix = max(0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    iy = max(0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    return (ix * iy) / max(a["w"] * a["h"], 1e-6)


# ------------------------------------------------------------------ ranking
def rank_references(frames: list, idea: str) -> list[int]:
    order = list(range(len(frames)))
    if not groq_ai.available() or len(frames) <= 1:
        return order
    scores = {}
    for start in range(0, len(frames), groq_ai.MAX_IMAGES_PER_REQUEST):
        batch = frames[start:start + groq_ai.MAX_IMAGES_PER_REQUEST]
        prompt = (
            f"These are {len(batch)} YouTube thumbnail references, in order (index 0..{len(batch) - 1}).\n"
            f"Video idea: \"{idea}\"\n"
            "We will recreate ONE reference's layout with our own presenter photo and a new headline.\n"
            "Score each 0-10 for how well its layout suits this video: one clear presenter, a bold short headline, "
            "high contrast, readable at small size. Penalise layouts with several people, screenshots full of UI, "
            "or no clear headline area.\n"
            'Reply JSON only: {"scores":[{"i":0,"score":7.5}]}'
        )
        try:
            res = groq_ai.chat_json(prompt, images=batch)
            for s in res.get("scores", []):
                i = int(s.get("i", -1))
                if 0 <= i < len(batch):
                    scores[start + i] = float(s.get("score", 0))
        except Exception as e:
            LOG(f"AI ranking skipped for some references ({type(e).__name__}); keeping folder order")
    return sorted(order, key=lambda i: -scores.get(i, 5.0))


# ------------------------------------------------------------------ layout
LAYOUT_PROMPT = """You are a designer measuring a thumbnail / reel cover so it can be rebuilt exactly with a different presenter and headline.
Give every box as fractions of the full image: x,y = top-left corner, w,h = size, all between 0 and 1.

Reply JSON only, with this shape:
{
 "headline_box": {"x":0.52,"y":0.18,"w":0.44,"h":0.5},
 "text_align": "left|center|right",
 "lines": 2,
 "text_case": "upper|title",
 "font_style": "condensed|heavy|rounded|serif|handwritten",
 "text_color": "#ffffff",
 "highlight_color": "#ffd400",
 "text_stroke": true,
 "text_stroke_color": "#000000",
 "text_shadow": true,
 "text_bg_color": null,
 "background": {"type": "solid|linear|radial|split|photo", "colors": ["#1a1a2e", "#e94560"], "angle": 120},
 "subject": {"present": true, "x":0.02,"y":0.1,"w":0.42,"h":0.9, "pose": "pointing at the text", "expression": "shocked, mouth open",
             "framing": "head|chest|waist|full", "outline": true, "outline_color": "#ffffff"},
 "extras": [{"type": "arrow|circle|badge", "x":0.4,"y":0.3,"w":0.12,"h":0.2, "color": "#ff0000", "points": "left|right|up|down", "text": ""}]
}
Rules: headline_box covers ONLY the main headline words. text_bg_color is the colour of a box/strip behind the text, or null.
"photo" means the background is a real photo/scene. Include at most 3 extras, only clearly visible arrows, circles or badges/labels."""


def default_layout(subject: dict | None, pal: list[dict]) -> dict:
    vertical = imaging.H > imaging.W
    if vertical:  # reel cover: headline up top, presenter in the lower half
        subj = subject or {"x": 0.1, "y": 0.42, "w": 0.8, "h": 0.58, "touches_bottom": True}
        top_free = subj["y"] - 0.04
        hb = ({"x": 0.06, "y": 0.13, "w": 0.88, "h": max(0.18, min(0.3, top_free - 0.11))} if top_free > 0.25
              else {"x": 0.06, "y": 0.13, "w": 0.88, "h": 0.22})
        on_left = True
    else:
        subj = subject or {"x": 0.02, "y": 0.08, "w": 0.42, "h": 0.92, "touches_bottom": True}
        on_left = subj["x"] + subj["w"] / 2 < 0.5
        hb = ({"x": subj["x"] + subj["w"] + 0.03, "y": 0.16, "w": 0.0, "h": 0.6} if on_left
              else {"x": 0.05, "y": 0.16, "w": 0.0, "h": 0.6})
        hb["w"] = max(0.3, (0.96 - hb["x"]) if on_left else (subj["x"] - 0.08))
    colors = [p["hex"] for p in pal[:3]] or ["#141414", "#3a1c71"]
    return {
        "headline_box": hb, "text_align": "left", "lines": 2, "text_case": "upper",
        "font_style": "heavy", "text_color": "#ffffff", "highlight_color": "#ffd400", "text_stroke": True,
        "text_stroke_color": "#000000", "text_shadow": True, "text_bg_color": None,
        "background": {"type": "radial", "colors": colors, "angle": 120},
        "subject": {"present": True, **{k: subj[k] for k in ("x", "y", "w", "h")}, "pose": "", "expression": "",
                    "framing": "chest", "outline": False, "outline_color": "#ffffff"},
        "extras": [],
    }


def extract_layout(frame, idea: str) -> dict:
    subj = imaging.subject_box(frame)
    pal = imaging.palette(frame, subj["_alpha"] if subj else None)
    base = default_layout(subj, pal)
    raw = {}
    if groq_ai.available():
        try:
            raw = groq_ai.chat_json(LAYOUT_PROMPT, images=[frame], temperature=0.1)
        except Exception as e:
            LOG(f"AI couldn't read this reference's layout ({type(e).__name__}); using the measured layout")

    lay = dict(base)
    if raw:
        lay["headline_box"] = _box(raw.get("headline_box", {}), base["headline_box"])
        lay["text_align"] = raw.get("text_align") if raw.get("text_align") in ("left", "center", "right") else "left"
        try:
            lay["lines"] = max(1, min(4, int(raw.get("lines", 2))))
        except Exception:
            lay["lines"] = 2
        lay["text_case"] = "title" if str(raw.get("text_case", "")).lower().startswith("t") else "upper"
        fs = str(raw.get("font_style", "heavy")).lower()
        lay["font_style"] = fs if fs in FONT_STYLES else "heavy"
        lay["text_color"] = _hex(raw.get("text_color"), base["text_color"])
        lay["highlight_color"] = _hex(raw.get("highlight_color"), base["highlight_color"])
        lay["text_stroke"] = bool(raw.get("text_stroke", True))
        lay["text_stroke_color"] = _hex(raw.get("text_stroke_color"), "#000000")
        lay["text_shadow"] = bool(raw.get("text_shadow", True))
        lay["text_bg_color"] = _hex(raw.get("text_bg_color"), None) if raw.get("text_bg_color") else None
        bg = raw.get("background") or {}
        bg_type = str(bg.get("type", "radial")).lower()
        bg_colors = [c for c in (_hex(c, None) for c in (bg.get("colors") or [])) if c]
        lay["background"] = {
            "type": bg_type if bg_type in BG_TYPES else "radial",
            "colors": (bg_colors or base["background"]["colors"])[:3],
            "angle": float(bg.get("angle", 120) or 120),
        }
        s = raw.get("subject") or {}
        lay["subject"] = {
            "present": bool(s.get("present", True)),
            **_box(s, base["subject"]),
            "pose": str(s.get("pose", ""))[:140],
            "expression": str(s.get("expression", ""))[:100],
            "framing": s.get("framing") if s.get("framing") in ("head", "chest", "waist", "full") else "chest",
            "outline": bool(s.get("outline", False)),
            "outline_color": _hex(s.get("outline_color"), "#ffffff"),
        }
        extras = []
        for x in (raw.get("extras") or [])[:3]:
            t = str(x.get("type", "")).lower()
            if t in ("arrow", "circle", "badge"):
                extras.append({"type": t, **_box(x, {"x": 0.4, "y": 0.4, "w": 0.1, "h": 0.1}),
                               "color": _hex(x.get("color"), "#ff2d2d"),
                               "points": x.get("points") if x.get("points") in ("left", "right", "up", "down") else "left",
                               "text": str(x.get("text", ""))[:24]})
        lay["extras"] = extras

    # The measured person box (rembg) is more precise than the model's estimate.
    if subj:
        lay["subject"].update({k: subj[k] for k in ("x", "y", "w", "h")})
        lay["subject"]["present"] = True
        lay["subject"]["touches_bottom"] = subj["touches_bottom"]
    else:
        lay["subject"]["touches_bottom"] = lay["subject"]["y"] + lay["subject"]["h"] > 0.97

    # Keep the headline off the face: if they overlap a lot, move the text into the larger free side.
    if lay["subject"]["present"] and _overlap(lay["headline_box"], lay["subject"]) > 0.35:
        s, hb = lay["subject"], lay["headline_box"]
        if imaging.H > imaging.W:  # reel: move the text into the larger free band above or below the person
            above, below = s["y"] - 0.04, 0.96 - (s["y"] + s["h"])
            if above >= below and above > 0.12:
                hb.update(y=max(0.11, s["y"] - min(above, 0.3)), h=min(above, 0.3) - 0.01)
            elif below > 0.12:
                hb.update(y=s["y"] + s["h"] + 0.01, h=min(below, 0.3) - 0.01)
        else:
            left_free, right_free = s["x"] - 0.04, 0.96 - (s["x"] + s["w"])
            if right_free >= left_free and right_free > 0.22:
                hb.update(x=s["x"] + s["w"] + 0.02, w=right_free - 0.02)
            elif left_free > 0.22:
                hb.update(x=0.04, w=left_free - 0.02)
    lay["palette"] = pal
    lay["headline_luma"] = imaging.region_luma(frame, lay["headline_box"])
    return lay


# ------------------------------------------------------------------ SB matching
def describe_sb(photos: list[Path]) -> list[dict]:
    desc = [{"i": i, "pose": "", "expression": "", "framing": "chest", "gaze": ""} for i in range(len(photos))]
    if not groq_ai.available():
        return desc
    for start in range(0, len(photos), groq_ai.MAX_IMAGES_PER_REQUEST):
        batch = photos[start:start + groq_ai.MAX_IMAGES_PER_REQUEST]
        prompt = (
            f"{len(batch)} photos of the same presenter, in order (index 0..{len(batch) - 1}). Describe each briefly.\n"
            'Reply JSON only: {"photos":[{"i":0,"pose":"pointing right with one hand","expression":"excited smile",'
            '"framing":"head|chest|waist|full","gaze":"camera|left|right"}]}'
        )
        try:
            res = groq_ai.chat_json(prompt, images=batch)
            for p in res.get("photos", []):
                i = int(p.get("i", -1))
                if 0 <= i < len(batch):
                    desc[start + i].update({k: str(p.get(k, ""))[:100] for k in ("pose", "expression", "framing", "gaze")})
        except Exception as e:
            LOG(f"  SB photo description batch failed ({type(e).__name__})")
    return desc


def match_sb(layouts: list[dict], sb_desc: list[dict]) -> list[int]:
    n = len(sb_desc)
    fallback = [i % n for i in range(len(layouts))]
    if not groq_ai.available() or n <= 1:
        return fallback
    refs = [{"ref": i, "pose": l["subject"]["pose"], "expression": l["subject"]["expression"],
             "framing": l["subject"]["framing"], "faces": "left" if l["subject"]["x"] + l["subject"]["w"] / 2 < 0.5 else "right"}
            for i, l in enumerate(layouts)]
    prompt = (
        "Pick the presenter photo that best recreates each reference person's pose, expression and framing.\n"
        f"References: {refs}\nPresenter photos: {sb_desc}\n"
        "Prefer a different photo for each reference when the match is similar.\n"
        'Reply JSON only: {"matches":[{"ref":0,"sb":3}]}'
    )
    try:
        res = groq_ai.chat_json(prompt, temperature=0.1)
        out = list(fallback)
        for m in res.get("matches", []):
            r, s = int(m.get("ref", -1)), int(m.get("sb", -1))
            if 0 <= r < len(out) and 0 <= s < n:
                out[r] = s
        return out
    except Exception as e:
        LOG(f"  SB matching failed ({type(e).__name__}); rotating photos")
        return fallback


# ------------------------------------------------------------------ headlines
STYLE_HINTS = {
    "match-reference": "Match the energy of a typical high-CTR YouTube thumbnail.",
    "high-contrast": "Punchy and blunt; one strong claim.",
    "money-proof": "Lead with a concrete result or number (₹ amounts, days, sales) when the idea has one.",
    "curiosity": "Open a curiosity gap; hint at a secret or mistake without giving it away.",
}


def _fallback_headlines(idea: str, n: int) -> list[dict]:
    money = re.search(r"₹\s?[\d,.]+\s?(lakh|k|cr|crore)?", idea, re.I)
    words = [w for w in re.findall(r"[A-Za-z₹0-9]+", idea) if len(w) > 3][:3]
    key = (words[0] if words else "THIS").upper()
    pool = [
        {"text": f"{money.group(0).upper()} WITH 1 FUNNEL" if money else f"THE {key} SECRET", "highlight": "1 FUNNEL" if money else key},
        {"text": "STOP DOING THIS", "highlight": "THIS"},
        {"text": "NOBODY TELLS YOU THIS", "highlight": "THIS"},
        {"text": f"{key} IN 30 DAYS?", "highlight": "30 DAYS"},
    ]
    return [pool[i % len(pool)] for i in range(n)]


def write_headlines(idea: str, n: int, style: str, given: str, layouts: list[dict]) -> list[dict]:
    if given:
        return [{"text": given.strip(), "highlight": ""} for _ in range(n)]
    if not groq_ai.available():
        return _fallback_headlines(idea, n)
    shapes = [f"variant {i}: {l['lines']} line(s), {'UPPERCASE' if l['text_case'] == 'upper' else 'Title Case'}" for i, l in enumerate(layouts)]
    prompt = (
        "Write YouTube thumbnail headlines for FlexiFunnels (Indian funnel-building SaaS; presenter SB teaches "
        "coaches, creators and small businesses to sell online). Tone: confident, simple, results-focused, "
        "no clickbait lies, English (Indian audience; ₹ for money).\n"
        f"Video idea: \"{idea}\"\nStyle: {STYLE_HINTS.get(style, STYLE_HINTS['match-reference'])}\n"
        f"Write {n} DIFFERENT headlines, 2-5 words each, that complement (not repeat) the video title. {'; '.join(shapes)}.\n"
        "For each, choose 1-2 consecutive words to highlight in a contrast colour.\n"
        'Reply JSON only: {"headlines":[{"text":"₹1 LAKH WITH 1 FUNNEL","highlight":"1 FUNNEL"}]}'
    )
    try:
        res = groq_ai.chat_json(prompt, temperature=0.8)
        out = []
        for h in res.get("headlines", []):
            t = re.sub(r"\s+", " ", str(h.get("text", ""))).strip().strip('"')
            if 1 <= len(t.split()) <= 7:
                out.append({"text": t, "highlight": str(h.get("highlight", "")).strip()})
        if len(out) >= n:
            return out[:n]
        return (out + _fallback_headlines(idea, n))[:n]
    except Exception as e:
        LOG(f"  headline writing failed ({type(e).__name__}); using fallback headlines")
        return _fallback_headlines(idea, n)


# ------------------------------------------------------------------ angle headlines (reels)
def _fallback_angle(idea: str, angle: str) -> dict:
    money = re.search(r"₹\s?[\d,.]+\s?(lakh|k|cr|crore)?", idea, re.I)
    m = money.group(0).upper() if money else "₹1 LAKH"
    return {
        "money": {"text": f"{m} WITH 1 FUNNEL", "highlight": m},
        "hype": {"text": "THIS CHANGES EVERYTHING", "highlight": "EVERYTHING"},
        "curiosity": {"text": "NOBODY TELLS YOU THIS", "highlight": "THIS"},
        "authority": {"text": "WHAT I TEACH MY STUDENTS", "highlight": "MY STUDENTS"},
    }[angle]


def write_angle_headlines(idea: str, angles: list[str], briefs: dict, layouts: list[dict]) -> list[dict]:
    """One headline per angle (money, hype, curiosity, authority) for reel covers."""
    if not groq_ai.available():
        return [{**_fallback_angle(idea, a), "angle": a} for a in angles]
    spec = "\n".join(f'- "{a}": {briefs[a]}; fits {l["lines"]} line(s)' for a, l in zip(angles, layouts))
    prompt = (
        "Write Instagram Reel / YouTube Shorts cover headlines for FlexiFunnels (Indian funnel and website builder; "
        "presenter SB teaches coaches, creators and small businesses to sell online). Simple English an Indian audience "
        "reads instantly, ₹ for money, no false promises.\n"
        f"Reel topic: \"{idea or 'a FlexiFunnels reel about selling online with funnels'}\"\n"
        f"Write ONE headline per angle, 2-5 words each, all clearly different:\n{spec}\n"
        "For each, pick 1-2 consecutive words to highlight in colour.\n"
        'Reply JSON only: {"headlines":[{"angle":"money","text":"₹1 LAKH WITH 1 FUNNEL","highlight":"₹1 LAKH"}]}'
    )
    try:
        res = groq_ai.chat_json(prompt, temperature=0.8)
        got = {}
        for h in res.get("headlines", []):
            a = str(h.get("angle", "")).lower().strip()
            t = re.sub(r"\s+", " ", str(h.get("text", ""))).strip().strip('"')
            if a in angles and 1 <= len(t.split()) <= 7:
                got[a] = {"text": t, "highlight": str(h.get("highlight", "")).strip(), "angle": a}
        return [got.get(a) or {**_fallback_angle(idea, a), "angle": a} for a in angles]
    except Exception as e:
        LOG(f"AI headline writing failed ({type(e).__name__}); using fallback headlines")
        return [{**_fallback_angle(idea, a), "angle": a} for a in angles]
