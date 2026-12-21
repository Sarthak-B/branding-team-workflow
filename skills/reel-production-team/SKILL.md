---
name: reel-production-team
description: Plan, build, or audit animation-heavy talking-head reels and SaaS ads using the BUILDER_2 production roles, Kallaway-style scene choreography, presenter compositing, sound design and technical sanity checks. Use for a coordinated reel production pass, a motion breakdown, or final reel QA.
---

# Reel production team

Use the roles below as sequential responsibilities. One editor can perform them all. Name a contributor or tool as used only when it actually participated. Respect the requested scope. For an edit, make and review the export. For a breakdown, provide a timecoded analysis. For an audit, report findings with timestamps and fixes.

## What produced the reference

BUILDER_2 used the clip-ads skill for editorial and motion guidance. Its final cut used a local Python renderer. The earlier reference study supplied the timing and layout observations. The roles below formalize that workflow. They do not imply separate people or agents.

- Use clip-ads when available for its broader scene library and caption guidance. This skill includes the essentials to work independently.
- FFprobe reads stream metadata. FFmpeg extracts audio and frames, decodes footage, mixes sound effects and encodes the deliverable. PyAV decodes exact review frames. Faster-whisper helped study earlier references. Check the working clip by ear, especially Hindi-English switches and brand names.
- Pillow draws typography, layered screens, masks and camera crops. NumPy creates grain, gradients, glows and audio waveforms. SciPy filters mask edges. Python wave writes the effects track. The reference used NVIDIA NVENC for H.264. Use libx264 if NVENC is unavailable. Other editors can implement the same timing.
- Distinguish reference inspection, asset creation, animation and delivery. Never claim to have used a tool merely because it is installed.

## Roles and handoffs

| Role | Decision and output | Check before handoff |
|---|---|---|
| Producer and creative director | Identify the audience, promise, proof, offer, action and requested deliverable. Choose the visual reference. | Preserve supplied qualifiers and dates. Flag conflicting offers or unsupported claims. |
| Reference analyst | Inspect the actual vertical example inside the tutorial. Mark settled layouts, motion direction, cut frame and time to settle. | Separate tutorial callouts from the reel's graphics. Identify estimates explicitly. |
| Dialogue editor | Listen to the full track, align phrases, trim only as appropriate and mark gestures worth retaining. | Play audio alone. The argument and offer must survive every cut. |
| Storyboard artist | Assign each phrase a subject, visual, transition, landing, hold and exit. | Each reveal answers a viewer question. Leave an uninterrupted reading interval. |
| Art director and UI designer | Prepare editable headings, icons, panels, chart layers, phone, website cards and CTA. | Use real screens when supplied. Label mockups as examples. Preserve names, amounts and proportions. |
| Motion designer | Build camera moves on parent groups and local reveals on child layers. | Follow one object through the transition. No unintended drift, clipping or competing accents. |
| Compositor and caption editor | Integrate live footage, isolate the head where appropriate and set timed phrase captions. | Inspect hair, hands, mouth, contrast, mobile controls and caption boundaries in motion. |
| Sound designer | Keep voice continuous. Add short clicks, airy swishes and soft low impacts on selected actions. | Listen on a small speaker. Remove any effect masking a consonant. |
| Render engineer and reviewer | Export a new version, decode it, inspect selected frame ranges, listen and report issues. | Fix defects and repeat affected checks before delivery. |

Keep a compact working record for each beat with source time, words, focal point, incoming motion, settled frame, outgoing motion, graphic source and sound cue. Use absolute timestamps to avoid rounding drift.

## Rebuild the visual language

On a 1080 × 1920 canvas, start with a near-black grid and soft central red light or an off-white paper grid with faint dots. For the reference look use charcoal #111114, paper #F7F6F1, red #FF3041 and white. Add restrained grain. Keep red concentrated on the current action. Adapt to the requested brand.

- Set a bold sans headline near y=180 and a contrasting italic phrase near y=270. The reference uses Arial Bold and Georgia Italic. Wipe a thin underline beneath the italic over 0.5 s. Fit the text to about 880 px. Reflow before reducing legibility.
- Keep the graphic stage above y=1116. Center the main object around (540, 690). Keep one short spoken phrase near y=1155. Use readable Roman-script Hinglish for this reference unless the user asks otherwise.
- Center a 930 px wide presenter crop with rounded upper corners near y=1410. Allow the head to extend above the edge toward y=1260 using a tracked matte. Test the actual background at different head positions. If color separation fails, use a clean rounded crop with more headroom. A warm foreground threshold from one recording is unsafe to reuse blindly.
- On a return to the full speaker, expand the window and move the live crop upward together. Anchor the eyes. Put captions on a soft lower gradient and keep the mouth and phone gesture visible.

## Motion recipes

Use seconds. Normalize progress x to [0,1]. Use 1−(1−x)³ for arrivals, 3x²−2x³ for gradual pushes, and 6x⁵−15x⁴+10x³ for a complete travel move that settles at both ends.

| Action | Implementation |
|---|---|
| Vertical exchange | Over 0.64 s translate the old panel from 0 to −1116 px and the next from +1116 to 0. Clip to the stage. Keep the presenter anchored. |
| Horizontal exchange | Use the same 0.64 s curve over one canvas width. Keep both panels on one track. Apply horizontal blur only while moving. |
| Motion blur | Let blur peak near peak velocity and vanish at rest. The Python version reduced resolution along the travel axis and restored it. Prefer directional motion sampling when available. |
| Proof zoom | Start with several small examples. Over 0.72 s enlarge the selected page from about 268 to 720 px wide. Push the neighbors toward the edges and unwind their slight rotation. |
| Rapid page slides | Move one page pitch per 0.36–0.42 s. Synchronize the title, page and active index. Keep the label fixed long enough to read. |
| Speaker reveal | Center a 0.60 s expansion on the clause boundary. Replace the graphic area with the live take. Use a subtle 5% push or a motivated closer crop, returning smoothly before the next window. |
| Stagger and settle | Offset related icons by 0.06–0.14 s. Reveal a connector before the receiving node lights. A cursor compresses briefly at contact, followed by the visible result. |
| Direct cut | Use a clean crop or angle cut on emphasis when the next detail needs immediate visibility. Keep speech uninterrupted. |

## BUILDER_2 sequence map

Use these as worked examples. Retiming follows the new speech. Keep the same example product across prompts, pages, confirmations and final previews.

| Original time | Visual construction |
|---|---|
| 0.00–2.68 | Reveal a field of audience icons in a radial wave. Move a white highlight through muted icons and settle on red. Treat it as a visual symbol, not a literal headcount. |
| 2.68–5.31 | Slide up into four descending red trapezoids. Stagger the labels from idea through automation, then resolve into a LIVE badge. |
| 5.31–7.24 | Expand the presenter for the real phone gesture. |
| 7.24–10.71 | Orbit six upright icons around a rotating central mark. Keep icon orientation stable while positions move. |
| 10.71–12.94 | Slide into a light prompt panel. Type the example, move the caret by measured text width and ease the pointer onto submit. |
| 12.94–15.70 | Return to the speaker for context. |
| 15.70–17.96 | Zoom into a three-page website fan. Slide sales page → checkout → confirmation on the corresponding words. |
| 17.96–23.02 | Draw cubic curves from a hub to domain, payment, lead and sales nodes. Send a bright dot down each active line and check the destination. |
| 23.02–24.92 | Give the speaker the summary. |
| 24.92–30.18 | Animate the phone request, phase-shift three typing dots, reveal Done, then slide to the same website expanding into a live preview. |
| 30.18–36.54 | Use a speaker bridge, then activate one of four funnel choices per spoken item. Keep completed choices checked. |
| 36.54–43.05 | Punch in on the benefit. Present a demo thumbnail with play control, moving progress line and pointer. |
| 43.05–end | Keep the pointing gesture. Finish on a registration card with one cursor landing and one clear action. |

## Sanity checks and release

1. Check source and intended timeline separately. Preserve originals. Confirm the spoken offer, captions, example labels and CTA agree. Never convert an illustrative screen into apparent verified evidence.
2. Preview at phone size, muted and with sound. Read each headline once. Inspect the first frame, last frame and frames on both sides of every high-speed transition. Check masks for background fragments, captions over faces, line jumps, blur after landing, accidental flashes and blank seams.
3. For the reference, each 30000/1001 presenter frame supports two distinct graphic evaluations at 60000/1001. Preserve real footage cadence. Set motion by time and render intermediate graphic positions. Use the project's requested rate if different.
4. Export H.264, yuv420p, AAC and fast-start MP4 for typical vertical delivery. Run the bundled checker on the actual export. Example for the original timeline only:

```sh
python scripts/sanity.py "BUILDER-2-Kallaway.mp4" --size 1080x1920 --fps 59.94 --seconds 50.884
```

Resolve the script relative to this skill directory and pass an absolute video path when working elsewhere. Adapt or omit optional targets. The script reads the full file and flags decode failures, stream discrepancies, potential black intervals or suspicious peaks. Exit 0 means the automated checks found no flags. Read any messages on a nonzero exit. Review intentional dark transitions manually. Audio peak alone does not establish perceived loudness or lip sync.

5. For an edit, deliver the verified video with duration, dimensions, cadence, substituted assets and remaining limitations. For a review, give the timestamp, observed defect and correction for each finding. Report only checks actually completed.

