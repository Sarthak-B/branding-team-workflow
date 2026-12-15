# New editing skills: built from the 3 reference videos

Source: `OneDrive\Desktop\new claude skiils\` — `for skills_4 principles.mp4` (7:21), `for skills_kallway.mp4` (8:23), `podcast clipper.mp4` (1:40).
All three were transcribed (word timestamps), scene-cut detected and viewed as timestamped contact sheets.

## What each video teaches

### 1. Podcast clipper (1:40): the *method* for teaching Claude a style
1. Upload ~9 viral reference edits to Claude.
2. Have Claude transcribe every one and do a frame-by-frame breakdown.
3. Analyse script patterns: what the hook looks like, how it was chosen from the full podcast, how the story plays out, what's cut out vs kept, where the transitional statements are.
4. Analyse camera work: when the interviewer vs guest speaks, how often the angle changes, how angles are chosen to tell a better story.
5. Result rule: **clip = interviewer's question → guest's answer that concisely delivers value or a story → a new camera angle every few cuts.**
6. Test on a sample podcast → it worked → "package it into a skill."

### 2. The 4 principles (7:21): the premium talking-head style
1. **Colours and fonts.** Take the accent from the footage (lamp/shirt/window), then derive vibrant + dark versions and a tinted white + tinted black. Two font families: sans 300–400 for normal text, a special font or bold sans 600–700 for special words.
2. **A-roll and subtitles.** Hook: speaker in the upper half, hook phrase in the special font centred in the lower half, rest of the words around it, name + position call-out bottom left. After that: 6–8 words per scene with one special word.
3. **B-roll and images.** Rough texture + edge blur + cinematic text; arrow + text; tracked selector box; leading lines with a camera pan; side-by-side images; text behind the subject.
4. **Full-screen animations.** Two-object alignment, graphs and numbers, real elements with a stroke, one object centred with a cast shadow.
*(The video ends at the course pitch. The "train Claude" part isn't in this file.)*

### 3. Kallaway breakdown (8:23): the high-retention scene library
- 28 % A-roll + text, **72 % full-screen animation**, new element every **0.5–1 s**.
- 5 fixed fundamentals: layout (text top / animation centre / masked speaker bottom), text (one sans, 6–7 words, key phrase at the bottom with a red underline), colours (dark grey or off-white ground + one red accent only on the focus object), backgrounds (dotted dark + vignette / off-white halftone + fading grid), shapes (circles = people, rounded squares r20, pills = emphasis, thin strokes).
- **17 scene types**, each tied to a kind of spoken line (see `retention-scenes/SKILL.md`).
*(The file ends at 8:23, before the skill-building and the final edit. Send the rest if you have it.)*

### 4. The meta-style: how the presenter edits his *own* videos
Dark navy stage with vertical light stripes + blue floor glow, light Figma-grid canvas, glowing skill-icon cards, word-by-word reveals with blue highlight blocks, handwritten annotation arrows, floating phone-card galleries, AI chat mockups, interviewer/guest timeline bars, blur fly-throughs. → `tutorial-explainer-style`.

## The skills in this folder
| Skill | Does | Feeds into |
|---|---|---|
| `style-trainer/` | Turns any set of reference edits into a new skill (the podcast-clipper method). Includes `scripts/analyze_refs.py`: transcript + word times + cut detection + pacing stats + contact sheets, tested on your GPU. | makes future skills |
| `podcast-clipper/` | Long podcast/webinar → 30–90 s multi-angle 9:16 clips (question → answer → angle changes). | `premium-talking-head`, `reel-style` |
| `premium-talking-head/` | 4-principle premium edit, palette pulled from the footage. | final reel |
| `retention-scenes/` | 5 fundamentals × 17 scene types, 72 % animation. | final reel |
| `tutorial-explainer-style/` | 16:9 YouTube explainer look. | long-form / promos |
Each has `references/frames/` with full-res key frames (84 total) so Claude can compare its output to the real thing.

## How it fits your current workflow
```
Long webinar / podcast / live  ──► podcast-clipper ──► rough 9:16 clips
                                                         │
Raw talking head ───────────────────────────────────────┤
                                                         ▼
                 choose a look:  premium-talking-head   (cinematic, aesthetic)
                                 retention-scenes       (educational, 72% animation)
                                 reel-style / ad-reel-style (your existing house styles)
                                                         │
                                  HyperFrames build + render (−14 LUFS)
New style you like? ──► style-trainer ──► new skill folder ──► same pipeline
YouTube tutorial / course promo ──► tutorial-explainer-style (16:9)
```
- All scene building goes through **HyperFrames** (already installed), so no new render engine.
- `retention-scenes` overlaps your `ad-reel-style` term animations: its 17-type table can become the scene library there (e.g. "pipeline" = your payment-gateway scene, "profile card" = the brand account).
- The palette-from-footage rule (principle 1) could go into the brand profiles of `reel-style` / `it-reelsmaker` as an option per video.

## Ideas to build next
1. **Scene-template pack:** one HyperFrames template per retention scene type (17) + per premium animation kind (4), so each edit only fills in props.
2. **Auto scene planner:** a script that reads `words.json` and proposes the scene type per phrase from the trigger tables (numbers → graph, "people/audience" → user field, "workflow/automation" → pipeline, days/months → calendar).
3. **Palette extractor:** sample 3 frames, cluster colours, propose the 4-colour palette automatically (needs `pip install pillow scikit-learn`).
4. **Speaker masking step** (rembg / RobustVideoMatting) shared by `retention-scenes` (speaker at the bottom) and `premium-talking-head` (text behind the subject).
5. **Podcast diarisation** (pyannote) so `podcast-clipper` knows interviewer vs guest without manual labelling.
6. **Webinar → clips → ads chain:** podcast-clipper on the weekly webinar → retention-scenes edits → ad-reel-style for the best performer.
