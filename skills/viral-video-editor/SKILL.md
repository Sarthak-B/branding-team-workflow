---
name: viral-video-editor
description: Edit raw talking-head, podcast or screen footage into viral 9:16 short-form videos rendered with HyperFrames (HTML + GSAP, local and free, or on HeyGen's cloud). Three styles are frame-verified against reference videos - Kallaway (title, glowing visual, one-word captions, speaker panel), premium talking head (4-colour palette, caption trios, B-roll treatments) and multi-angle podcast clips. Covers speaker framing from a face track, cut-outs, context and assets from links, Pixabay/Pexels B-roll, and training on new styles. Use when the user (or the FlexiFunnels dashboard) gives raw video plus a transcript, context, links or assets and wants a finished edit.
---

# Viral Video Editor v3 (HyperFrames)

Raw footage + transcript + context + assets → a finished 1080×1920 MP4.
You write a JSON **plan** (scenes on the A-roll timeline). `scripts/plan_to_hf.py` compiles it into a **HyperFrames
project**: an `index.html` root plus one sub-composition per scene, a captions track and the voice track. HyperFrames
then checks it and renders it. Before every edit, read `references/lessons-learned.md`: it records what failed before.

## 0. Setup (once per machine)
- Node.js **22.19+** and FFmpeg. Install the CLI with `npm i -g hyperframes@0.10.33` (or let `npx --yes hyperframes@0.10.33` fetch it), then run `hyperframes browser ensure` and `hyperframes doctor`.
- Python 3.10+ with opencv-python-headless, numpy and requests. That is enough for face tracking, B-roll fetching and the compiler.
- Optional extras:
  - `HEYGEN_API_KEY` (or `hyperframes auth login`) for cloud renders.
  - `PIXABAY_API_KEY` / `PEXELS_API_KEY` for stock B-roll.
  - `GROQ_API_KEY` for vision ranking of B-roll.
- `HYPERFRAMES_BIN` overrides how the CLI is called.

## 1. Edit type, then style
If `brief.md` names an **Edit type**, read its file first and follow its structure and rules. The style below is how it looks.
| Edit type (dashboard) | Read | What it is |
|---|---|---|
| **Make Reel** | references/reel-edit.md | A creator's own reel, cut for its content type (educational, story, listicle, tutorial, news, vlog) |
| **Edit Ad** | references/ad-edit.md | SB Sir / FlexiFunnels ad: Hook → Problem → Solution → Proof → Offer + CTA, Saurabh Bhatnagar name call-out |
| **Event Edit** | references/event-edit.md | Promo for a webinar, workshop, summit, launch or meetup: event card, date twice, speaker, takeaways, register CTA |

### Pick the style
| Ask / footage | Style | Read |
|---|---|---|
| Explainer, business/education, "Kallaway", lots of animation, max retention | **Kallaway** (`kstack`/`kfull`/`kend`) | references/kallaway-style.md |
| Premium/cinematic talking head, colours from the footage, elegant captions | **Premium** (`phook`/`paroll`/`pbroll`/`pfull`/`pcutout`) | references/premium-talking-head.md |
| Long podcast/interview → clips | **Podcast clipper**, then finish in Premium | references/podcast-clipper.md |
| "Learn this style" + reference videos | **Train** | references/train-new-style.md |
If the style isn't given, choose it from the content and say which one you chose. Don't stop to ask when running unattended.

## 2. Intake (one working folder; every path in the plan is relative to it)
```bash
python3 $SKILL/scripts/face_track.py raw.mp4          # → raw.faces.json (ALWAYS: drives all speaker framing)
```
- **Transcript:** the dashboard sends `raw.words.json` (`[{"w","s","e"}]`, seconds). Use it as `plan.words`. With no
  transcript at all, use `scripts/transcribe.py` or `scripts/align_script.py raw.mp4 script.txt`.
- Use the ORIGINAL footage as `aroll.src`, 16:9 or 9:16, and never pre-crop it. The face track frames every shot.
- **Context from links:**
  - Pages: `hyperframes capture <url> --json` (assets, screenshots, colours, text). If it writes BLOCKED.md or `ok:false`, stop using that site.
  - Fallback: `python3 $SKILL/scripts/fetch_assets.py site <url> -o assets/site`. Read what comes back and look at the images.
  - Direct image or video links are reference B-roll. Use them as they are, or match their look.
- **Stock and B-roll:**
  - Files in `assets/stock/` with `stock.json` (Pixabay: tags, query, size) are ready to use. Pick the clips that literally show what is being said.
  - For more, give a scene `"broll": {"query": "...", "line": "..."}` and run `python3 $SKILL/scripts/broll.py resolve plan.json` (library first, then Pixabay/Pexels). Read `references/broll.md`.
- Logos by name (`{"logo": "whatsapp"}`), icons by lucide name (`"icon": "phone-call"`).
- Never invent real-looking numbers, documents or profiles. Use only what the transcript, context or site provides.

## 3. Plan (beat sheet first, then plan.json)
Read the whole transcript. Write a beat sheet (`time | line | scene + visual | title | why`), then plan.json
(`references/plan-schema.md`). Anchor every scene `start` to the first word of its beat in the words file.
- **Kallaway:** about 40 scenes per 100 s.
  - About 25% `kfull`; the rest `kstack` with ONE focal visual that matches what is said.
  - Titles are 2–5 words with an `*italic*` or `[box]` accent. End with `kend`.
  - Use the brand colour as `theme.accent`.
- **Premium:**
  - Scene 1 is `phook` (+ name and role).
  - Then one `paroll` per 6–8-word phrase. `special` = the one word that matters; alternate `zoom` 1 / 1.12.
  - Use `pbroll` (stock/reference clips with a grade and fx) and `pfull` whenever something can be shown or a number is said.
- **Something no scene type covers?** Use `"type": "html"`: your own markup + GSAP lines on `tl`. Prefix ids with the scene number.
- Transitions: mostly cuts. Use `blur`/`whip`/`flash` on topic changes and `push` on chapters.

## 4. Check → render
```bash
python3 $SKILL/scripts/plan_to_hf.py plan.json -o project --check                 # lint + layout + contrast; fix every error
python3 $SKILL/scripts/plan_to_hf.py plan.json -o project --snapshot 1,12.4,40    # PNGs in project/snapshots: LOOK at them
python3 $SKILL/scripts/plan_to_hf.py plan.json -o project --render local --output final.mp4   # free, on this machine
python3 $SKILL/scripts/plan_to_hf.py plan.json -o project --render cloud           # HeyGen cloud (billed per minute)
```

- **Check the speaker first.** The face must be fully visible, with the eyes in the upper third, the chin not cut by the panel, and nothing over the face.
- **Then check the style:**
  - The title is readable and on brand.
  - The visual fills about 85% of the width.
  - There is one accent focal point.
  - Captions sit in their slot.
  - Everything is inside the 9:16 safe zone (y 150–1250 for graphics).
- Warnings about file size or density from `check` are fine. Fix errors.
- Advanced edits: open `project/` in HyperFrames Studio (`hyperframes preview`). Each scene is `compositions/sNN.html`.

## Files
- `scripts/plan_to_hf.py`: plan → HyperFrames project, plus check, snapshot and render.
- `hf/`: fonts, GSAP, lucide icons and simple-icons logos, all bundled so renders never fetch.
- `scripts/`:
  - face_track.py, transcribe.py, align_script.py
  - fetch_assets.py (site crawl), broll.py (library + Pixabay/Pexels), cutout_image.py, matte_video.py
  - track_object.py, palette.py, podcast_cut.py, analyze_reference.py
- `references/`: reel-edit, ad-edit, event-edit (edit types), plan-schema, kallaway-style, premium-talking-head, podcast-clipper, broll, lessons-learned, train-new-style, style-template.
