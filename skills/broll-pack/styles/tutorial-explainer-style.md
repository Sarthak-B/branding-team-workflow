---
name: tutorial-explainer-style
description: Edit a 16:9 YouTube tutorial / breakdown / "how I built this" video in the premium explainer look - dark navy studio stage with vertical light stripes and a blue floor glow, or a light Figma-style grid canvas with selection handles; glowing app-icon "skill" cards; word-by-word text reveals with a blue highlight block; handwritten annotation arrows that label parts of a design; floating phone-card galleries; AI chat UI mockups; speaker/guest timeline bars; blur-in transitions; numbered principle badges. Use for long-form tutorials, product walkthroughs, "breakdown" videos and course promos, or when the user says "explainer style", "breakdown video", "YouTube tutorial edit", "like the skills videos".
---

# Tutorial explainer style (16:9)

The look of the three reference videos themselves (how the presenter edits his own tutorials). Two stages, one system.
Reference frames: `references/frames/` (p_* = dark stage, k_* = light canvas, c_* = podcast skill video).

## Stages
**Dark stage** (default; principles + podcast videos)
- Background near-black navy `#030207`→`#000308`, **thin vertical light stripes** (1–2 px, ~40 px apart, fading up from the bottom) and a **blue floor glow** at the bottom (`#223A5A`, radial, 30 % height). Feels like a lit studio floor.
- Cards: rounded 16–20 px, thin light-grey stroke (`rgba(255,255,255,.25)`), slight bevel/glass edge, soft shadow.
- Hero text: white, a light blue glowing gradient for titles (`#9FD6FF`→`#5BB8F5`, outer glow).

**Light canvas** (Kallaway breakdown)
- Off-white `#EDEDE9` with a **design-tool grid** (major 256 px / minor 32 px lines, ~8 % grey) and **dashed blue guide lines** + **blue square selection handles** on the active object (Figma-like).
- Frames on the canvas cast a soft long shadow. The camera pans/zooms across the canvas between groups of items.

## Animation vocabulary (use these, they are the style)
| Move | How |
|---|---|
| **Skill/app icon card** | rounded-square dark glass tile with a white 3D icon, **soft blue halo** behind, glowing gradient label underneath; inputs → icon → output connected by thin lines with a travelling dot (c_7) |
| **Word-by-word text reveal** | regular sans (Urbanist / Inter 400), words fade+blur in on speech timing; **key phrase gets a solid blue highlight block** (`#2D5BE3`, white bold text) or turns blue bold; next words still greyed (k_85) |
| **Pill emphasis** | key word inside an outlined glowing pill ("after **November 15**") |
| **Handwritten annotations** | handwritten-style font labels with thin curved arrows drawing on (stroke-dashoffset) pointing at parts of a design ("cast shadow", "cinematic text", "his name") |
| **Phone-card gallery** | 9:16 reel cards floating at different depths; far ones blurred; slow parallax drift; a row/grid of cards that the camera flies along (k_19, p_54) |
| **Fly-through blur** | transition = fast push with motion blur / defocus to the next group (p_236, k_24) |
| **Numbered badges** | rounded-square coloured number tiles (blue, purple, teal, navy) popping in one by one for "principle 1…5" chapters; or glowing 3D cubes for principles |
| **Palette swatches** | big rounded colour squares with hex label + name dropping into a row; magnifier circles pick colours off the footage (p_100–p_136) |
| **Speaker timeline** | rows labelled "Interviewer"/"Guest" with white and sky-blue (`#77CAFE`) blocks growing left→right; thumbnail strip under it with angle-change dots (c_57) |
| **AI chat mockup** | clean chat UI ("What are we working on today?" style prompt box), reference thumbnails dropping into the input, cursor click, then the result card (c_22, c_82) |
| **Checklist reveal** | blue circular ticks appearing next to short lines ("An awesome question ✓") beside a playing clip (c_91) |
| **Percent ring** | thin ring filling to a percentage with a big number (k_110 "28 %") |
| **Speaker blur-cut** | talking head goes soft-focus with one line of text on top for a "chapter" line ("Learn how to train…") |
| **Course/product board** | light page of course cards scrolling with a soft camera pan (promo segment) |

## Pacing and A-roll
- Talking head 16:9, medium shot, used for ~35–45 % of the video; every 5–15 s cut to a graphic that **shows exactly what is said**.
- Speaker scenes get small extras: floating phone cards around the speaker at the sides (depth), words appearing next to the head ("confused" / "overwhelmed"), a slow push-in.
- Graphics change every 2–4 s; each graphic keeps moving (drift, push, line draw) the whole time.
- Sound: soft whooshes on blur transitions, clicks on cursor actions, light music bed.

## Workflow
1. Transcribe with `../style-trainer/scripts/analyze_refs.py` → `words.json`.
2. Choose the stage (dark or light) per section; don't alternate more than once per chapter.
3. Write `plan.json`: one row per beat `{start, end, kind: aroll|aroll+extras|graphic, move (from the table), text, highlight, assets}`.
4. Build in HyperFrames (read `hyperframes` first; check `hyperframes-registry` for transitions/overlays). 1920×1080, 60 fps.
5. Check stills at the middle of each beat, then render.

## Good uses in the user's workflow
- Product feature walkthroughs and "how I built this with Claude" videos (AI chat mockup + skill icon card + checklist).
- Breakdown videos of any style the user trains with `style-trainer` (annotation arrows + palette swatches + numbered badges).
- Course / workshop promos (course board + pill emphasis for the deadline).
