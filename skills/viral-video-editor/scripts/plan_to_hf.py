#!/usr/bin/env python3
"""Compile an edit plan (plan.json) into a HyperFrames project, then check / preview / render it.

  python plan_to_hf.py plan.json -o project/                 # build the project (index.html + compositions/ + assets/)
  python plan_to_hf.py plan.json -o project/ --check         # + `hyperframes check` (lint, layout, contrast)
  python plan_to_hf.py plan.json -o project/ --render local  # + render MP4 on this machine (free)
  python plan_to_hf.py plan.json -o project/ --render cloud  # + render on HeyGen cloud (HEYGEN_API_KEY / auth login)

Every scene becomes its own sub-composition (compositions/sNN.html), so the result opens and edits in the
HyperFrames desktop app / Studio like a hand-made project. Captions live on one captions track, the voice is
one <audio>, the speaker is the ORIGINAL footage framed live around the face track.
Plan format: references/plan-schema.md (same plan as before, plus "type": "html" for agent-written scenes).
"""
import argparse, html, json, math, os, re, shutil, subprocess, sys
from pathlib import Path

SK = Path(__file__).resolve().parent.parent
HF = SK / "hf"
ICONS = json.loads((HF / "icons.json").read_text())
LOGOS = json.loads((HF / "logos.json").read_text())
W, H = 1080, 1920
E = html.escape


# ------------------------------------------------------------------ themes
def hexa(h, a):
    h = h.lstrip("#"); n = int(h, 16)
    return f"rgba({(n >> 16) & 255},{(n >> 8) & 255},{n & 255},{a})"


def theme(t, mode=None):
    t = dict(t or {})
    style = t.get("style", "kallaway")
    if style == "premium":
        v, d, wh, bl = t.get("vibrant", "#F2E186"), t.get("deep", "#8E4A2B"), t.get("white", "#F6EBE2"), t.get("black", "#15110E")
        light = (mode or t.get("mode")) == "light"
        return dict(style="premium", mode="light" if light else "dark", bg=wh if light else bl, fg=bl if light else wh,
                    muted=hexa(bl if light else wh, .55), accent=d if light else v, deep=d, glow=hexa(v, .45),
                    card="#FFFFFF" if light else "#1F1A16", border=hexa("#000000" if light else "#ffffff", .1),
                    sans="Urbanist", serif="Instrument Serif", display="Bodoni Moda", good=v)
    acc = t.get("accent", "#E5172F")
    light = (mode or t.get("mode")) == "light"
    return dict(style="kallaway", mode="light" if light else "dark", bg="#EDEDEC" if light else "#050505", fg="#0B0B0C" if light else "#FFFFFF",
                muted="#6E6E73" if light else "#8C8C93", accent=acc, deep=t.get("accentDeep", "#7A0A16"), glow=hexa(acc, .55),
                card="#FFFFFF" if light else "#111114", border="rgba(0,0,0,.10)" if light else "rgba(255,255,255,.13)",
                sans="Inter Tight", serif="Instrument Serif", display="Inter Tight", good=t.get("good", "#2BD96B"))


FONTFACE = """
@font-face{font-family:'Inter Tight';src:url('assets/fonts/inter-tight-latin-500-normal.woff2');font-weight:500}
@font-face{font-family:'Inter Tight';src:url('assets/fonts/inter-tight-latin-600-normal.woff2');font-weight:600}
@font-face{font-family:'Inter Tight';src:url('assets/fonts/inter-tight-latin-700-normal.woff2');font-weight:700}
@font-face{font-family:'Inter Tight';src:url('assets/fonts/inter-tight-latin-800-normal.woff2');font-weight:800}
@font-face{font-family:'Instrument Serif';src:url('assets/fonts/instrument-serif-latin-400-normal.woff2');font-weight:400}
@font-face{font-family:'Instrument Serif';src:url('assets/fonts/instrument-serif-latin-400-italic.woff2');font-weight:400;font-style:italic}
@font-face{font-family:'Urbanist';src:url('assets/fonts/urbanist-latin-300-normal.woff2');font-weight:300}
@font-face{font-family:'Urbanist';src:url('assets/fonts/urbanist-latin-400-normal.woff2');font-weight:400}
@font-face{font-family:'Urbanist';src:url('assets/fonts/urbanist-latin-700-normal.woff2');font-weight:700}
@font-face{font-family:'Bodoni Moda';src:url('assets/fonts/bodoni-moda-latin-400-normal.woff2');font-weight:400}
@font-face{font-family:'Bodoni Moda';src:url('assets/fonts/bodoni-moda-latin-700-normal.woff2');font-weight:700}
"""


def icon(name, size, color, stroke=1.8, glow=None):
    inner = ICONS.get(name, ICONS.get("sparkles", ""))
    f = f"filter:drop-shadow(0 0 8px {glow}) drop-shadow(0 0 22px {glow});" if glow else ""
    return (f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="{color}" stroke-width="{stroke}" '
            f'stroke-linecap="round" stroke-linejoin="round" style="{f}">{inner}</svg>')


def logo(name, size):
    l = LOGOS.get(name.lower().replace(" ", ""))
    if not l:
        return icon("sparkles", size * .6, "#111")
    return (f'<div style="width:{size}px;height:{size}px;border-radius:{size*.26:.0f}px;background:#fff;display:flex;align-items:center;justify-content:center;'
            f'box-shadow:0 12px 30px rgba(0,0,0,.45)"><svg viewBox="0 0 24 24" width="{size*.58:.0f}" height="{size*.58:.0f}"><path fill="#{l["hex"]}" d="{l["path"]}"/></svg></div>')


# ------------------------------------------------------------------ scene builder
class S:
    """Collects markup, css and timeline lines for one scene composition."""
    def __init__(self, sid, th, dur):
        self.id, self.th, self.dur = sid, th, dur
        self.html, self.css, self.js = [], [], []
        self.n = 0

    def uid(self, k="e"):
        self.n += 1
        return f"{self.id}-{k}{self.n}"

    def tw(self, sel, frm, to, at, dur=.45, ease="power3.out"):
        to = dict(to, duration=round(dur, 3), ease=ease)
        self.js.append(f"tl.fromTo({json.dumps(sel)},{json.dumps(frm)},{json.dumps(to)},{at:.3f});")

    def rise(self, sel, at, d=.45, dist=50):
        self.tw(sel, {"opacity": 0, "y": dist, "filter": "blur(10px)"}, {"opacity": 1, "y": 0, "filter": "blur(0px)"}, at, d)

    def pop(self, sel, at, d=.45):
        self.tw(sel, {"opacity": 0, "scale": .55}, {"opacity": 1, "scale": 1}, at, d, "back.out(1.6)")

    def left(self, sel, at, d=.45):
        self.tw(sel, {"opacity": 0, "x": -140}, {"opacity": 1, "x": 0}, at, d)

    def blur_in(self, sel, at, d=.5):
        self.tw(sel, {"opacity": 0, "scale": 1.15, "filter": "blur(22px)"}, {"opacity": 1, "scale": 1, "filter": "blur(0px)"}, at, d)

    def count(self, el_id, frm, to, at, d, prefix="", suffix="", dec=0):
        self.js.append(f"(function(){{const o={{v:{frm}}};const el=document.getElementById({json.dumps(el_id)});"
                       f"tl.fromTo(o,{{v:{frm}}},{{v:{to},duration:{d:.3f},ease:'power3.out',onUpdate(){{el.textContent={json.dumps(prefix)}+"
                       f"o.v.toLocaleString('en-US',{{minimumFractionDigits:{dec},maximumFractionDigits:{dec}}})+{json.dumps(suffix)}}}}},{at:.3f});}})();")


def k(scene_dur):  # short beats play their entrances faster
    return max(.45, min(1, scene_dur / 1.6))


# ------------------------------------------------------------------ framing (face track → video placement)
def face_at(track, t, fallback_y=.35):
    if not track or not track.get("pts"):
        return .5, fallback_y, .13
    P, r = track["pts"], track["rate"]
    i = min(len(P) - 2, max(0, int(t * r))); a, b = P[i], P[min(i + 1, len(P) - 1)]
    q = min(1, max(0, t * r - i))
    return tuple(a[j] + (b[j] - a[j]) * q for j in (1, 2, 3))


SHOTS = {"full": (.34, .5, .40), "hook": (.40, .5, .45), "panel": (.27, .5, .42), "cutout": (.36, .5, .47)}


def framing(ctx, shot, bw, bh, t, zoom=1.0):
    vw, vh = ctx["vw"], ctx["vh"]
    cx, cy, fw = face_at(ctx["track"], t)
    fwT, tx, ty = SHOTS[shot]
    cover = max(bw / vw, bh / vh)
    s = ((fwT * bw) / (fw * vw) if shot == "cutout" else max(cover, (fwT * bw) / (fw * vw))) * zoom
    w, h = vw * s, vh * s
    if shot == "cutout":
        left = tx * bw - cx * w; top = max(bh - h, ty * bh - cy * h)
    else:
        left = min(0, max(bw - w, tx * bw - cx * w)); top = min(0, max(bh - h, ty * bh - cy * h))
    return left, top, w, h


def speaker(sc, ctx, shot, bw, bh, start, dur, zoom=1.0, src_key="aroll", extra=""):
    """A framed, frame-synced copy of the A-roll (or its cut-out) that follows the face during the scene."""
    l0, t0, w, h = framing(ctx, shot, bw, bh, start, zoom)
    cam = sc.uid("cam"); vid = sc.uid("v")
    file = ctx["files"][src_key]
    sc.html.append(f'<div id="{cam}" style="position:absolute;left:{l0:.1f}px;top:{t0:.1f}px;width:{w:.1f}px;height:{h:.1f}px">'
                   f'<video id="{vid}" class="clip" data-start="0" data-duration="{dur:.3f}" data-media-start="{start:.3f}" muted playsinline '
                   f'src="{file}" style="position:absolute;left:0;top:0;width:100%;height:100%" {extra}></video></div>')
    # follow the face: keyframes every 0.5 s (transform on the untimed wrapper)
    if ctx["track"] and dur > .6:
        steps = max(1, int(dur / .5))
        for i in range(1, steps + 1):
            t = start + dur * i / steps
            l, tp, _, _ = framing(ctx, shot, bw, bh, t, zoom)
            sc.js.append(f'tl.to("#{cam}",{{x:{l - l0:.1f},y:{tp - t0:.1f},duration:{dur / steps:.3f},ease:"none"}},{dur * (i - 1) / steps:.3f});')
    return cam


# ------------------------------------------------------------------ text
def parse_markup(s):
    lines = []
    for line in re.split(r"\||\n", s):
        toks = []
        for m in re.finditer(r"\*([^*]+)\*|\[([^\]]+)\]|([^*\[]+)", line):
            if m.group(1): toks.append(("i", m.group(1)))
            elif m.group(2): toks.append(("b", m.group(2)))
            elif m.group(3).strip(): toks.append(("t", m.group(3).strip()))
        lines.append(toks)
    return lines


def ktitle(sc, text, top=250, size=80, underline=None, at=0.0):
    th = sc.th; lines = parse_markup(text); kk = k(sc.dur)
    ul = underline if underline is not None else "[" not in text
    tid = sc.uid("title"); out = []; wi = 0
    for li, toks in enumerate(lines):
        parts = []
        for kind, txt in toks:
            words = []
            for w in txt.split():
                wid = sc.uid("w"); words.append(f'<span id="{wid}" class="w">{E(w)}</span>')
                sc.rise(f"#{wid}", at + (.05 + .035 * wi) * kk, .4 * kk, 18); wi += 1
            inner = " ".join(words)
            if kind == "i":
                c = "#FF3B4E" if th["accent"].upper() == "#E5172F" and th["mode"] == "dark" else th["accent"]
                parts.append(f'<span style="font-family:\'{th["serif"]}\';font-style:italic;font-weight:400;font-size:1.08em;color:{c}">{inner}</span>')
            elif kind == "b":
                bid = sc.uid("box")
                parts.append(f'<span style="position:relative;display:inline-block;padding:2px 14px 6px;margin:0 6px">'
                             f'<span id="{bid}" style="position:absolute;inset:0;background:{th["accent"]};border-radius:6px;transform-origin:left center;box-shadow:0 0 34px {th["glow"]}"></span>'
                             f'<span style="position:relative;color:#fff">{inner}</span></span>')
                sc.tw(f"#{bid}", {"scaleX": 0}, {"scaleX": 1}, at, .28 * kk, "power2.out")
            else:
                parts.append(inner)
        fs = size * (1.08 if li == len(lines) - 1 and len(lines) > 1 else 1)
        out.append(f'<div style="font-size:{fs:.0f}px;white-space:nowrap">{" ".join(parts)}</div>')
    uline = ""
    if ul:
        uid = sc.uid("ul")
        uline = f'<div id="{uid}" style="position:absolute;left:-6px;right:-6px;bottom:-14px;height:5px;border-radius:5px;background:{th["accent"]};transform-origin:left center;box-shadow:0 0 18px {th["glow"]}"></div>'
        sc.tw(f"#{uid}", {"scaleX": 0}, {"scaleX": 1}, at + .25 * kk, .45 * kk, "power2.inOut")
    sc.html.append(f'<div id="{tid}" style="position:absolute;top:{top}px;left:60px;right:60px;text-align:center;font-family:\'{th["sans"]}\';font-weight:700;'
                   f'color:{th["fg"]};line-height:1.02;letter-spacing:-.035em"><div style="display:inline-block;position:relative">{"".join(out)}{uline}</div></div>')


def trio(sc, ctx, text, special, top, scene_start, size=42, sp_size=92, serif=False, color="#fff"):
    """Premium caption: light lead-in / SPECIAL big in accent / light tail, each word revealed when spoken."""
    th = sc.th
    i = text.lower().find((special or "").lower()) if special else -1
    a, b, c = (text[:i].strip(), text[i:i + len(special)], text[i + len(special):].strip()) if i >= 0 else (text, "", "")
    words = ctx["words"]
    def when(w, idx):
        cl = re.sub(r"[^\w]", "", w.lower())
        for x in words:
            if scene_start - .3 <= x["s"] < scene_start + 8 and re.sub(r"[^\w]", "", x["w"].lower()) == cl:
                return max(0, x["s"] - scene_start - .05)
        return idx * .08
    n = [0]
    def line(txt, style):
        spans = []
        for w in txt.split():
            wid = sc.uid("t"); spans.append(f'<span id="{wid}" class="w">{E(w)}</span>')
            sc.rise(f"#{wid}", when(w, n[0]), .35, 14); n[0] += 1
        return f'<div style="{style}">{" ".join(spans)}</div>'
    parts = []
    if a: parts.append(line(a, f"font-size:{size}px;font-weight:300"))
    if b:
        fam = f"font-family:'{th['serif']}';font-style:italic;font-weight:400" if serif else "font-weight:700"
        parts.append(line(b, f"font-size:{sp_size}px;{fam};color:{th['accent']};letter-spacing:-.03em;margin:4px 0 6px"))
    if c: parts.append(line(c, f"font-size:{size}px;font-weight:300;text-align:right;padding-right:120px"))
    sc.html.append(f'<div style="position:absolute;top:{top}px;left:80px;right:80px;text-align:center;font-family:\'{th["sans"]}\';color:{color};'
                   f'text-shadow:0 4px 28px rgba(0,0,0,.55);line-height:1.05">{"".join(parts)}</div>')


# ------------------------------------------------------------------ backgrounds
def bg_kallaway(sc, glow=True, glow_y=36):
    th = sc.th
    if th["mode"] == "light":
        sc.html.append(f'<div style="position:absolute;inset:0;background:{th["bg"]}"></div>'
                       '<div style="position:absolute;inset:0;background-image:radial-gradient(rgba(0,0,0,.13) 1.2px,transparent 1.6px);background-size:12px 12px;opacity:.55"></div>'
                       '<div style="position:absolute;inset:0;background-image:linear-gradient(rgba(0,0,0,.06) 1.5px,transparent 1.5px),linear-gradient(90deg,rgba(0,0,0,.06) 1.5px,transparent 1.5px);'
                       'background-size:96px 96px;-webkit-mask-image:radial-gradient(ellipse 58% 42% at 50% 45%,transparent 25%,#000 90%)"></div>')
        return
    g = f'<div style="position:absolute;inset:0;background:radial-gradient(ellipse 62% 30% at 50% {glow_y}%,{hexa(th["accent"], .3)} 0%,transparent 70%)"></div>' if glow else ""
    sc.html.append(f'<div style="position:absolute;inset:0;background:{th["bg"]}"></div>'
                   '<div style="position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.075) 1.3px,transparent 1.7px);background-size:22px 22px"></div>'
                   f'{g}<div style="position:absolute;inset:0;background:radial-gradient(ellipse 85% 70% at 50% 42%,transparent 40%,rgba(0,0,0,.92) 100%)"></div>')


def bg_premium(sc):
    th = sc.th
    sc.html.append(f'<div style="position:absolute;inset:0;background:{th["bg"]}"></div>'
                   f'<div style="position:absolute;inset:0;background:radial-gradient(ellipse 75% 45% at 50% 35%,{hexa(th["deep"], .12 if th["mode"] == "light" else .35)} 0%,transparent 70%)"></div>'
                   f'<div style="position:absolute;inset:0;background:radial-gradient(ellipse 90% 75% at 50% 45%,transparent 45%,{"rgba(80,50,30,.18)" if th["mode"] == "light" else "rgba(0,0,0,.8)"} 100%)"></div>')


# ------------------------------------------------------------------ visuals (box: top, height)
def media_tag(sc, ctx, file, dur, style, fit="cover", grade=None, mstart=0.0, rate=1.0):
    if not file:
        return ""
    f = ctx["asset"](file)
    if not f:
        return ""
    g = f" data-color-grading='{json.dumps(grade)}'" if grade else ""
    if re.search(r"\.(mp4|mov|webm|m4v)$", f, re.I):
        vid = sc.uid("m")
        tm = (f' data-media-start="{float(mstart):.3f}"' if mstart else "") + (f' data-playback-rate="{float(rate):.3f}"' if rate and abs(float(rate) - 1) > .001 else "")
        return f'<video id="{vid}" class="clip" data-start="0" data-duration="{dur:.3f}"{tm} muted playsinline src="{f}"{g} style="{style};object-fit:{fit}"></video>'
    return f'<img src="{f}"{g} style="{style};object-fit:{fit}" alt="">'


def V_image(sc, ctx, p, top, bh):
    th = sc.th; w, h = p.get("w", 880), min(bh - 40, p.get("h", 560)); wid = sc.uid("img")
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
                   f'<div id="{wid}" style="width:{w}px;height:{h}px;border-radius:20px;overflow:hidden;border:1.5px solid {th["border"]};background:{th["card"]};'
                   f'box-shadow:0 30px 80px rgba(0,0,0,.7)">{media_tag(sc, ctx, p.get("src"), sc.dur, "width:100%;height:100%;display:block", p.get("fit", "cover"))}</div></div>')
    sc.pop(f"#{wid}", .05)


def V_phone(sc, ctx, p, top, bh):
    h = min(bh - 30, p.get("h", 820)); w = h * .49; pid = sc.uid("ph")
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
                   f'<div id="{pid}" style="position:relative;width:{w:.0f}px;height:{h:.0f}px;border-radius:{h*.09:.0f}px;background:#0a0a0a;padding:{h*.017:.0f}px;'
                   f'box-shadow:0 40px 100px rgba(0,0,0,.65),inset 0 0 0 2px rgba(255,255,255,.14)"><div style="width:100%;height:100%;border-radius:{h*.075:.0f}px;overflow:hidden;background:#1a1a1a">'
                   f'{media_tag(sc, ctx, p.get("src"), sc.dur, "width:100%;height:100%;display:block")}</div>'
                   f'<div style="position:absolute;top:{h*.03:.0f}px;left:50%;width:{w*.3:.0f}px;margin-left:{-w*.15:.0f}px;height:{h*.032:.0f}px;border-radius:99px;background:#000"></div></div></div>')
    sc.rise(f"#{pid}", .05, .55, 160)


def V_list(sc, ctx, p, top, bh):
    th = sc.th; items = p.get("items", []); n = max(1, len(items)); rh = min(140, (bh - 60) / n - 24); kk = k(sc.dur)
    rows = []
    for i, it in enumerate(items):
        on = p.get("active") == "all" or p.get("active") == i; rid = sc.uid("row")
        bg1, bg2 = ("#26262A", "#141416") if th["mode"] == "dark" else ("#fff", "#F1F1F1")
        rows.append(f'<div id="{rid}" style="width:960px;height:{rh:.0f}px;display:flex;border-radius:14px;overflow:hidden;background:linear-gradient(180deg,{bg1},{bg2});'
                    f'border:1.5px solid {th["accent"] if on else th["border"]};box-shadow:{"0 0 40px " + th["glow"] if on else "0 18px 40px rgba(0,0,0,.4)"}">'
                    f'<div style="width:{rh*.9:.0f}px;background:linear-gradient(180deg,{th["accent"]},{th["deep"]});color:#fff;font-weight:800;font-size:{rh*.36:.0f}px;display:flex;align-items:center;justify-content:center">{i+1:02d}</div>'
                    f'<div style="flex:1;display:flex;align-items:center;padding:0 30px;font-weight:700;font-size:{rh*.36:.0f}px;color:{th["fg"]};letter-spacing:-.02em">{E(str(it))}</div></div>')
        sc.left(f"#{rid}", (.08 + i * p.get("step", .16)) * kk, .4 * kk)
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:22px;font-family:\'{th["sans"]}\'">{"".join(rows)}</div>')


def V_funnel(sc, ctx, p, top, bh):
    th = sc.th; items = p.get("items", []); n = max(1, len(items)); seg = min(110, (bh - 230) / n); gap, w0 = 10, 820; sh = 520 / n; kk = k(sc.dur)
    gid = sc.uid("fg"); paths = []; labels = []
    for i, it in enumerate(items):
        a, b, y = w0 - i * sh, w0 - (i + 1) * sh, 40 + i * (seg + gap); x = W / 2
        d = f"M{x-a/2:.0f},{y:.0f} L{x+a/2:.0f},{y:.0f} L{x+b/2:.0f},{y+seg:.0f} L{x-b/2:.0f},{y+seg:.0f} Z"
        g = sc.uid("seg")
        paths.append(f'<g id="{g}"><path d="{d}" fill="{th["accent"]}" filter="url(#{gid}-bl)" opacity=".55"/><path d="{d}" fill="url(#{gid})" stroke="rgba(255,255,255,.35)" stroke-width="1.5"/><path d="{d}" fill="url(#{gid}-h)"/></g>')
        labels.append(f'<div style="position:absolute;left:0;right:0;top:{y:.0f}px;height:{seg:.0f}px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:{min(44, seg*.38):.0f}px;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.5)">{E(str(it))}</div>')
        sc.tw(f"#{g}", {"opacity": 0, "y": -40}, {"opacity": 1, "y": 0}, (.06 + i * .12) * kk, .45 * kk, "back.out(1.4)")
    badge = ""
    if p.get("badge"):
        y = 40 + n * (seg + gap) + 70; bid = sc.uid("badge")
        badge = (f'<div id="{bid}" style="position:absolute;left:{W/2-95:.0f}px;top:{y-95:.0f}px;width:190px;height:190px;border-radius:50%;background:radial-gradient(circle at 40% 35%,{th["accent"]},{th["deep"]} 70%);'
                 f'border:3px solid rgba(255,255,255,.35);box-shadow:0 0 70px {th["glow"]};display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:30px;text-align:center;padding:18px;line-height:1">{E(p["badge"])}</div>')
        sc.pop(f"#{bid}", (.15 + n * .12) * kk)
    sc.html.append(f'<div style="position:absolute;left:0;top:{top}px;width:{W}px;height:{bh}px;font-family:\'{th["sans"]}\'">'
                   f'<svg width="{W}" height="{bh}" style="position:absolute;inset:0;overflow:visible"><defs>'
                   f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{th["accent"]}"/><stop offset=".55" stop-color="{th["deep"]}"/><stop offset="1" stop-color="{th["accent"]}"/></linearGradient>'
                   f'<linearGradient id="{gid}-h" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".25" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                   f'<filter id="{gid}-bl"><feGaussianBlur stdDeviation="14"/></filter></defs>{"".join(paths)}</svg>{"".join(labels)}{badge}</div>')


def V_counter(sc, ctx, p, top, bh):
    th = sc.th; nid = sc.uid("num"); wid = sc.uid("cnt")
    lab = ""
    if p.get("label"):
        lid = sc.uid("lab"); lab = f'<div style="margin-top:28px"><span id="{lid}" style="display:inline-block;background:{th["accent"]};color:#fff;font-weight:700;font-size:30px;padding:7px 18px;border-radius:8px;box-shadow:0 0 26px {th["glow"]}">{E(p["label"])}</span></div>'
        sc.rise(f"#{lid}", .25)
    topl = f'<div style="font-weight:600;font-size:38px;color:{th["muted"]};margin-bottom:10px">{E(p["top"])}</div>' if p.get("top") else ""
    sc.html.append(f'<div id="{wid}" style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">{topl}'
                   f'<div id="{nid}" style="font-weight:800;font-size:{p.get("size", 210)}px;letter-spacing:-.05em;line-height:1;color:{th["fg"]};text-shadow:0 0 50px {th["glow"]},0 0 120px {hexa(th["accent"], .35)}">{p.get("prefix","")}{p.get("from",0)}{p.get("suffix","")}</div>{lab}</div>')
    sc.blur_in(f"#{nid}", 0)
    sc.count(nid, p.get("from", 0), p.get("to", 100), .05, p.get("countDur", 1.0), p.get("prefix", ""), p.get("suffix", ""), p.get("dec", 0))


def V_linegraph(sc, ctx, p, top, bh):
    th = sc.th; pts = p.get("points", [1, 1.3, 1.1, 2, 2.6, 3.9, 5.2, 8]); w, gh, pad = 880, 420, 30
    mx, mn = max(pts), min(pts); col = p.get("color", th["good"])
    xy = [(pad + i / (len(pts) - 1) * (w - 2 * pad), gh - (v - mn) / ((mx - mn) or 1) * (gh - 40) - 10) for i, v in enumerate(pts)]
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    cid, lid, aid, vid = sc.uid("card"), sc.uid("line"), sc.uid("area"), sc.uid("val")
    val = f'<div id="{vid}" style="font-size:84px;font-weight:700;color:{th["fg"]};letter-spacing:-.03em">{p.get("prefix","")}0{p.get("suffix","")}</div>' if p.get("value") is not None else ""
    lab = f'<div style="font-size:28px;color:{th["muted"]};font-weight:500">{E(p["label"])}</div>' if p.get("label") else ""
    card_bg = "linear-gradient(180deg,#151518,#0C0C0E)" if th["mode"] == "dark" else "#fff"
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">'
                   f'<div id="{cid}" style="width:{w+60}px;padding:30px;border-radius:22px;background:{card_bg};border:1.5px solid {th["border"]};box-shadow:0 40px 90px rgba(0,0,0,.55)">{lab}{val}'
                   f'<svg width="{w}" height="{gh}" style="overflow:visible;margin-top:10px">'
                   + "".join(f'<line x1="{pad}" x2="{w-pad}" y1="{10+i*(gh-20)/3:.0f}" y2="{10+i*(gh-20)/3:.0f}" stroke="{th["border"]}"/>' for i in range(4))
                   + f'<path id="{aid}" d="{d} L{xy[-1][0]:.1f},{gh} L{pad},{gh} Z" fill="{hexa(col, .25)}"/>'
                   f'<path id="{lid}" d="{d}" pathLength="1" stroke-dasharray="1" fill="none" stroke="{col}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 0 8px {col})"/></svg></div></div>')
    sc.rise(f"#{cid}", 0)
    sc.tw(f"#{lid}", {"strokeDashoffset": 1}, {"strokeDashoffset": 0}, .25, p.get("drawDur", 1.0), "power2.inOut")
    sc.tw(f"#{aid}", {"opacity": 0}, {"opacity": 1}, .6, .6)
    if p.get("value") is not None:
        sc.count(vid, p.get("from", 0), p["value"], .25, p.get("drawDur", 1.0), p.get("prefix", ""), p.get("suffix", ""), p.get("dec", 0))


def V_bars(sc, ctx, p, top, bh):
    th = sc.th; vals = p.get("values", [3, 5, 8]); n = len(vals); mx = max(vals) or 1; bw = min(150, 700 / n - 40); gap = 60
    x0 = (W - (n * bw + (n - 1) * gap)) / 2; base = bh - 90; out = []
    for i, v in enumerate(vals):
        hot = p.get("active", n - 1) == i; bhgt = v / mx * (base - 160); b = sc.uid("bar"); num = sc.uid("bn")
        out.append(f'<div id="{b}" style="position:absolute;left:{x0+i*(bw+gap):.0f}px;top:{base-bhgt:.0f}px;width:{bw:.0f}px;height:{bhgt:.0f}px;border-radius:8px 8px 0 0;transform-origin:bottom center;'
                   f'background:{"linear-gradient(180deg," + th["accent"] + "," + th["deep"] + ")" if hot else "linear-gradient(180deg,#E8E8EA,#5A5A60)"};{"box-shadow:0 0 50px " + th["glow"] if hot else ""}"></div>'
                   f'<div id="{num}" style="position:absolute;left:{x0+i*(bw+gap)-40:.0f}px;width:{bw+80:.0f}px;top:{base-bhgt-70:.0f}px;text-align:center;font-weight:800;font-size:44px;color:{th["accent"] if hot else th["fg"]}">{p.get("prefix","")}0{p.get("suffix","")}</div>'
                   + (f'<div style="position:absolute;left:{x0+i*(bw+gap)-40:.0f}px;width:{bw+80:.0f}px;top:{base+18:.0f}px;text-align:center;font-weight:700;font-size:30px;color:{th["fg"]}">{E(p["labels"][i])}</div>' if p.get("labels") and i < len(p["labels"]) else ""))
        sc.tw(f"#{b}", {"scaleY": 0}, {"scaleY": 1}, .12 + i * .12, .6, "power3.out")
        sc.count(num, 0, v, .12 + i * .12, .6, p.get("prefix", ""), p.get("suffix", ""))
    sc.html.append(f'<div style="position:absolute;left:0;top:{top}px;width:{W}px;height:{bh}px;font-family:\'{th["sans"]}\'">'
                   f'<div style="position:absolute;left:{x0-40:.0f}px;width:{n*bw+(n-1)*gap+80:.0f}px;top:{base}px;height:3px;background:{th["fg"]};opacity:.6"></div>{"".join(out)}</div>')


def V_selector(sc, ctx, p, top, bh):
    th = sc.th; opts = p.get("options", []); cols = p.get("cols", 2 if len(opts) > 3 else 1); rows = math.ceil(len(opts) / cols)
    gw, gh, gap = (920 if cols == 1 else 460), 140, 28; sel, at = p.get("selected", 0), p.get("select_at", .7); out = []
    for i, o in enumerate(opts):
        o = {"label": o} if isinstance(o, str) else o
        x = (W - (cols * gw + (cols - 1) * gap)) / 2 + (i % cols) * (gw + gap); y = (bh - (rows * gh + (rows - 1) * gap)) / 2 + (i // cols) * (gh + gap)
        oid, hid = sc.uid("opt"), sc.uid("hl")
        ic = icon(o["icon"], 50, th["fg"]) if o.get("icon") else (logo(o["logo"], 70) if o.get("logo") else "")
        out.append(f'<div id="{oid}" style="position:absolute;left:{x:.0f}px;top:{y:.0f}px;width:{gw}px;height:{gh}px;border-radius:18px;background:{th["card"]};border:2px solid {th["border"]};'
                   f'display:flex;align-items:center;gap:20px;padding:0 28px;font-weight:700;font-size:40px;color:{th["fg"]}">{ic}<span>{E(o["label"])}</span>'
                   f'<div id="{hid}" style="position:absolute;inset:-2px;border-radius:18px;border:3px solid {th["accent"]};box-shadow:0 0 70px {th["glow"]};opacity:0"></div></div>')
        sc.pop(f"#{oid}", .05 + i * .07, .4)
        if i == sel: sc.tw(f"#{hid}", {"opacity": 0}, {"opacity": 1}, at, .25)
        else: sc.tw(f"#{oid}", {"opacity": 1}, {"opacity": .45}, at, .3)
    sc.html.append(f'<div style="position:absolute;left:0;top:{top}px;width:{W}px;height:{bh}px;font-family:\'{th["sans"]}\'">{"".join(out)}</div>')


def V_users(sc, ctx, p, top, bh):
    th = sc.th; cols, rows = p.get("cols", 10), p.get("rows", 7); N = cols * rows; s = min(76, 880 / cols)
    import random
    rnd = random.Random(p.get("seed", 5)); idx = set(rnd.sample(range(N), round(N * p.get("highlight", .3))))
    at = p.get("at", .6); out = []
    off = 200 if p.get("percent") is not None else 0
    for i in range(N):
        x = (W - cols * s) / 2 + (i % cols) * s; y = off + (bh - off - rows * s) / 2 + (i // cols) * s; u = sc.uid("u")
        hot = f'<div id="{u}h" style="position:absolute;inset:0;opacity:0">{icon("user-round", s*.8, p.get("hotColor", th["accent"]), 2.2, p.get("hotColor", th["accent"]))}</div>' if i in idx else ""
        out.append(f'<div id="{u}" style="position:absolute;left:{x+s*.1:.0f}px;top:{y+s*.1:.0f}px;width:{s*.8:.0f}px;height:{s*.8:.0f}px">{icon("user-round", s*.8, th["muted"], 2.2)}{hot}</div>')
        sc.tw(f"#{u}", {"opacity": 0, "scale": .4}, {"opacity": 1, "scale": 1}, .02 + i / N * .5, .3)
        if i in idx: sc.tw(f"#{u}h", {"opacity": 0}, {"opacity": 1}, at + rnd.random() * .4, .15)
    pct = ""
    if p.get("percent") is not None:
        pid = sc.uid("pct")
        pct = (f'<div style="position:absolute;top:40px;left:0;right:0;text-align:center"><div id="{pid}" style="font-size:110px;font-weight:800;letter-spacing:-.04em;line-height:1;color:{th["fg"]}">0%</div>'
               f'<div style="font-size:26px;color:{th["muted"]}">{E(p.get("percentLabel", ""))}</div></div>')
        sc.count(pid, 0, p["percent"], .1, .9, "", "%")
    sc.html.append(f'<div style="position:absolute;left:0;top:{top}px;width:{W}px;height:{bh}px;font-family:\'{th["sans"]}\'">{pct}{"".join(out)}</div>')


def V_pipeline(sc, ctx, p, top, bh):
    th = sc.th; nodes = p.get("nodes", []); n = len(nodes); s = p.get("size", 160); y = bh * .45
    xs = [W / 2 + (i - (n - 1) / 2) * min(300, 860 / max(1, n - 1 if n > 1 else 1)) for i in range(n)]
    lines, boxes = [], []
    for i in range(n - 1):
        lid = sc.uid("ln")
        lines.append(f'<path id="{lid}" d="M{xs[i]+s/2:.0f},{y:.0f} L{xs[i+1]-s/2:.0f},{y:.0f}" pathLength="1" stroke-dasharray="1" stroke="{th["accent"]}" stroke-width="5" style="filter:drop-shadow(0 0 6px {th["accent"]})"/>')
        sc.tw(f"#{lid}", {"strokeDashoffset": 1}, {"strokeDashoffset": 0}, .3 + i * .25, .3, "none")
    for i, nd in enumerate(nodes):
        bid = sc.uid("nd")
        inner = logo(nd["logo"], s) if nd.get("logo") else (f'<div style="width:{s}px;height:{s}px;border-radius:{s*.26:.0f}px;background:{th["card"]};border:1.5px solid {th["border"]};display:flex;align-items:center;justify-content:center">{icon(nd.get("icon", "sparkles"), s*.5, th["accent"] if i == n - 1 else th["fg"])}</div>')
        boxes.append(f'<div id="{bid}" style="position:absolute;left:{xs[i]-s/2:.0f}px;top:{y-s/2:.0f}px;width:{s}px;text-align:center">{inner}'
                     f'<div style="margin:14px -80px 0;font-weight:700;font-size:30px;color:{th["fg"]};white-space:nowrap">{E(nd.get("label", ""))}</div></div>')
        sc.pop(f"#{bid}", .05 + i * .25)
    sc.html.append(f'<div style="position:absolute;left:0;top:{top}px;width:{W}px;height:{bh}px;font-family:\'{th["sans"]}\'"><svg width="{W}" height="{bh}" style="position:absolute;inset:0">{"".join(lines)}</svg>{"".join(boxes)}</div>')


def V_prompt(sc, ctx, p, top, bh):
    th = sc.th; txt = p.get("prompt", ""); tid, cid = sc.uid("typ"), sc.uid("pr"); td = p.get("typeDur", min(2, len(txt) * .028))
    bgc = "#1E1D1B" if th["mode"] == "dark" else "#fff"
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">'
                   f'<div id="{cid}" style="width:940px;padding:34px 38px;border-radius:26px;background:{bgc};border:1.5px solid {th["border"]};box-shadow:0 40px 90px rgba(0,0,0,.5)">'
                   f'<div style="font-size:28px;color:{th["muted"]};margin-bottom:14px">{E(p.get("label", "Prompt"))}</div>'
                   f'<div id="{tid}" style="font-size:38px;color:{th["fg"]};min-height:150px;line-height:1.35"></div></div></div>')
    sc.rise(f"#{cid}", 0)
    sc.js.append(f"(function(){{const el=document.getElementById({json.dumps(tid)});const s={json.dumps(txt)};const o={{n:0}};"
                 f"tl.fromTo(o,{{n:0}},{{n:s.length,duration:{td:.3f},ease:'none',onUpdate(){{el.textContent=s.slice(0,Math.round(o.n))}}}},0.3);}})();")


def V_calendar(sc, ctx, p, top, bh):
    th = sc.th; days, start, hl = p.get("days", 31), p.get("startDay", 0), p.get("highlight", []); col = p.get("color", th["accent"]); T = p.get("fillDur", 1.0)
    cells = "".join(f'<div style="text-align:center;font-size:24px;color:{th["muted"]};font-weight:700">{d}</div>' for d in ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"])
    cells += "<div></div>" * start
    for d in range(1, days + 1):
        cid = sc.uid("d")
        cells += (f'<div style="position:relative;height:74px;border-radius:12px;background:{hexa(th["fg"], .06)};color:{th["fg"]};font-weight:700;font-size:28px;display:flex;align-items:center;justify-content:center">{d}'
                  + (f'<div id="{cid}" style="position:absolute;inset:0;border-radius:12px;background:{col};color:#fff;display:flex;align-items:center;justify-content:center;box-shadow:0 0 26px {hexa(col, .7)};opacity:0">{d}</div>' if d in hl else "") + "</div>")
        if d in hl: sc.tw(f"#{cid}", {"opacity": 0, "scale": .8}, {"opacity": 1, "scale": 1.05}, .3 + hl.index(d) / max(1, len(hl)) * T, .2)
    wid = sc.uid("cal")
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">'
                   f'<div id="{wid}" style="width:960px;padding:34px;border-radius:24px;background:linear-gradient(180deg,{hexa(col, .16)},{th["card"]});border:1.5px solid {hexa(col, .5)}">'
                   f'<div style="display:flex;justify-content:space-between;font-weight:800;font-size:44px;color:{th["fg"]};margin-bottom:18px"><span>{E(p.get("month", ""))}</span><span style="color:{col}">{E(str(p.get("year", "")))}</span></div>'
                   f'<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:10px">{cells}</div></div></div>')
    sc.rise(f"#{wid}", 0)


def V_bigword(sc, ctx, p, top, bh):
    th = sc.th; wid = sc.uid("big")
    fam = f"font-family:'{th['serif']}';font-style:italic;font-weight:400" if p.get("serif") else f"font-family:'{th['sans']}';font-weight:800"
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center">'
                   f'<div id="{wid}" style="{fam};font-size:{p.get("size", 170)}px;color:{th["fg"]};letter-spacing:-.04em;text-shadow:0 0 40px {hexa(th["fg"], .4)},0 0 100px {th["glow"]}">{E(p.get("word", ""))}</div></div>')
    sc.blur_in(f"#{wid}", 0)


def V_neon(sc, ctx, p, top, bh):
    th = sc.th; wid = sc.uid("neon")
    lab = f'<div style="margin-top:20px;display:inline-block;background:{th["accent"]};color:#fff;font-weight:700;font-size:30px;padding:7px 18px;border-radius:8px">{E(p["label"])}</div>' if p.get("label") else ""
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">'
                   f'<div id="{wid}">{icon(p.get("icon", "sparkles"), p.get("size", 380), "#fff", 1.2, "rgba(255,255,255,.55)")}</div>{lab}</div>')
    sc.blur_in(f"#{wid}", 0)


def V_cta(sc, ctx, p, top, bh):
    th = sc.th; cid = sc.uid("cta"); col = p.get("cardColor", th["accent"])
    inner = media_tag(sc, ctx, p["src"], sc.dur, "width:100%;height:100%") if p.get("src") else f'<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;text-align:center;padding:40px;font-weight:800;font-size:60px;color:#fff;letter-spacing:-.03em;line-height:1.02">{E(p.get("cardText", ""))}</div>'
    sc.html.append(f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{bh}px;display:flex;align-items:center;justify-content:center;font-family:\'{th["sans"]}\'">'
                   f'<div id="{cid}" style="position:relative;width:940px;height:{min(560, bh-60)}px;border-radius:26px;overflow:hidden;border:1.5px solid {th["border"]};'
                   f'background:radial-gradient(ellipse at 50% 30%,{col},#0b0b10 78%);box-shadow:0 0 90px {hexa(col, .5)}">{inner}</div></div>')
    sc.rise(f"#{cid}", .1, .5, 120)


VIS = {"image": V_image, "card": V_image, "phone": V_phone, "list": V_list, "funnel": V_funnel, "counter": V_counter, "number": V_counter,
       "linegraph": V_linegraph, "bars": V_bars, "selector": V_selector, "users": V_users, "pipeline": V_pipeline, "prompt": V_prompt,
       "calendar": V_calendar, "bigword": V_bigword, "neon": V_neon, "cta": V_cta}


# ------------------------------------------------------------------ scenes
def SC_kstack(sc, ctx, s, start):
    th = sc.th; pt = s.get("panelTop", 1335); bt = s.get("boxTop", 330); bh = s.get("boxH", pt - 130 - bt)
    bg_kallaway(sc, s.get("glow", True))
    VIS.get(s.get("visual", ""), lambda *a: None)(sc, ctx, s, bt, bh)
    if s.get("panel") != "none" and ctx["has_aroll"]:
        sc.html.append(f'<div style="position:absolute;left:18px;width:1044px;top:{pt}px;height:{H-pt+30}px;border-radius:26px;overflow:hidden;border:1.5px solid {th["border"]};background:#000">')
        speaker(sc, ctx, "panel", 1044, H - pt + 30, start, sc.dur, s.get("panelZoom", 1))
        sc.html.append(f'<div style="position:absolute;inset:0;background:linear-gradient(to bottom,{"rgba(5,5,5,.45)" if th["mode"] == "dark" else "rgba(237,237,236,.3)"} 0%,transparent 18%)"></div></div>')
    if s.get("title"): ktitle(sc, s["title"], s.get("titleTop", 250), s.get("titleSize", 80), s.get("underline"))


def SC_kfull(sc, ctx, s, start):
    speaker(sc, ctx, "full", W, H, start, sc.dur, s.get("zoom", 1))
    sc.html.append('<div style="position:absolute;inset:0;background:linear-gradient(to bottom,rgba(0,0,0,.55) 0%,transparent 25%,transparent 55%,rgba(0,0,0,.45) 100%)"></div>')
    if s.get("title"): ktitle(sc, s["title"], s.get("titleTop", 250), s.get("titleSize", 80), s.get("underline"))


def SC_kend(sc, ctx, s, start):
    bg_kallaway(sc, .6)
    V_cta(sc, ctx, s, 430, 780)
    if s.get("panel") != "none" and ctx["has_aroll"]:
        sc.html.append(f'<div style="position:absolute;left:18px;width:1044px;top:1335px;height:615px;border-radius:26px;overflow:hidden;border:1.5px solid {sc.th["border"]};background:#000">')
        speaker(sc, ctx, "panel", 1044, 615, start, sc.dur); sc.html.append("</div>")
    ktitle(sc, s.get("title", f'Comment *“{s.get("word", "GUIDE")}”*|To Get This'), 250, 80, False)


def SC_phook(sc, ctx, s, start):
    bg_premium(sc)
    sc.html.append('<div style="position:absolute;left:0;right:0;top:-60px;height:1300px;-webkit-mask-image:linear-gradient(to bottom,#000 62%,transparent 92%)">')
    speaker(sc, ctx, "hook", W, 1300, start, sc.dur); sc.html.append("</div>")
    trio(sc, ctx, s.get("text", ""), s.get("special"), s.get("textY", 1060), start, 46, s.get("spSize", 104), s.get("spStyle") == "serif")
    if s.get("name"):
        cid = sc.uid("callout")
        sc.html.append(f'<div id="{cid}" style="position:absolute;left:90px;top:{s.get("calloutY", 1520)}px;font-family:\'{sc.th["sans"]}\'">'
                       f'<div style="display:inline-block;background:#fff;color:#111;font-weight:700;font-size:38px;padding:6px 14px;border-radius:4px">{E(s["name"])}</div>'
                       f'<div style="color:#fff;font-weight:300;font-size:30px;margin-top:8px">{E(s.get("role", ""))}</div></div>')
        sc.left(f"#{cid}", .4, .5)


def SC_paroll(sc, ctx, s, start):
    speaker(sc, ctx, "full", W, H, start, sc.dur, s.get("zoom", 1))
    sc.html.append('<div style="position:absolute;inset:0;background:linear-gradient(to bottom,transparent 45%,rgba(0,0,0,.55) 100%)"></div>')
    trio(sc, ctx, s.get("text", ""), s.get("special"), s.get("textY", 1150), start, serif=s.get("spStyle") == "serif")


def SC_pcutout(sc, ctx, s, start):
    bg_premium(sc); bid = sc.uid("big")
    sc.html.append(f'<div id="{bid}" style="position:absolute;left:-200px;right:-200px;top:{s.get("bigY", 470)}px;text-align:center;font-family:\'{sc.th["display"]}\';font-weight:700;'
                   f'font-size:{s.get("bigSize", 260)}px;color:{sc.th["accent"]};line-height:.9;text-transform:uppercase" data-layout-allow-overflow>{E(s.get("big", ""))}</div>')
    sc.blur_in(f"#{bid}", .05)
    if "cutout" in ctx["files"]:
        speaker(sc, ctx, "cutout", W, H, start, sc.dur, s.get("cutZoom", 1), "cutout", 'data-layout-allow-occlusion')
    if s.get("text"): trio(sc, ctx, s["text"], s.get("special"), s.get("textY", 1560), start)


GRADES = {"warm": "warm-daylight", "cool": "clean-studio", "bw": "mono-clean", "punch": "bright-pop", "tealorange": "deep-contrast",
          "theme": "muted-editorial", "vintage": "vintage-wash", "night": "night-lift"}


def SC_pbroll(sc, ctx, s, start):
    th = sc.th; fx = s.get("fx", ["text"]); fx = fx if isinstance(fx, list) else [fx]; clean = s.get("look") == "clean"
    grade = {"preset": GRADES.get(s.get("grade", ""), "deep-contrast"), "intensity": 1, "details": {"vignette": 0 if clean else .45, "grain": .12 if clean else .3}}
    mid = sc.uid("bw")
    sc.html.append(f'<div id="{mid}" style="position:absolute;inset:0">' + media_tag(sc, ctx, s.get("src"), sc.dur, "position:absolute;left:0;top:0;width:100%;height:100%", "cover", grade,
                                                                                   s.get("from", 0), s.get("speed", 1)) + "</div>")
    mo = {"none": None, "zoomin": ({"scale": 1}, {"scale": 1.15}), "zoomout": ({"scale": 1.15}, {"scale": 1}),
          "panl": ({"scale": 1.14, "x": 40}, {"scale": 1.14, "x": -40}), "panr": ({"scale": 1.14, "x": -40}, {"scale": 1.14, "x": 40})}
    if s.get("motion") in mo:          # chosen in Editing Studio's check
        if mo[s["motion"]]: sc.tw(f"#{mid}", *mo[s["motion"]], 0, sc.dur, "none")
    elif not ("label" in fx or "select" in fx):
        sc.tw(f"#{mid}", {"scale": 1.06}, {"scale": 1.1}, 0, sc.dur, "none")
    if s.get("grade") == "theme":
        sc.html.append(f'<div style="position:absolute;inset:0;background:{th["deep"]};mix-blend-mode:color;opacity:.45"></div>')
    if "text" in fx:
        lid, bid = sc.uid("lead"), sc.uid("big")
        sc.html.append(f'<div style="position:absolute;top:{s.get("textY", 820)}px;left:70px;right:70px;text-align:center;color:#fff;text-shadow:0 6px 30px rgba(0,0,0,.7)">'
                       + (f'<div id="{lid}" style="font-family:\'{th["sans"]}\';font-size:40px">{E(s["lead"])}</div>' if s.get("lead") else "")
                       + f'<div id="{bid}" style="font-family:\'{th["serif"]}\';font-style:italic;font-size:{s.get("bigSize", 130)}px;line-height:.95">{E(s.get("big", s.get("special", "")))}</div></div>')
        if s.get("lead"): sc.rise(f"#{lid}", .1)
        sc.blur_in(f"#{bid}", .18)
    if "counter" in fx:
        V_counter(sc, ctx, dict(s, label=s.get("label"), top=s.get("lead")), s.get("textY", 600), 600)
    if "callouts" in fx:
        for i, c in enumerate(s.get("callouts", [])):
            c = {"text": c} if isinstance(c, str) else c; cid = sc.uid("co")
            sc.html.append(f'<div id="{cid}" style="position:absolute;left:{c.get("x", 90)}px;top:{c.get("y", 520 + i * 170)}px;display:flex;align-items:center;gap:18px;padding:20px 28px;border-radius:18px;'
                           f'background:rgba(15,15,18,.72);border:1.5px solid rgba(255,255,255,.18);box-shadow:0 20px 50px rgba(0,0,0,.45);font-family:\'{th["sans"]}\'">'
                           f'<div style="width:58px;height:58px;border-radius:14px;background:{th["accent"]};display:flex;align-items:center;justify-content:center">{icon(c.get("icon", "check"), 34, "#fff", 2.4)}</div>'
                           f'<div style="font-weight:700;font-size:40px;color:#fff">{E(c["text"])}</div></div>')
            sc.left(f"#{cid}", c.get("at", .2 + i * .35))
    if "label" in fx:
        for i, L in enumerate(s.get("labels", [])):
            tr = L.get("track") or [[0, 540, 900, 0, 0]]; dx = -230 if L.get("side") == "left" else 230; dy = L.get("dy", -170)
            def pt(v):
                an = L.get("anchor", "center"); bw, bh2 = (v[3] if len(v) > 3 else 0), (v[4] if len(v) > 4 else 0)
                return v[1] + (0 if an == "left" else bw if an == "right" else bw / 2), v[2] + (0 if an == "top" else bh2 if an == "bottom" else bh2 / 2)
            x0, y0 = pt(tr[0]); gid = sc.uid("pin")
            sc.html.append(f'<div id="{gid}" style="position:absolute;left:{x0:.0f}px;top:{y0:.0f}px;width:0;height:0">'
                           f'<div style="position:absolute;left:-14px;top:-14px;width:28px;height:28px;border-radius:50%;background:{th["accent"]};box-shadow:0 0 18px {th["accent"]}"></div>'
                           f'<svg style="position:absolute;left:{min(0, dx)}px;top:{min(0, dy)}px;overflow:visible" width="{abs(dx)}" height="{abs(dy)}"><polyline points="{0 if dx > 0 else abs(dx)},{abs(dy) if dy < 0 else 0} {abs(dx)*.55 if dx > 0 else abs(dx)*.45:.0f},{0 if dy < 0 else abs(dy)} {abs(dx) if dx > 0 else 0},{0 if dy < 0 else abs(dy)}" fill="none" stroke="#fff" stroke-width="4"/></svg>'
                           f'<div style="position:absolute;{"left" if dx > 0 else "right"}:{abs(dx)+20}px;top:{dy-32}px;background:{th["accent"]};color:#fff;padding:10px 22px;border-radius:10px;font-family:\'{th["sans"]}\';font-weight:700;font-size:34px;white-space:nowrap">{E(L["text"])}</div></div>')
            sc.tw(f"#{gid}", {"opacity": 0, "scale": .6}, {"opacity": 1, "scale": 1}, L.get("at", .2), .4, "back.out(1.6)")
            prev = 0
            for kf in tr[1:]:
                x, y = pt(kf); dt = max(.01, kf[0] - prev)
                sc.js.append(f'tl.to("#{gid}",{{x:{x-x0:.1f},y:{y-y0:.1f},duration:{dt:.3f},ease:"none"}},{prev:.3f});'); prev = kf[0]
    if s.get("title"): ktitle(sc, s["title"])


def SC_pfull(sc, ctx, s, start):
    bg_premium(sc); th = sc.th; hid = sc.uid("hl")
    lines = parse_markup(s.get("headline", ""))
    out = []
    for toks in lines:
        parts = []
        for kind, txt in toks:
            if kind == "i": parts.append(f'<span style="font-family:\'{th["serif"]}\';font-style:italic;color:{th["accent"]};font-weight:400">{E(txt)}</span>')
            elif kind == "b": parts.append(f'<span style="background:{th["accent"]};color:#fff;font-family:\'{th["sans"]}\';font-size:.42em;padding:4px 14px;border-radius:4px;vertical-align:middle">{E(txt)}</span>')
            else: parts.append(E(txt))
        out.append(f'<div>{" ".join(parts)}</div>')
    sc.html.append(f'<div id="{hid}" style="position:absolute;top:{s.get("textY", 250)}px;left:70px;right:70px;text-align:center;font-family:\'{th["display"]}\';font-weight:700;'
                   f'font-size:{s.get("size", 120)}px;line-height:.95;color:{th["fg"]};{"text-transform:uppercase;" if s.get("upper") else ""}letter-spacing:-.02em">{"".join(out)}</div>')
    sc.rise(f"#{hid}", 0, .6, 30)
    VIS.get(s.get("visual", ""), lambda *a: None)(sc, ctx, s, s.get("boxTop", 760), s.get("boxH", 1000))


def SC_html(sc, ctx, s, start):
    """Agent-written scene: s.html = markup, s.js = GSAP lines using `tl` (ids should be prefixed)."""
    sc.html.append(s.get("html", "")); sc.js.append(s.get("js", "")); sc.css.append(s.get("css", ""))


SCENES = {"kstack": SC_kstack, "kfull": SC_kfull, "kend": SC_kend, "phook": SC_phook, "paroll": SC_paroll, "pcutout": SC_pcutout,
          "pbroll": SC_pbroll, "pfull": SC_pfull, "html": SC_html}


def entrance(sc, kind):
    if kind in (None, "cut"):
        return
    m = {"blur": ({"opacity": 0, "scale": 1.18, "filter": "blur(30px)"}, {"opacity": 1, "scale": 1, "filter": "blur(0px)"}, .3),
         "whip": ({"x": 1080, "filter": "blur(40px)"}, {"x": 0, "filter": "blur(0px)"}, .27),
         "push": ({"y": 1920}, {"y": 0}, .3), "zoomout": ({"opacity": 0, "scale": 1.6}, {"opacity": 1, "scale": 1}, .33),
         "fade": ({"opacity": 0}, {"opacity": 1}, .27)}
    if kind == "flash":
        fid = f"{sc.id}-flash"
        sc.html.append(f'<div id="{fid}" style="position:absolute;inset:0;background:#fff;pointer-events:none"></div>')
        sc.tw(f"#{fid}", {"opacity": .9}, {"opacity": 0}, 0, .2, "power2.out"); return
    if kind in m:
        a, b, d = m[kind]; sc.tw(f"#{sc.id}-in", a, b, 0, d, "power3.out")


# ------------------------------------------------------------------ captions (one track)
def captions(ctx, scenes):
    """Kallaway one-word captions for kstack/kfull/kend scenes."""
    words = ctx["words"]; out, js = [], []
    zones = []
    for i, s in enumerate(scenes):
        if s["type"] in ("kstack", "kfull", "kend") and s.get("caption", True) is not False:
            y = s.get("panelTop", 1335) - 92 if s["type"] != "kfull" else s.get("captionY", 1180)
            zones.append((s["start"], s["_end"], y, s["type"] == "kfull", [e.lower() for e in s.get("emph", [])]))
    for j, w in enumerate(words):
        z = next((z for z in zones if z[0] <= w["s"] < z[1]), None)
        if not z:
            continue
        nxt = words[j + 1]["s"] if j + 1 < len(words) else w["e"] + .4
        start, dur = w["s"], max(.12, min(nxt, w["e"] + .5, z[1]) - w["s"])
        txt = re.sub(r"^[^\w₹$%#@'\"]+|[^\w%!?.,']+$", "", w["w"])
        if re.fullmatch(r"\d{4,}", txt): txt = f"{int(txt):,}"
        em = txt.lower().strip(".,!?") in z[4]; th = ctx["theme"]
        size = 62 if z[3] else 54
        st = (f"font-family:'{th['serif']}';font-style:italic;font-weight:400;font-size:{size*1.25:.0f}px" if em else f"font-family:'{th['sans']}';font-weight:700;font-size:{size}px")
        cid = f"cw{j}"
        out.append(f'<div id="{cid}" class="clip" data-start="{start:.3f}" data-duration="{dur:.3f}" style="position:absolute;left:0;right:0;top:{z[2]-size:.0f}px;text-align:center">'
                   f'<span id="{cid}i" style="display:inline-block;{st};color:#fff;letter-spacing:-.02em;text-shadow:0 3px 18px rgba(0,0,0,.85)">{E(txt)}</span></div>')
        js.append(f'tl.fromTo("#{cid}i",{{opacity:0,scale:.82}},{{opacity:1,scale:1,duration:.12,ease:"back.out(2)"}},{start:.3f});')
    return out, js


# ------------------------------------------------------------------ build
def build(plan_path, out):
    plan_path = Path(plan_path).resolve(); base = plan_path.parent; plan = json.loads(plan_path.read_text())
    out = Path(out).resolve(); (out / "compositions").mkdir(parents=True, exist_ok=True); A = out / "assets"; (A / "fonts").mkdir(parents=True, exist_ok=True)
    for f in (HF / "fonts").glob("*.woff2"): shutil.copy2(f, A / "fonts" / f.name)
    (A / "vendor").mkdir(exist_ok=True); shutil.copy2(HF / "vendor" / "gsap.min.js", A / "vendor" / "gsap.min.js")
    copied = {}
    def asset(p):
        if not p or re.match(r"^https?:", p): return p
        src = (base / p).resolve()
        if src in copied: return copied[src]
        if not src.exists():
            print(f"[hf] ⚠ missing asset {p} — left out", file=sys.stderr); return ""
        dst = A / "media" / src.name; dst.parent.mkdir(exist_ok=True)
        if not dst.exists():
            try: os.link(src, dst)
            except Exception: shutil.copy2(src, dst)
        copied[src] = f"assets/media/{src.name}"; return copied[src]
    fps = plan.get("fps", 30)
    ar = plan.get("aroll") or {}
    ctx = {"theme": theme(plan.get("theme")), "asset": asset, "files": {}, "has_aroll": bool(ar.get("src")), "track": None, "vw": W, "vh": H}
    words = plan.get("words") or []
    if isinstance(words, str):
        w = json.loads((base / words).read_text()); words = w["words"] if isinstance(w, dict) else w
    ctx["words"] = [{"w": x.get("w", x.get("text")), "s": x.get("s", x.get("start")), "e": x.get("e", x.get("end"))} for x in words]
    D = plan.get("duration")
    if ar.get("src"):
        srcp = base / ar["src"]
        pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(srcp)], capture_output=True, text=True).stdout)
        ctx["vw"], ctx["vh"] = pr["streams"][0]["width"], pr["streams"][0]["height"]; D = D or float(pr["format"]["duration"])
        ctx["files"]["aroll"] = asset(ar["src"])
        voice = A / "media" / "voice.m4a"
        if not voice.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(srcp), "-vn", "-c:a", "aac", "-b:a", "192k", str(voice)], check=True)
        tr = ar.get("track") or (str(Path(ar["src"]).with_suffix(".faces.json")) if (base / Path(ar["src"]).with_suffix(".faces.json")).exists() else None)
        if tr: ctx["track"] = tr if isinstance(tr, dict) else json.loads((base / tr).read_text())
        if ar.get("cutout"): ctx["files"]["cutout"] = asset(ar["cutout"])
    scenes = sorted(plan["scenes"], key=lambda s: s["start"])
    D = D or scenes[-1].get("end", scenes[-1]["start"] + 3)
    for i, s in enumerate(scenes):
        s["_end"] = min(D, s.get("end", scenes[i + 1]["start"] if i + 1 < len(scenes) else D))
    hosts = []
    for i, s in enumerate(scenes):
        sid = f"s{i:02d}"; dur = max(.1, s["_end"] - s["start"])
        th = theme(plan.get("theme"), s.get("mode")) if s.get("mode") else ctx["theme"]
        sc = S(sid, th, dur)
        SCENES.get(s["type"], SC_kstack)(sc, ctx, s, s["start"])
        entrance(sc, s.get("enter") if i else None)
        fam = f"font-family:'{th['sans']}'"
        (out / "compositions" / f"{sid}.html").write_text(
            f'<template>\n<style>{FONTFACE}\n#root{{position:absolute;inset:0;overflow:hidden;background:{th["bg"]};{fam}}}\n.w{{display:inline-block}}\n{"".join(sc.css)}</style>\n'
            f'<div id="root" data-composition-id="{sid}" data-width="{W}" data-height="{H}">\n<div id="{sid}-in" style="position:absolute;inset:0">\n' + "\n".join(sc.html) +
            f'\n</div>\n</div>\n<script>\nconst tl = gsap.timeline({{ paused: true }});\n' + "\n".join(sc.js) + f'\nwindow.__timelines["{sid}"] = tl;\n</script>\n</template>\n')
        hosts.append(f'<div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" data-start="{s["start"]:.3f}" data-duration="{dur:.3f}" '
                     f'data-track-index="1" data-track-kind="graphics" data-width="{W}" data-height="{H}"></div>')
    # captions composition
    cap_html, cap_js = captions(ctx, scenes)
    (out / "compositions" / "captions.html").write_text(
        f'<template>\n<style>{FONTFACE}\n#root{{position:absolute;inset:0}}</style>\n<div id="root" data-composition-id="captions" data-width="{W}" data-height="{H}" data-layout-allow-caption-zone>\n'
        + "\n".join(cap_html) + '\n</div>\n<script>\nconst tl = gsap.timeline({ paused: true });\n' + "\n".join(cap_js) + '\nwindow.__timelines["captions"] = tl;\n</script>\n</template>\n')
    hosts.append(f'<div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{D:.3f}" '
                 f'data-track-index="2" data-track-kind="captions" data-width="{W}" data-height="{H}" style="z-index:5"></div>')
    audio = []
    if ar.get("src") and ar.get("audio", True):
        audio.append(f'<audio id="voice" class="clip" data-start="0" data-duration="{D:.3f}" data-track-index="3" data-volume="{ar.get("volume", 1)}" src="assets/media/voice.m4a"></audio>')
    if plan.get("music", {}).get("src"):
        m = plan["music"]
        audio.append(f'<audio id="music" class="clip" data-start="0" data-duration="{D:.3f}" data-track-index="4" data-volume="{m.get("volume", .12)}" data-fade-out="1.5" src="{asset(m["src"])}"></audio>')
    for j, fx in enumerate(plan.get("sfx", [])):
        audio.append(f'<audio id="sfx{j}" class="clip" data-start="{fx["at"]:.3f}" data-track-index="5" data-volume="{fx.get("volume", .5)}" src="{asset(fx["src"])}"></audio>')
    th = ctx["theme"]
    (out / "index.html").write_text(f'''<!doctype html>
<html lang="en" data-resolution="portrait">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={W}, height={H}" />
<script src="assets/vendor/gsap.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{margin:0;width:{W}px;height:{H}px;overflow:hidden;background:#000}}
#root{{width:100%;height:100%;position:relative}}
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{D:.3f}" data-width="{W}" data-height="{H}" data-fps="{fps}">
{chr(10).join(hosts)}
{chr(10).join(audio)}
</div>
<script>
const tl = gsap.timeline({{ paused: true }});
window.__timelines["main"] = tl;
</script>
</body>
</html>
''')
    (out / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}, "media": {"autoProxy": True}}, indent=2))
    (out / ".hyperframesignore").write_text("/renders/\n/snapshots/\n")
    print(f"[hf] project → {out}  ({len(scenes)} scenes, {D:.1f}s)")
    return out


def hf_cmd():
    """How to run the HyperFrames CLI: $HYPERFRAMES_BIN, a global install, else npx pinned."""
    v = os.environ.get("HYPERFRAMES_BIN", "").strip()
    if v:
        try: return [str(x) for x in json.loads(v)] if v.startswith("[") else v.split()
        except ValueError: return v.split()
    if shutil.which("hyperframes"): return [shutil.which("hyperframes")]
    return [shutil.which("npx") or shutil.which("npx.cmd") or "npx", "--yes", f"hyperframes@{os.environ.get('HYPERFRAMES_VERSION', '0.10.33')}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("-o", "--out", default="hf_project")
    ap.add_argument("--check", action="store_true"); ap.add_argument("--snapshot", help="comma times for PNG snapshots")
    ap.add_argument("--render", choices=["local", "cloud"]); ap.add_argument("--quality", default="delivery"); ap.add_argument("--output", default=None)
    a = ap.parse_args()
    proj = build(a.plan, a.out); hf = hf_cmd()
    if a.check:
        subprocess.run(hf + ["check", "--json"], cwd=proj)
    if a.snapshot:
        subprocess.run(hf + ["snapshot", "--at", a.snapshot, "--no-end", "-o", "snapshots"], cwd=proj)
    if a.render:
        outp = Path(a.output or proj / "renders" / "final.mp4").resolve(); outp.parent.mkdir(parents=True, exist_ok=True)
        cmd = hf + (["render", "--quality", a.quality, "-o", str(outp)] if a.render == "local" else ["cloud", "render", "--fps", "30", "--quality", "high", "-o", str(outp)])
        r = subprocess.run(cmd, cwd=proj)
        sys.exit(r.returncode)


if __name__ == "__main__":
    main()
