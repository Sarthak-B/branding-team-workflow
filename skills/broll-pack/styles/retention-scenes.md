---
name: retention-scenes
description: High-retention 9:16 talking-head edit built from a library of 17 full-screen scene types (one-object showcase, phone/video showcase, rotating avatar previews, listicle/chapter funnel, script box, graphs, profile card, AI prompt box, pipeline, UI selectors, user-icon fields, brain, circular lines, line roadmap, calendar, metaphor illustration, CTA end card) on 5 fixed fundamentals - text top / animation centre / masked speaker bottom, 6–7-word cinematic text with an underlined key phrase, ground colours + one accent on the focus object, dotted-dark or grid-light background, 20 px rounded shapes. About 72 % of the edit is full-screen animation and something new appears every 0.5–1 s. Use when the user says "retention edit", "addictive edit", "educational business reel", "17 scene types", "scene library edit", or wants a content-creator / business-coach style reel.
---

# Retention scenes: 5 fundamentals × 17 scene types

Reverse-engineered from a top business-education creator's reels (analysis video in the user's `new claude skiils` folder). **Use the system, not the creator's identity:** no name, face, logo or catchphrases from the source; fill it with the user's brand and the speaker's own footage.
Reference frames: `references/frames/` (k_152 layout, k_172 text, k_186 colours, k_207 background, k_222 shapes, k_250–456 scene types in order).

## Pacing numbers (measured)
- **~28 % A-roll + text, ~72 % full-screen animation.**
- **New element or new scene every 0.5–1 s.** Inside one scene, elements keep arriving (icon, then label, then line, then tick) on the speaker's words.
- Every visual does a storytelling job: it shows *what is being said*, never decoration.

## The 5 fundamentals (identical in every scene)
1. **Layout (9:16, 1080×1920):**
   - **Upper third (y 120–520):** cinematic text.
   - **Centre (y 520–1250):** the animation.
   - **Lower part (y 1250–1920):** the speaker, **masked out** (background removed) and placed on the scene background, or in a rounded-corner A-roll card.
   The viewer sees what they'll learn, a picture of it and the speaker saying it at the same time.
2. **Text:** **one simple sans** (Inter / SF Pro Display / Helvetica Now, bold 700–800, tight tracking −2 %). **6–7 words**, two lines. **The important phrase on the bottom line**, with a **thin red glowing underline** (4–6 px, accent colour, soft glow). Optional: one word in an italic serif for contrast (e.g. "Speed To *Value* Wins").
3. **Colours:** a **ground colour**, dark grey `#0A0A0A`–`#141414` **or** light off-white `#EDEDE9`, used for backgrounds and most elements; white/grey text. **One accent** (reference red `#D9001D`; swap for the brand colour) used **only on the single focus object** of each scene, where the eye should land.
4. **Background (2 only):**
   - Dark: dark grey + **fine dot texture** (2 px dots, 24 px spacing, ~8 % opacity) + **vignette**.
   - Light: off-white + subtle **halftone** texture + **grid that fades out toward the centre**.
5. **Shape theory:** **circles = people** (profiles, avatars); **rounded squares everywhere** (cards, UI, media) with **20 px radius**; **pills = emphasis** (tags, labels like "Oral Surgeon" in accent with glow). **Thin strokes** (1–1.5 px), modern and clean, soft drop shadows.

## The 17 scene types and their triggers
| # | Scene | What's in the centre | Use when the speaker… |
|---|---|---|---|
| 1 | One-object showcase | a real object or real document, rounded corners | shows proof / a real doc / a screenshot (adds credibility) |
| 2 | iPhone / video showcase | iPhone frame or rounded video playing | talks about a piece of content or a video style |
| 3 | Multiple video showcase / circular previews | rounded avatars or reel thumbs **rotating in a circle** around a central object | mentions creators, many reels, a community |
| 4 | Listicle & chapters | stacked rounded rectangles as list items, or a **funnel** (glowing, segmented) as chapter marker | starts a list, a new section, a progression/stages |
| 5 | Script animation | big script/document box with lines; key words coloured | storytelling, scripts, writing, any "content" talk |
| 6 | Graphs & numbers | simple UI card with a coloured line/area graph and a big number counting up | growth, progress, results, any number |
| 7 | Personal-brand profile | profile card in the same UI as an Instagram profile (avatar, stats, grid) | personal brand, a profile, followers |
| 8 | AI prompt scene | the AI chat prompt box, or AI-made documents with rounded corners | a prompt, an AI tool, a document he built |
| 9 | Element pipeline | app logos / UI blocks **connected by lines** with flowing dots | automations, systems, workflows, tools working together |
| 10 | UI elements & selectors | rounded UI options; the chosen one **glows** in the accent | choices, options, "you can pick…" |
| 11 | User illustrations | a **field of user icons**, coloured by the logic (e.g. 9 % red = buyers) | an audience, % of people, how people react |
| 12 | Brain animation | realistic 3D brain (glowing) with icons/text attached | viewer psychology, "the mind", attention |
| 13 | Circular lines | concentric rings / orbit lines with users or illustrations on them | relation between something and the centre (core vs outer audience) |
| 14 | Line roadmap | dots joined by a line, gaps filling in as he speaks | storytelling arc, roadmap, steps over time |
| 15 | Calendar | calendar UI; days/months light up as mentioned | days, weeks, months, posting schedule |
| 16 | Metaphor illustration | a drawn metaphor: bullseye, road, horses, infinity loop, rocket | a metaphor or abstract idea |
| 17 | CTA end card | cinematic text "Comment **WORD** …" + visual of the thing (doc/YouTube preview) | the call to action (always last) |
Each scene = fundamentals 1–5 + one centrepiece. Make **every centrepiece animate** (draw-on lines, count-ups, rotating orbit, glow pulse, items popping in on words).

## Motion rules
- Entrances: scale 0.9→1 + fade, 0.25 s, ease-out-back; lines draw on with stroke-dashoffset; numbers count up.
- Scene → scene: fast blur-swipe or hard cut on a word; **never a still frame for more than 1 s**.
- Slow push-in (2–4 %) on every scene. The accent glow pulses once when the focus object lands.
- Sound: soft whoosh on scene changes, ticks/pops on element entrances, low music bed.

## Workflow
1. Transcribe (`../style-trainer/scripts/analyze_refs.py`) → `words.json`.
2. Mask the speaker (rembg / Robust Video Matting) → `speaker_alpha.mov` for the lower area.
3. **Scene plan:** split the script into 6–7-word phrases (= cinematic text). For each phrase pick a scene type from the trigger column; if none fits, keep A-roll + text (aim ~28 % of time). List `plan.json`: `{start, end, text, key_phrase, scene, centrepiece_props}` and show the user before building.
4. Build each scene type once as a HyperFrames template (read `hyperframes` first; reuse blocks from `hyperframes-registry` where they fit), then fill per scene.
5. Check stills at every scene's midpoint: text inside the top third, accent only on the focus object, speaker visible, nothing on the face.
6. Render 1080×1920, master −14 LUFS.

## Brand adaptation (brand default)
Keep the fundamentals; swap: accent → the brand colour; prompt-box scene → the user's real product UI; profile card → their real account. Ask which ground (dark or light) the brand prefers; one per video.
