"""AI designer for local runs (Claude Code / Codex).

Instead of filling a fixed template from measured boxes, the AI designs each cover the way a person
would in Claude: it looks at the Pinterest reference, SB's cutout and the brand kit, writes the cover as
HTML/CSS, then looks at the rendered result next to the reference and fixes what's off. The four covers
are designed in parallel; rendering happens on the main thread (Playwright isn't thread-safe).
"""
from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

from . import cli_ai, render

W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM = 240, 1680          # the 3:4 profile-grid crop of a 9:16 reel
REVIEW_ROUNDS = {"low": 0, "medium": 1, "high": 2, "xhigh": 2, "max": 3}

CHECK_JS = """
async () => {
  await document.fonts.ready;
  await Promise.all([...document.images].map(i => i.complete ? 0 : new Promise(r => { i.onload = i.onerror = r; })));
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const W = %d, H = %d, out = {off: [], maxFont: 0, head: null, sb: 0, sbBox: null, broken: [], texts: 0};
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange(), rects = [];
  let n;
  while ((n = walker.nextNode())) {
    const t = n.textContent.trim(); if (!t || n.parentElement.closest('style,script')) continue;
    const el = n.parentElement, cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    range.selectNodeContents(n);
    const fs = parseFloat(cs.fontSize);
    for (const r of range.getClientRects()) {
      if (r.width < 1 || r.height < 1) continue;
      out.texts++;
      rects.push({r, fs});
      out.maxFont = Math.max(out.maxFont, fs);
      if (r.left < -2 || r.top < -2 || r.right > W + 2 || r.bottom > H + 2) out.off.push(t.slice(0, 40));
    }
  }
  const big = rects.filter(x => x.fs >= out.maxFont * 0.6);
  if (big.length) out.head = {top: Math.min(...big.map(x => x.r.top)), bottom: Math.max(...big.map(x => x.r.bottom)),
                              left: Math.min(...big.map(x => x.r.left)), right: Math.max(...big.map(x => x.r.right))};
  for (const im of document.images) {
    if (!im.naturalWidth) out.broken.push(im.getAttribute('src'));
    if (/sb\\.png/.test(im.getAttribute('src') || '')) {
      const r = im.getBoundingClientRect();
      const w = Math.max(0, Math.min(r.right, W) - Math.max(r.left, 0)), h = Math.max(0, Math.min(r.bottom, H) - Math.max(r.top, 0));
      out.sb = Math.max(out.sb, (w * h) / (W * H));
      out.sbBox = {left: r.left, top: r.top, right: r.right, bottom: r.bottom};
    }
  }
  out.off = [...new Set(out.off)];
  return out;
}
""" % (W, H)


def _issues(m: dict) -> list[str]:
    """Plain problems the AI must fix, from the measured render."""
    out = []
    if m.get("error"):
        out.append(f"The page failed to render: {m['error']}")
        return out
    if m["off"]:
        out.append("Text is cut off / outside the 1080×1920 canvas: " + "; ".join(f'"{t}"' for t in m["off"][:5]))
    if m["sb"] <= 0:
        out.append("SB (sb.png) is not visible on the cover. He must be on every cover.")
    elif m["sb"] < 0.12:
        out.append(f"SB is too small (covers {m['sb'] * 100:.0f}% of the canvas). Make him much larger, like the person in the reference.")
    if m["broken"]:
        out.append("These images failed to load: " + ", ".join(map(str, m["broken"][:4])))
    if m["maxFont"] and m["maxFont"] * 120 / W < 7:
        out.append(f"The headline is too small ({m['maxFont']:.0f}px). It must read on a 120px-wide profile-grid tile: use at least 90px.")
    h = m.get("head")
    if h and (h["top"] < SAFE_TOP - 4 or h["bottom"] > SAFE_BOTTOM + 4):
        out.append(f"The headline sits partly outside the profile-grid safe zone (y {SAFE_TOP}–{SAFE_BOTTOM}px); "
                   f"it spans y {h['top']:.0f}–{h['bottom']:.0f}px. Keep the whole headline inside it.")
    return out


def _report(m: dict) -> dict:
    h = m.get("head") or {}
    small = round((m.get("maxFont") or 0) * 120 / W, 1)
    return {"font_px": round(m.get("maxFont") or 0), "small_size_px": small,
            "readable_small": small >= 7 and not m.get("off"),
            "in_grid_crop": bool(h) and h["top"] >= SAFE_TOP - 4 and h["bottom"] <= SAFE_BOTTOM + 4}


def _board_block(kit: dict) -> str:
    """How the user wired their images on the dashboard's image board — follow it after the hard rules."""
    if not kit.get("board"):
        return ""
    files = "".join(f"\n- {n} — {lbl}" for n, lbl in kit.get("board_files") or [])
    return (f"\nTHE USER'S IMAGE BOARD (they connected their images to say what they want — follow it):\n{kit['board']}"
            + (f"\nExtra images from the board in this folder:{files}" if files else "") + "\n")


def _brief(angle: str, headline: dict, idea: str, kit: dict) -> str:
    a = render.ANGLES[angle]
    colors = kit.get("colors") or {}
    font = "a font-face from ./brand-font" + kit.get("font_ext", "") if kit.get("font_ext") else \
        "a bold Google Font that matches the reference's lettering (e.g. Anton, Bebas Neue, Montserrat 900, Oswald)"
    return f"""You are a senior social-media thumbnail designer for SB (Saurabh Bhatnagar).
Design ONE Instagram Reel / YouTube Shorts cover, 1080×1920 (9:16), as a single HTML file.

Files in this folder (open the images with the Read tool):
- reference.jpg — the Pinterest reference to copy. reference_9x16.jpg is the same reference cropped to 9:16.
- sb.png — SB cut out on a transparent background. sb_original.jpg — the photo it came from.
{f"- {kit['logo']} — the brand logo." if kit.get("logo") else ""}
{"- brand-font" + kit.get("font_ext", "") + " — the brand font." if kit.get("font_ext") else ""}
{_board_block(kit)}
Angle: {a['label'].upper()} — {a['brief']}.
Headline (use these exact words): "{headline['text']}"{f' — emphasise "{headline["highlight"]}"' if headline.get("highlight") else ""}
Topic of the reel: {idea or "(not given)"}
Brand colours: {json.dumps(colors) if colors else "green #2fcc4f plus the reference's own palette"}. Angle accent: {a['style'].get('highlight_color', 'brand green')}.

HARD RULES
1. Copy the reference's layout and composition exactly: where the person stands and how big he is, the crop of the
   person, where the headline sits, its size, line breaks, alignment, letter style, colours, outline/shadow, background
   style and any graphic shapes. Do not invent a different layout.
2. Swap in SB (an <img src="sb.png">) where the reference's person is, at the same size and crop. SB must be large and
   clearly visible on the cover. If the reference has no person, add SB where he fits naturally without covering the text.
3. Replace the reference's words with the headline above. Do NOT copy any other text, names, prices, dates, "PRESENTS"
   labels or other brands' logos from the reference — drop them, or use the brand logo given above where the reference has a logo.
   No empty boxes, placeholder shapes, buttons or bars without a real purpose.
4. The full headline must be inside the canvas and inside y 240–1680px (the 3:4 profile-grid crop), with at least 60px
   side margins. Headline letters at least 90px tall so it reads on a tiny grid tile. No text may be cut off.
5. Technical: <body style="margin:0">, one root <div id="c"> exactly 1080×1920px, position:relative, overflow:hidden.
   Use only local files (sb.png, the logo, brand-font) plus Google Fonts via <link>. No JavaScript. Use {font}.

Write the finished page to cover.html with the Write tool. Reply with one short line describing the layout you copied."""


def _review(angle: str, issues: list[str], round_no: int) -> str:
    probs = "\n".join(f"- {p}" for p in issues) if issues else "- (automatic checks found nothing)"
    return f"""Review round {round_no} for the {render.ANGLES[angle]['label']} cover.
Open reference_9x16.jpg and render.png (your cover.html as rendered) with the Read tool and compare them closely.

Automatic checks on render.png:
{probs}

Fix every automatic problem, then everything that differs from the reference's layout: person position, size and crop;
headline position, size, line breaks and style; background; graphic elements. Also remove anything that looks broken,
empty or out of place, and check the headline is spelled exactly as given and fully readable.
Edit cover.html (keep the same files and rules). If it already matches the reference and nothing is wrong, leave it.
Reply with one short line: what you changed, or "no changes"."""


class CoverJob:
    def __init__(self, angle: str, folder: Path):
        self.angle, self.folder = angle, folder
        self.metrics: dict = {}
        self.note = ""


def prepare(job: CoverJob, ref: Path, sb_cut: Path, sb_photo: Path, kit_files: dict):
    f = job.folder
    f.mkdir(parents=True, exist_ok=True)
    with Image.open(ref) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1400, 1400)); im.save(f / "reference.jpg", quality=90)
        ImageOps.fit(im, (W // 2, H // 2), method=Image.LANCZOS).save(f / "reference_9x16.jpg", quality=90)
    shutil.copy(sb_cut, f / "sb.png")
    with Image.open(sb_photo) as im:
        im = ImageOps.exif_transpose(im).convert("RGB"); im.thumbnail((1200, 1200)); im.save(f / "sb_original.jpg", quality=88)
    if kit_files.get("logo"):
        logo = kit_files["logo"]
        if logo.suffix.lower() == ".svg":
            shutil.copy(logo, f / "logo.svg")
        else:
            with Image.open(logo) as im:
                im.convert("RGBA").save(f / "logo.png")
    if kit_files.get("font"):
        shutil.copy(kit_files["font"], f / ("brand-font" + kit_files["font"].suffix.lower()))


def _render(rnd: "render.Renderer", job: CoverJob, out: Path) -> dict:
    html = job.folder / "cover.html"
    if not html.exists():
        return {"error": "cover.html was not written", "off": [], "sb": 0, "broken": [], "maxFont": 0}
    page = rnd._browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
    try:
        page.goto(html.resolve().as_uri(), wait_until="load", timeout=45000)
        m = page.evaluate(CHECK_JS)
        page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": W, "height": H})
        return m
    except Exception as e:
        return {"error": str(e)[:200], "off": [], "sb": 0, "broken": [], "maxFont": 0}
    finally:
        page.close()


def design_all(jobs: list[CoverJob], heads: list[dict], idea: str, kit: dict, effort: str, say, step=lambda i: None) -> list[dict]:
    """Design, render and review every cover. Returns one dict per job: png path, report, metrics."""
    rounds = REVIEW_ROUNDS.get((effort or "medium").lower(), 1)
    say(f"AI designer: {len(jobs)} covers in parallel · {rounds} review round{'s' if rounds != 1 else ''} each "
        f"(effort {effort or 'default'})")

    def first(job_head):
        job, head = job_head
        cli_ai.check_cancel()
        job.note = cli_ai.agent_task(_brief(job.angle, head, idea, kit), job.folder,
                                     f"designing the {render.ANGLES[job.angle]['label']} cover",
                                     images=[job.folder / "reference_9x16.jpg", job.folder / "sb.png"])
        return job

    def review(job_round):
        job, k = job_round
        cli_ai.check_cancel()
        issues = _issues(job.metrics)
        job.note = cli_ai.agent_task(_review(job.angle, issues, k), job.folder,
                                     f"reviewing the {render.ANGLES[job.angle]['label']} cover (round {k})",
                                     images=[job.folder / "reference_9x16.jpg", job.folder / "render.png"])
        return job

    rnd = render.Renderer()
    try:
        with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
            list(ex.map(cli_ai.carry(first), zip(jobs, heads)))   # helper threads keep the job's AI, account and stop switch
            for job in jobs:
                job.metrics = _render(rnd, job, job.folder / "render.png")
                iss = _issues(job.metrics)
                say(f"{render.ANGLES[job.angle]['label']} draft: {job.note.strip()[:140] or 'designed'}"
                    + (" — ⚠ to fix: " + " · ".join(i.split(":")[0].split(" (")[0] for i in iss) if iss else " — ✓ checks pass"))
            step(7)
            for k in range(1, rounds + 1):
                todo = jobs  # every cover gets a visual review against the reference, even when checks pass
                list(ex.map(cli_ai.carry(review), [(j, k) for j in todo]))
                for job in todo:
                    job.metrics = _render(rnd, job, job.folder / "render.png")
                    iss = _issues(job.metrics)
                    say(f"{render.ANGLES[job.angle]['label']} review {k}: {job.note.strip()[:140] or 'checked'}"
                        + (f" — ⚠ still: {iss[0][:90]}" if iss else " — ✓ checks pass"))
        results = []
        for job in jobs:
            png = job.folder / "render.png"
            if not png.exists():
                raise ValueError(f"The {render.ANGLES[job.angle]['label']} cover couldn't be rendered: {job.metrics.get('error', 'no output')}")
            results.append({"png": png, "report": _report(job.metrics), "metrics": job.metrics})
        return results
    finally:
        rnd.close()
