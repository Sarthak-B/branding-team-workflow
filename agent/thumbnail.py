"""Thumbnail agent entry point.

GitHub Actions:  python -m agent.thumbnail            (reads INPUT_* env vars set by thumbnail.yml)
Local test:      python -m agent.thumbnail --local ./sample-project --idea "..." --variants 2
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

from . import analysis, drive, groq_ai, imaging, render

T0 = time.time()


def log(msg: str):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


analysis.LOG = log


def slug(s: str, n: int = 40) -> str:
    s = re.sub(r"[^A-Za-z0-9₹ ]+", "", s).strip()
    return re.sub(r"\s+", " ", s)[:n].strip() or "thumbnail"


def brand_kit(pf: drive.ProjectFiles) -> dict:
    kit = {}
    logo = next((p for p in pf.logos if p.suffix.lower() == ".png"), None) or (pf.logos[0] if pf.logos else None)
    if logo:
        kit["logo_data_url"] = imaging.data_url(logo)
        if logo.suffix.lower() == ".svg":
            m = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', logo.read_text(errors="ignore"))
            kit["logo_aspect"] = float(m.group(1)) / float(m.group(2)) if m else 3.0
        else:
            with Image.open(logo) as im:
                kit["logo_aspect"] = im.width / im.height
    if pf.fonts:
        kit["font_data_url"] = imaging.data_url(pf.fonts[0])
    c = pf.colors or {}
    hl = c.get("highlight") or c.get("accent")
    if isinstance(hl, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", hl):
        kit["highlight"] = hl.lower()
    return kit


def write_summary(lines: list[str]):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drive-link", default=os.environ.get("INPUT_DRIVE_LINK", ""))
    ap.add_argument("--local", default="", help="local project folder instead of Drive")
    ap.add_argument("--idea", default=os.environ.get("INPUT_IDEA", ""))
    ap.add_argument("--headline", default=os.environ.get("INPUT_HEADLINE", ""))
    ap.add_argument("--variants", type=int, default=int(os.environ.get("INPUT_VARIANTS") or 4))
    ap.add_argument("--style", default=os.environ.get("INPUT_STYLE", "match-reference"))
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    n = max(1, min(4, args.variants))
    if not args.idea.strip():
        sys.exit("idea is required")
    work = Path(tempfile.mkdtemp(prefix="thumb_"))
    out_dir = Path(args.out) if args.out else work / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    log(f"Groq: {'on (' + groq_ai.vision_model() + ')' if groq_ai.available() else 'OFF — using measured fallbacks only'}")

    # 1. Inputs -----------------------------------------------------------
    d = None
    if args.local:
        pf = drive.load_local_project(Path(args.local))
        log("Loaded local project")
    else:
        d = drive.Drive()
        project_id = drive.folder_id_from_link(args.drive_link)
        log(f"Drive auth: {d.auth_kind}")
        pf = d.fetch_project(project_id, work)
    log(f"Inputs: {len(pf.pinterest)} references, {len(pf.sb_photos)} SB photos, "
        f"{len(pf.logos)} logo(s), {len(pf.fonts)} font(s), colors.json {'yes' if pf.colors else 'no'}")
    kit = brand_kit(pf)

    # 2. Rank references --------------------------------------------------
    frames = [imaging.to_frame(imaging.load_rgb(p)) for p in pf.pinterest]
    order = analysis.rank_references(frames, args.idea)
    picks = [order[i % len(order)] for i in range(n)]
    log(f"Reference order: {order} -> using {picks}")

    # 3. Layouts ----------------------------------------------------------
    layouts, cache = [], {}
    for r in picks:
        if r not in cache:
            cache[r] = analysis.extract_layout(frames[r], args.idea)
            L = cache[r]
            log(f"  ref {r}: subject {'measured' if L['subject'].get('present') else 'none'} "
                f"at x={L['subject']['x']:.2f} w={L['subject']['w']:.2f}; headline box x={L['headline_box']['x']:.2f} "
                f"w={L['headline_box']['w']:.2f}; bg={L['background']['type']}; font={L['font_style']}")
        layouts.append(cache[r])

    # 4. SB photos: describe, match pose, cut out --------------------------
    desc = analysis.describe_sb(pf.sb_photos)
    match = analysis.match_sb(layouts, desc)
    log(f"SB photo per variant: {match}")
    cutouts = {}
    for i in sorted(set(match)):
        try:
            cutouts[i] = imaging.cutout(pf.sb_photos[i], work / "cut" / f"sb_{i:02d}.png")
        except Exception as e:
            log(f"  cutout failed for SB photo {i} ({e}); will try another")
    if not cutouts:
        for i, p in enumerate(pf.sb_photos):
            try:
                cutouts[i] = imaging.cutout(p, work / "cut" / f"sb_{i:02d}.png")
                break
            except Exception:
                continue
    if not cutouts:
        sys.exit("Could not find a person in any SB Reference photo.")
    match = [m if m in cutouts else next(iter(cutouts)) for m in match]
    log(f"Cutouts ready: {len(cutouts)}")

    # 5. Headlines --------------------------------------------------------
    heads = analysis.write_headlines(args.idea, n, args.style, args.headline, layouts)
    log("Headlines: " + " | ".join(h["text"] for h in heads))

    # 6. Compose + render -------------------------------------------------
    rnd = render.Renderer()
    pngs, report = [], []
    try:
        for i, (lay, h, sb) in enumerate(zip(layouts, heads, match)):
            tag = chr(65 + i)
            subject = render.place_subject(cutouts[sb], lay["subject"], work, tag) if lay["subject"].get("present", True) else None
            html = render.build_html(lay, h, subject, kit, args.style)
            png = out_dir / f"Variant {tag}.png"
            metrics = rnd.render(html, png)
            read = render.readability(metrics)
            pngs.append(png)
            report.append({"variant": tag, "reference": picks[i], "sb_photo": sb, "headline": h["text"],
                           "font_px": metrics.get("fontSize"), "small_size_px": read["small_size_px"], "readable_small": read["ok"]})
            log(f"  Variant {tag}: font {metrics.get('fontSize')}px, at 168px wide ≈ {read['small_size_px']}px "
                f"{'✓ readable' if read['ok'] else '⚠ small'}{'' if metrics.get('fontLoaded', True) else ' (web font not loaded, used fallback)'}")
    finally:
        rnd.close()
    sheet = out_dir / "Preview - all variants.jpg"
    render.contact_sheet(pngs, sheet)
    (out_dir / "summary.json").write_text(json.dumps({"idea": args.idea, "style": args.style, "variants": report}, indent=2, ensure_ascii=False))

    # 7. Upload -----------------------------------------------------------
    folder_name = f"{dt.datetime.now().strftime('%Y-%m-%d %H%M')} - {slug(args.idea)}"
    if d:
        out_root = d.ensure_folder(project_id, "Output")
        run_folder = d.ensure_folder(out_root, folder_name)
        for p in pngs + [sheet, out_dir / "summary.json"]:
            mime = "image/png" if p.suffix == ".png" else ("image/jpeg" if p.suffix == ".jpg" else "application/json")
            d.upload(run_folder, p, mime)
        log(f"Uploaded {len(pngs)} thumbnails + preview to Drive: Output/{folder_name}")
    else:
        log(f"Saved locally: {out_dir}")

    write_summary([
        "### Thumbnail run ✓",
        f"- Variants: {len(pngs)} · Emphasis: {args.style}",
        f"- Saved to Drive: `Output/{folder_name}`" if d else f"- Saved locally: `{out_dir}`",
        "",
        "| Variant | Headline | Font | Readable at 168px |",
        "|---|---|---|---|",
        *[f"| {r['variant']} | {r['headline']} | {r['font_px']}px | {'✓' if r['readable_small'] else '⚠'} |" for r in report],
    ])
    log("Done")


if __name__ == "__main__":
    try:
        main()
    except (drive.DriveError, groq_ai.GroqError) as e:
        print(f"::error::{e}")
        write_summary([f"### Thumbnail run failed", f"{e}"])
        sys.exit(1)
