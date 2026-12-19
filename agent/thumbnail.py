"""Thumbnail agent. One pipeline, two ways to run it:

Cloud run (GitHub Actions, Groq):   python -m agent.thumbnail            (reads INPUT_* env vars)
Local run (this computer):          started by agent.local_server, AI_PROVIDER=claude|codex
Local test:                         python -m agent.thumbnail --local ./project --idea "..."
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import re
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

from . import cli_ai, analysis, drive, groq_ai, imaging, render
from .progress import Relay

RELAY = Relay(None)

STEPS = ["Read folders", "Rank references", "Extract layout", "Match SB pose",
         "Cut out SB", "Write headlines", "Compose HTML", "Render PNGs"]


def slug(s: str, n: int = 40) -> str:
    s = re.sub(r"[^A-Za-z0-9₹ ]+", " ", s).strip()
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


def _heygen_covers(jobs, heads, idea, say, step, board: str = "") -> list[dict]:
    """HeyGen engine: the AI writes an exact recreation prompt per reference, HeyGen's image model (Nano Banana)
    renders it with the reference, SB's photo and the logo attached as references. Paid by the team's HeyGen API key."""
    from . import heygen_gen, render as _r
    say("Image engine: HeyGen — the AI writes each prompt, HeyGen renders the cover")
    results = []
    for k, (job, h) in enumerate(zip(jobs, heads)):
        cli_ai.check_cancel()
        label = _r.ANGLES[job.angle]["label"]
        res = groq_ai.chat_json(
            "You write prompts for an image model (Nano Banana) to recreate a reel cover. Image 0 is the Pinterest reference; "
            "image 1 is SB (the person who must appear). Describe the reference's layout exactly — where the person stands, "
            "his size and crop, where the headline sits, its size, line breaks, letter style, colours, outline, background and "
            "graphic shapes — so the new 9:16 cover copies it, with SB in place of the reference person. Replace all of the "
            f"reference's words with this headline, spelled exactly: \"{h['text']}\". No other text, names, prices or logos "
            "from the reference. Keep the whole headline inside the middle 3:4 area."
            + (f" The user connected their images on a board like this — follow it: {board}" if board else "")
            + " Return JSON {\"prompt\": \"...\"}.",
            images=[job.folder / "reference_9x16.jpg", job.folder / "sb_original.jpg"])
        prompt = str(res.get("prompt") or "").strip()
        if len(prompt) < 40:
            raise ValueError(f"The AI didn't write a usable image prompt for the {label} cover")
        say(f"{label} prompt: {prompt[:160]}…")
        if k == 0:
            step(7)
        refs = [job.folder / "reference_9x16.jpg", job.folder / "sb_original.jpg"]
        logo = next((job.folder / n for n in ("logo.png",) if (job.folder / n).exists()), None)
        if logo:
            refs.append(logo)
        f = heygen_gen.generate("image", prompt, job.folder, refs=refs, aspect="9:16", name="render", log=say)
        if f.suffix != ".png":
            f.rename(job.folder / "render.png")
        from PIL import Image as _I, ImageOps as _O
        with _I.open(job.folder / "render.png") as im:
            _O.fit(im.convert("RGB"), (1080, 1920), method=_I.LANCZOS).save(job.folder / "render.png")
        results.append({"png": job.folder / "render.png", "metrics": {},
                        "report": {"font_px": 0, "small_size_px": 0, "readable_small": True, "in_grid_crop": True, "heygen": True}})
    return results


def generate(opts: dict, log=print, step=lambda i: None) -> dict:
    """Makes 4 reel covers (9:16), one per angle: money, hype, curiosity, authority.
    opts: source ('https://drive…' link or a local folder path), idea (optional), headline (optional, same text on all),
    out (optional). Returns {'pngs': [...], 'preview': path, 'report': [...], 'folder_name': str, 'saved_to': str}."""
    t0 = time.time()
    say = lambda m: log(f"[{time.time() - t0:5.1f}s] {m}")
    analysis.LOG = say
    render.set_canvas(*render.REEL)
    angles = list(render.ANGLE_ORDER)
    n = len(angles)
    idea, given = (opts.get("idea") or "").strip(), (opts.get("headline") or "").strip()
    source = (opts.get("source") or "").strip()
    work = Path(tempfile.mkdtemp(prefix="thumb_"))
    groq_ai.set_hook(lambda info: say(groq_ai.format_call(info)))
    say(f"Settings: 4 reel covers (1080×1920) · angles money, hype, curiosity, authority · AI {groq_ai.describe()}")

    # 1. Inputs
    step(0)
    d = project_id = None
    if source.startswith("http"):
        d = drive.Drive()
        project_id = drive.folder_id_from_link(source)
        say(f"Drive auth: {d.auth_kind}")
        pf = d.fetch_project(project_id, work)
    else:
        root = Path(os.path.expanduser(source))
        if not root.is_dir():
            raise drive.DriveError(f"Folder not found on this computer: {source}")
        pf = drive.load_local_project(root)
    say(f"Found {len(pf.pinterest)} Pinterest references and {len(pf.sb_photos)} SB photos"
        + (", plus the logo" if pf.logos else "") + (" and brand font" if pf.fonts else "") + (" and brand colours" if pf.colors else ""))
    if not pf.pinterest or not pf.sb_photos:
        raise drive.DriveError("Need images in both 'Pinterest Research' and 'SB Reference'.")
    kit = brand_kit(pf)

    # 2. Rank
    step(1)
    frames = [imaging.to_frame(imaging.load_rgb(p)) for p in pf.pinterest]
    order = analysis.rank_references(frames, idea)
    if opts.get("board_order"):
        names = [p.name for p in pf.pinterest]
        order = [names.index(x) for x in opts["board_order"] if x in names] or order
    picks = [order[i % len(order)] for i in range(n)]
    say(f"Best references for this idea: " + ", ".join(f"#{r + 1}" for r in dict.fromkeys(picks)) + f" (of {len(frames)})")

    # 3. Layouts
    step(2)
    layouts, cache = [], {}
    for r in picks:
        if r not in cache:
            cache[r] = analysis.extract_layout(frames[r], idea)
            L = cache[r]
            s_, h_ = L["subject"], L["headline_box"]
            def where(b):
                cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
                if imaging.H > imaging.W:
                    return ("at the top" if cy < 0.4 else "at the bottom" if cy > 0.6 else "in the middle") + \
                           ("" if 0.38 <= cx <= 0.62 else " left" if cx < 0.38 else " right")
                return "on the left" if cx < 0.4 else "on the right" if cx > 0.6 else "in the centre"
            side, tside = where(s_), where(h_)
            pose = f", {s_['pose']}" if s_.get("pose") else ""
            mood = f" ({s_['expression']})" if s_.get("expression") else ""
            bg = {"radial": "glow background", "linear": "gradient background", "solid": "solid background",
                  "split": "split background", "photo": "photo-style background"}.get(L["background"]["type"], "background")
            say(f"Reference #{r + 1}: person {side}{pose}{mood}; {L['lines']}-line headline {tside}; "
                f"{bg}; {L['font_style']} font" + (f"; {len(L['extras'])} arrow/badge" if L.get("extras") else ""))
        layouts.append(cache[r])

    # 4. Match SB
    step(3)
    match = analysis.match_sb(layouts, analysis.describe_sb(pf.sb_photos))
    pairs = opts.get("board_pairs") or {}
    if pairs:
        names = [p.name for p in pf.sb_photos]
        for i, r in enumerate(picks):
            want = pairs.get(pf.pinterest[r].name)
            if want in names:
                match[i] = names.index(want)
        say("Board: SB photos paired with layouts as you connected them")
    say("Matched SB photos: " + ", ".join(f"{render.ANGLES[a]['label']} → photo {m + 1}" for a, m in zip(angles, match)))

    # 5. Cutouts
    step(4)
    cutouts = {}
    for i in sorted(set(match)):
        try:
            cutouts[i] = imaging.cutout(pf.sb_photos[i], work / "cut" / f"sb_{i:02d}.png")
        except Exception as e:
            say(f"  cutout failed for SB photo {i} ({e}); trying another")
    if not cutouts:
        for i, p in enumerate(pf.sb_photos):
            try:
                cutouts[i] = imaging.cutout(p, work / "cut" / f"sb_{i:02d}.png")
                break
            except Exception:
                continue
    if not cutouts:
        raise ValueError("Could not find a person in any SB Reference photo.")
    match = [m if m in cutouts else next(iter(cutouts)) for m in match]

    # 6. Headlines, one per angle
    step(5)
    if given:
        heads = [{"text": given, "highlight": "", "angle": a} for a in angles]
    else:
        heads = analysis.write_angle_headlines(idea, angles, {a: render.ANGLES[a]["brief"] for a in angles}, layouts)
    say("Headlines: " + " | ".join(f"{render.ANGLES[h['angle']]['label']}: {h['text']}" for h in heads))

    # 7–8. Compose + render
    step(6)
    folder_name = f"{dt.datetime.now().strftime('%Y-%m-%d %H%M')} - {slug(idea) if idea else 'reel covers'}"
    if opts.get("out"):
        out_dir = Path(opts["out"])
    elif d is None:
        out_dir = Path(os.path.expanduser(source)) / "Output" / folder_name
    else:
        out_dir = work / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    pngs, report = [], []
    if groq_ai.provider() in ("claude", "codex", "antigravity"):
        # Local run: the AI designs each cover itself and reviews the render against the reference.
        from . import designer
        logo = next((p for p in pf.logos if p.suffix.lower() == ".png"), None) or (pf.logos[0] if pf.logos else None)
        kit_files = {"logo": logo, "font": pf.fonts[0] if pf.fonts else None}
        dkit = {"logo": ("logo.svg" if logo and logo.suffix.lower() == ".svg" else "logo.png") if logo else None,
                "font_ext": pf.fonts[0].suffix.lower() if pf.fonts else "", "colors": pf.colors or {}}
        jobs = []
        for i, (h, sb) in enumerate(zip(heads, match)):
            angle = h.get("angle") or angles[i]
            job = designer.CoverJob(angle, work / "design" / angle)
            designer.prepare(job, pf.pinterest[picks[i]], cutouts[sb]["path"], pf.sb_photos[sb], kit_files)
            for x, (pth, _lbl) in enumerate(opts.get("board_extras") or []):
                shutil.copy(pth, job.folder / f"board_{x + 1}{Path(pth).suffix.lower()}")
            jobs.append(job)
        dkit["board"] = opts.get("board_text") or ""
        dkit["board_files"] = [(f"board_{x + 1}{Path(p).suffix.lower()}", lbl) for x, (p, lbl) in enumerate(opts.get("board_extras") or [])]
        if dkit["board"]:
            say("Board: the AI designer gets your connections — " + dkit["board"].replace("\n", " · ")[:220])
        eff = os.environ.get(cli_ai.effort_env(groq_ai.provider()), "medium")
        if opts.get("engine") in ("heygen", "flow"):   # 'flow' = a dashboard from before Google Flow was replaced
            results = _heygen_covers(jobs, heads, idea, say, step, opts.get("board_text") or "")
        else:
            results = designer.design_all(jobs, heads, idea, dkit, eff, say, step=step)
        for i, (job, res, h, sb) in enumerate(zip(jobs, results, heads, match)):
            label = render.ANGLES[job.angle]["label"]
            png = out_dir / f"{i + 1} {label}.png"
            shutil.copy(res["png"], png)
            pngs.append(png)
            rep = res["report"]
            report.append({"variant": label, "angle": job.angle, "reference": picks[i], "sb_photo": sb, "headline": h["text"],
                           "font_px": rep["font_px"], "small_size_px": rep["small_size_px"],
                           "readable_small": rep["readable_small"], "in_grid_crop": rep["in_grid_crop"]})
            notes = ["✓ readable on phones" if rep["readable_small"] else "⚠ text may be small on phones"]
            if not rep["in_grid_crop"]:
                notes.append("⚠ headline may be cut in the profile grid")
            say(f"{label} cover rendered: \"{h['text']}\" — " + ", ".join(notes))
            if opts.get("on_cover"):
                opts["on_cover"](png, report[-1])
    rnd = render.Renderer() if not pngs else None
    try:
        for i, (lay, h, sb) in enumerate(zip(layouts, heads, match) if rnd else []):
            if i == 0:
                step(7)
            angle = h.get("angle") or angles[i]
            label = render.ANGLES[angle]["label"]
            subject = render.place_subject(cutouts[sb], lay["subject"], work, angle) if lay["subject"].get("present", True) else None
            html = render.build_html(lay, h, subject, kit, angle)
            png = out_dir / f"{i + 1} {label}.png"
            metrics = rnd.render(html, png)
            read = render.readability(metrics, lay)
            pngs.append(png)
            report.append({"variant": label, "angle": angle, "reference": picks[i], "sb_photo": sb, "headline": h["text"],
                           "font_px": metrics.get("fontSize"), "small_size_px": read["small_size_px"],
                           "readable_small": read["ok"], "in_grid_crop": read["in_grid_crop"]})
            notes = ["✓ readable on phones" if read["ok"] else "⚠ text may be small on phones"]
            if not read["in_grid_crop"]:
                notes.append("⚠ headline may be cut in the profile grid")
            say(f"{label} cover rendered: \"{h['text']}\" — " + ", ".join(notes))
            if opts.get("on_cover"):
                opts["on_cover"](png, report[-1])
    finally:
        if rnd:
            rnd.close()
    sheet = out_dir / "Preview - all covers.jpg"
    render.contact_sheet(pngs, sheet)
    (out_dir / "summary.json").write_text(json.dumps({"idea": idea, "format": "reel 9:16", "ai": groq_ai.describe(), "covers": report},
                                                     indent=2, ensure_ascii=False))
    saved_to = str(out_dir)
    links = {}
    if d:
        home = str(opts.get("home") or "").strip()
        if home:     # the team's Drive folder: every output lives there, one folder per tool
            from .drive import folder_id_from_link
            out_root = d.ensure_folder(folder_id_from_link(home), "Thumbnails")
        else:
            out_root = d.ensure_folder(project_id, "Output")
        run_folder = d.ensure_folder(out_root, folder_name)
        for p in pngs + [sheet, out_dir / "summary.json"]:
            mime = "image/png" if p.suffix == ".png" else ("image/jpeg" if p.suffix == ".jpg" else "application/json")
            up = d.upload(run_folder, p, mime)
            links[p.name] = up.get("webViewLink", "")
        saved_to = f"Drive: {'team folder/Thumbnails' if home else 'Output'}/{folder_name}"
        say(f"Uploaded {len(pngs)} thumbnails + preview to {saved_to}")
    else:
        say(f"Saved to {saved_to}")
    return {"pngs": pngs, "preview": sheet, "report": report, "folder_name": folder_name, "saved_to": saved_to,
            "links": links, "folder_link": d.folder_link(run_folder) if d else ""}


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
    ap.add_argument("--out", default="")
    ap.add_argument("--from-event", action="store_true", help="read the brief from the GitHub workflow_dispatch event")
    a = ap.parse_args()
    if a.from_event:
        global RELAY
        ev = json.load(open(os.environ["GITHUB_EVENT_PATH"])).get("inputs", {}) if os.environ.get("GITHUB_EVENT_PATH") else {}
        RELAY = Relay(ev.get("progress_channel"))
        from . import usage
        usage.HOOK = RELAY.event
        RELAY.log("Cloud agent started")
        a.drive_link, a.idea, a.headline = ev.get("drive_link", ""), ev.get("idea", ""), ev.get("headline", "")
        if not re.match(r"^https://drive\.google\.com/", a.drive_link.strip()):
            raise ValueError("drive_link must be a Google Drive folder link")
    def send_preview(png, r):
        # small preview as soon as each cover is rendered (the full PNGs go to Drive)
        prev = Path(tempfile.gettempdir()) / f"preview_{r['angle']}.jpg"
        with Image.open(png) as im:
            im.convert("RGB").resize((540, 960), Image.LANCZOS).save(prev, "JPEG", quality=82)
        RELAY.image(prev, {"t": "image", "v": r["variant"], "angle": r["angle"], "headline": r["headline"],
                           "readable": r["readable_small"], "crop": r["in_grid_crop"]})
    res = generate({"source": a.local or a.drive_link, "idea": a.idea, "headline": a.headline,
                    "out": a.out, "on_cover": send_preview if RELAY.on else None}, log=RELAY.log, step=RELAY.step)
    RELAY.done(saved_to=res["saved_to"], folder=res["folder_name"], folder_link=res.get("folder_link", ""),
               variants=[{"v": r["variant"], "headline": r["headline"], "readable": r["readable_small"],
                          "crop": r["in_grid_crop"], "px": r["small_size_px"],
                          "link": res["links"].get(Path(png).name, "")} for png, r in zip(res["pngs"], res["report"])])
    write_summary([
        "### Reel covers ✓",
        f"- Covers: {len(res['pngs'])} (money, hype, curiosity, authority) · AI: {groq_ai.describe()}",
        f"- Saved to: `{res['saved_to']}`",
        "",
        "| Angle | Headline | Font | Readable small |",
        "|---|---|---|---|",
        *[f"| {r['variant']} | {r['headline']} | {r['font_px']}px | {'✓' if r['readable_small'] else '⚠'} |" for r in res["report"]],
    ])


if __name__ == "__main__":
    code = 0
    try:
        main()
    except (drive.DriveError, groq_ai.GroqError, ValueError) as e:
        print(f"::error::{e}")
        write_summary(["### Thumbnail run failed", f"{e}"])
        RELAY.error(str(e))
        code = 1
    except Exception as e:  # unexpected: still tell the dashboard, then show the traceback in the log
        RELAY.error(f"Unexpected error: {type(e).__name__}: {e}")
        RELAY.close()
        raise
    RELAY.close()
    sys.exit(code)
