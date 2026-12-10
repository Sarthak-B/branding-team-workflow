"""Compose a thumbnail as HTML (reference layout + SB cutout + brand kit) and render it with Playwright."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from . import imaging

W, H = imaging.W, imaging.H

REEL = (1080, 1920)      # Instagram / YouTube Shorts cover, 9:16
YOUTUBE = (1280, 720)    # YouTube thumbnail, 16:9


def set_canvas(w: int, h: int):
    """Switch every module to a new canvas size (all functions read these globals at call time)."""
    global W, H
    W, H = w, h
    imaging.W, imaging.H = w, h


def is_vertical() -> bool:
    return H > W

GOOGLE_FONTS = {
    "condensed": ("Anton", "Anton", 400),
    "heavy": ("Montserrat", "Montserrat:wght@900", 900),
    "rounded": ("Nunito", "Nunito:wght@900", 900),
    "serif": ("Playfair Display", "Playfair+Display:wght@900", 900),
    "handwritten": ("Permanent Marker", "Permanent+Marker", 400),
}

# The four reel angles. Only colours change per angle; the layout always copies the reference.
ANGLES = {
    "money": {"label": "Money", "brief": "lead with a concrete result: a ₹ amount, sales, clients or time saved",
              "style": {"highlight_color": "#22e07a"}},
    "hype": {"label": "Hype", "brief": "high energy and urgency: bold claim, punchy verbs, feels like news",
             "style": {"text_color": "#ffffff", "highlight_color": "#ffe600", "text_stroke": True, "text_stroke_color": "#000000", "darken_bg": 0.3}},
    "curiosity": {"label": "Curiosity", "brief": "open a loop: a secret, a mistake or a surprising fact they must watch to resolve",
                  "style": {"highlight_color": "#ff3b3b"}},
    "authority": {"label": "Authority", "brief": "SB's experience and proof: what he has done, taught or built; calm confidence",
                  "style": {}},
}
ANGLE_ORDER = ["money", "hype", "curiosity", "authority"]


def _darken(hex_c: str, amt: float) -> str:
    h = hex_c.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(int(c * (1 - amt)) for c in (r, g, b))


def place_subject(cut: dict, subj: dict, work: Path, tag: str) -> dict:
    """Crop/scale the SB cutout to sit where the reference person sits. Returns CSS box + image path."""
    BX, BY, BW, BH = subj["x"] * W, subj["y"] * H, subj["w"] * W, subj["h"] * H
    if subj.get("touches_bottom"):
        BH = H - BY
    box_aspect = BW / max(BH, 1)
    img = Image.open(cut["path"])
    a = img.width / img.height
    # SB photo much taller than the reference framing (e.g. full body vs chest-up): keep the top part.
    if a < box_aspect * 0.75:
        keep_h = int(img.width / (box_aspect * 0.85))
        if keep_h < img.height:
            img = img.crop((0, 0, img.width, keep_h))
            a = img.width / img.height
    th = BH
    tw = th * a
    if tw > BW * 1.35:  # very wide pose: fit width instead
        tw = BW * 1.2
        th = tw / a
    top = (H - th) if subj.get("touches_bottom") else BY + (BH - th) / 2
    left = BX + BW / 2 - tw / 2
    out = work / f"subject_{tag}.png"
    img.save(out)
    return {"left": round(left, 1), "top": round(top, 1), "width": round(tw, 1), "height": round(th, 1), "path": out}


def _logo_box(lay: dict, logo_aspect: float) -> dict:
    lw = 170.0 * (W / 1280 if W < H else 1)
    lw = max(lw, 150.0)
    lh = min(lw / max(logo_aspect, 0.3), 80.0)
    lw = lh * logo_aspect
    m = 30
    occupied = [lay["headline_box"], lay["subject"]] + lay.get("extras", [])
    best, best_ov = None, 1e9
    for (x, y) in ((m, m), (W - lw - m, m), (m, H - lh - m), (W - lw - m, H - lh - m)):
        b = {"x": x / W, "y": y / H, "w": lw / W, "h": lh / H}
        ov = 0.0
        for o in occupied:
            ix = max(0, min(b["x"] + b["w"], o["x"] + o["w"]) - max(b["x"], o["x"]))
            iy = max(0, min(b["y"] + b["h"], o["y"] + o["h"]) - max(b["y"], o["y"]))
            ov += ix * iy
        if ov < best_ov:
            best, best_ov = {"left": x, "top": y, "width": lw, "height": lh}, ov
    return best


def build_html(lay: dict, headline: dict, subject: dict | None, brand: dict, style: str) -> str:
    lay = json.loads(json.dumps(lay, default=str))  # copy
    angle_style = ANGLES.get(style, {}).get("style", {})
    for k, v in angle_style.items():
        if k != "darken_bg":
            lay[k] = v
    if style in ("authority", "match-reference") and brand.get("highlight"):
        lay["highlight_color"] = brand["highlight"]
    bg = lay["background"]
    colors = list(bg["colors"]) or ["#151515", "#3a1c71"]
    if angle_style.get("darken_bg"):
        colors = [_darken(c, angle_style["darken_bg"]) for c in colors]
    while len(colors) < 2:
        colors.append(_darken(colors[0], 0.45))

    s = lay["subject"]
    sx = (s["x"] + s["w"] / 2) * 100
    sy = (s["y"] + s["h"] * 0.35) * 100
    t = bg["type"]
    if t == "solid":
        bg_css = colors[0]
    elif t == "linear":
        bg_css = f"linear-gradient({bg.get('angle', 120)}deg, {', '.join(colors[:3])})"
    elif t == "split":
        cut = sx if abs(sx - 50) > 10 else 50
        bg_css = f"linear-gradient(90deg, {colors[0]} 0 {cut}%, {colors[1]} {cut}% 100%)"
    else:  # radial, and "photo" (we never reuse the reference photo; recreate its colour mood instead)
        bg_css = (f"radial-gradient(ellipse at {sx:.0f}% {sy:.0f}%, {colors[1]} 0%, {colors[0]} 62%, "
                  f"{_darken(colors[0], 0.5)} 100%)")

    font_family, font_query, weight = GOOGLE_FONTS.get(lay["font_style"], GOOGLE_FONTS["heavy"])
    font_face = ""
    if brand.get("font_data_url"):
        font_face = f"@font-face{{font-family:'BrandFont';src:url('{brand['font_data_url']}');font-weight:100 900;}}"
        font_family, weight = "BrandFont", 900

    hb = lay["headline_box"]
    text = headline["text"].upper() if lay["text_case"] == "upper" else headline["text"]
    cfg = {
        "text": text,
        "highlight": (headline.get("highlight") or "").upper() if lay["text_case"] == "upper" else (headline.get("highlight") or ""),
        "box": {"left": hb["x"] * W, "top": hb["y"] * H, "width": hb["w"] * W, "height": hb["h"] * H},
        "align": lay["text_align"],
        "lines": lay["lines"],
    }
    stroke = ""
    if lay["text_stroke"]:
        stroke = f"-webkit-text-stroke: calc(var(--fs) * 0.07) {lay['text_stroke_color']}; paint-order: stroke fill;"
    shadow = "text-shadow: 0 calc(var(--fs)*0.06) calc(var(--fs)*0.12) rgba(0,0,0,.45);" if lay["text_shadow"] else ""
    text_bg = ""
    if lay.get("text_bg_color"):
        text_bg = (f".hl span.line{{background:{lay['text_bg_color']};padding:.04em .22em;box-decoration-break:clone;"
                   f"-webkit-box-decoration-break:clone;border-radius:.08em}}")

    subj_html = ""
    if subject:
        oc = s.get("outline_color", "#ffffff")
        outline = ""
        if s.get("outline"):
            d = 5
            outline = " ".join(f"drop-shadow({dx}px {dy}px 0 {oc})" for dx, dy in
                               ((d, 0), (-d, 0), (0, d), (0, -d), (d * .7, d * .7), (-d * .7, d * .7), (d * .7, -d * .7), (-d * .7, -d * .7)))
        subj_html = (
            f'<div class="glow" style="left:{subject["left"] + subject["width"] * 0.1}px;top:{subject["top"] + subject["height"] * 0.05}px;'
            f'width:{subject["width"] * 0.8}px;height:{subject["height"] * 0.7}px;background:{lay["highlight_color"]}"></div>'
            f'<img class="subject" src="{imaging.data_url(subject["path"])}" style="left:{subject["left"]}px;top:{subject["top"]}px;'
            f'width:{subject["width"]}px;height:{subject["height"]}px;filter:{outline} drop-shadow(0 18px 30px rgba(0,0,0,.45))">'
        )

    extras_html = ""
    for x in lay.get("extras", []):
        st = f"left:{x['x'] * W}px;top:{x['y'] * H}px;width:{x['w'] * W}px;height:{x['h'] * H}px"
        if x["type"] == "arrow":
            rot = {"right": 0, "down": 90, "left": 180, "up": 270}[x["points"]]
            extras_html += (f'<svg class="extra" style="{st}" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet">'
                            f'<g transform="rotate({rot} 50 50)"><path d="M8 62 C 30 30, 58 28, 78 40" fill="none" stroke="{x["color"]}" '
                            f'stroke-width="11" stroke-linecap="round"/><path d="M66 22 L92 46 L60 60 Z" fill="{x["color"]}"/></g></svg>')
        elif x["type"] == "circle":
            extras_html += f'<div class="extra" style="{st};border:7px solid {x["color"]};border-radius:50%"></div>'
        elif x["type"] == "badge" and x.get("text"):
            extras_html += (f'<div class="extra badge" style="{st};background:{x["color"]};color:{imaging.readable_text_color(x["color"])}">'
                            f'{x["text"]}</div>')

    logo_html = ""
    if brand.get("logo_data_url"):
        lb = _logo_box(lay, brand.get("logo_aspect", 3.0))
        logo_html = (f'<img class="logo" src="{brand["logo_data_url"]}" style="left:{lb["left"]}px;top:{lb["top"]}px;'
                     f'width:{lb["width"]}px;height:{lb["height"]}px">')

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family={font_query}&display=swap" rel="stylesheet">
<style>
{font_face}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#000}}
#c{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:{bg_css}}}
#c::after{{content:"";position:absolute;inset:0;background:radial-gradient(ellipse at center,transparent 55%,rgba(0,0,0,.35) 100%);pointer-events:none;z-index:1}}
.glow{{position:absolute;border-radius:50%;filter:blur(70px);opacity:.38;z-index:2}}
.subject{{position:absolute;z-index:3;object-fit:fill}}
.extra{{position:absolute;z-index:5}}
.badge{{display:flex;align-items:center;justify-content:center;font:800 26px '{font_family}',sans-serif;border-radius:12px;text-transform:uppercase}}
.logo{{position:absolute;z-index:6;object-fit:contain}}
.hl{{position:absolute;z-index:4;display:flex;flex-direction:column;justify-content:center;
  font-family:'{font_family}',Impact,'Arial Black',sans-serif;font-weight:{weight};line-height:1.02;letter-spacing:-.01em;
  color:{lay['text_color']};text-wrap:balance;--fs:80px;font-size:var(--fs);{stroke}{shadow}}}
.hl mark{{background:none;color:{lay['highlight_color']}}}
{text_bg}
</style></head><body><div id="c">
{subj_html}{extras_html}
<div class="hl" id="hl"></div>
{logo_html}
</div>
<script>
const cfg = {json.dumps(cfg)};
const hl = document.getElementById('hl');
Object.assign(hl.style, {{left: cfg.box.left+'px', top: cfg.box.top+'px', width: cfg.box.width+'px', height: cfg.box.height+'px', textAlign: cfg.align}});
const esc = s => s.replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c]));
let html = esc(cfg.text);
if (cfg.highlight && cfg.text.includes(cfg.highlight)) html = html.replace(esc(cfg.highlight), '<mark>' + esc(cfg.highlight) + '</mark>');
hl.innerHTML = '<span class="line">' + html + '</span>';
function fits() {{ return hl.scrollWidth <= hl.clientWidth + 1 && hl.scrollHeight <= hl.clientHeight + 1 && hl.firstChild.offsetHeight <= cfg.box.height; }}
async function fit() {{
  const fam = {json.dumps(font_family)};
  try {{
    await Promise.race([
      Promise.all([document.fonts.load('{weight} 80px "' + fam + '"', cfg.text), document.fonts.load('800 26px "' + fam + '"', cfg.text)]),
      new Promise(r => setTimeout(r, 8000))
    ]);
  }} catch (e) {{}}
  await document.fonts.ready;
  window.__font = document.fonts.check('{weight} 80px "' + fam + '"', cfg.text);
  let lo = 20, hi = 240;
  while (hi - lo > 1) {{
    const mid = (lo + hi) >> 1;
    hl.style.setProperty('--fs', mid + 'px');
    if (fits()) lo = mid; else hi = mid;
  }}
  hl.style.setProperty('--fs', lo + 'px');
  window.__metrics = {{ fontSize: lo, overflow: !fits(), fontLoaded: window.__font }};
  requestAnimationFrame(() => requestAnimationFrame(() => {{ window.__ready = true; }}));
}}
const imgs = [...document.images].map(i => i.complete ? Promise.resolve() : new Promise(r => {{ i.onload = i.onerror = r; }}));
Promise.all(imgs).then(fit);
</script></body></html>"""


class Renderer:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        # its own Chromium first; if that never downloaded (blocked network, failed setup), the Chrome or Edge
        # already on this computer renders exactly the same
        err = None
        for kw in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
            try:
                self._browser = self._pw.chromium.launch(**kw)
                break
            except Exception as e:
                err = err or e
        else:
            self._pw.stop()
            raise RuntimeError("No browser to render the covers — run setup again (it installs one), or install Google Chrome.") from err

    def render(self, html: str, out: Path) -> dict:
        # A fresh page per variant: reusing one page left later headlines unpainted.
        page = self._browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        try:
            page.set_content(html, wait_until="load", timeout=45000)
            try:
                page.wait_for_function("window.__ready === true", timeout=20000)
            except Exception:
                pass
            metrics = page.evaluate("window.__metrics || {fontSize: 0, overflow: true}")
            page.locator("#c").screenshot(path=str(out))
            return metrics
        finally:
            page.close()

    def close(self):
        self._browser.close()
        self._pw.stop()


def readability(metrics: dict, lay: dict | None = None) -> dict:
    """Text size at the smallest place the cover is seen: a profile-grid tile (~120px wide) for reels,
    YouTube's 168px list size for 16:9. Reels also check the headline sits inside the 3:4 grid crop."""
    small_w = 120 if is_vertical() else 168
    small_px = metrics.get("fontSize", 0) * small_w / W
    in_crop = True
    if lay and is_vertical():
        hb = lay["headline_box"]
        in_crop = hb["y"] >= 0.11 and hb["y"] + hb["h"] <= 0.89
    return {"small_size_px": round(small_px, 1), "ok": small_px >= 7.0 and not metrics.get("overflow"), "in_grid_crop": in_crop}


def contact_sheet(pngs: list[Path], out: Path):
    if is_vertical():
        cols, tw, th, gap = min(4, len(pngs)), 360, 640, 16
    else:
        cols, tw, th, gap = (2 if len(pngs) > 1 else 1), 640, 360, 16
    rows = (len(pngs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap), (14, 14, 20))
    for i, p in enumerate(pngs):
        im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
        r, c = divmod(i, cols)
        sheet.paste(im, (gap + c * (tw + gap), gap + r * (th + gap)))
    sheet.save(out, quality=90)
