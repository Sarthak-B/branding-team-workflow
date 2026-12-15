---
name: premium-talking-head
description: Edit a raw talking-head or podcast clip into a premium cinematic 9:16 edit using the 4-principle system - palette pulled from the footage itself, two-font typography, hook layout with the speaker in the upper half and the hook phrase in a special font below, 6–8-word cinematic subtitles with one special word, stylised B-roll/image treatments, and four kinds of full-screen animation (two-object alignment, graphs and numbers, real elements, one object centred). Use when the user says "premium edit", "cinematic talking head", "make it look premium/aesthetic", "4 principles style", or hands over a clip from podcast-clipper.
---

# Premium talking-head edit (4 principles)

Everything in this style is four principles. Get them right in order; each later one uses the earlier ones.
Reference frames: `references/frames/` (p_100 palette, p_120 fonts, p_165 subtitle scene, p_240–262 B-roll, p_290–367 full-screen animations).

## Principle 1: Colours and fonts (decide before anything else)

### Palette from the footage (4 colours)
1. Grab 3 frames of the raw footage. List the **accent sources** you can see: speaker's shirt, lamp, window, wall, a prop.
2. **Pick one** accent source. (Reference: the warm lamp → #FACE7C.)
3. From it, derive:
   - **Vibrant accent**: brighter and more saturated version (ref: gold `#F2E186`). Special words, highlights, graph fills.
   - **Dark rich accent**: deeper and darker version (ref: orange-brown `#8E4A2B`). Underlines, secondary shapes, depth.
   - **Tinted white**: white shifted toward the accent hue (ref: warm white `#F6EBE2`). Light backgrounds, normal text on dark.
   - **Tinted black**: black shifted toward the accent hue (ref: warm black `#100C08`-ish). Dark backgrounds, text on light.
4. Save as `palette.json`. Use only these 4 (+ footage) for the entire edit. Cool footage (blue window) → cool palette; warm footage → warm palette.
5. For a brand video, a brand colour that is also visible in the scene can be the accent source.

### Fonts (2 families)
| Role | Font | Weight |
|---|---|---|
| Regular text (subtitles, cinematic text, labels) | clean sans: **PP Neue Montreal** or **Urbanist** (free fallback: Inter, Manrope) | **300–400** |
| Special words (1 per scene) | a script, a serif (Instrument Serif, Playfair italic) **or just the bold version of the sans** (favourite) | **600–700** |
Special word may also take the vibrant accent colour. Never more than 2 families.

## Principle 2: A-roll and subtitles (the most common scene)

### Hook scene (first 2–4 s)
- **Speaker in the upper half** of the 9:16 frame (scale/crop so the face sits at ~25–30 % height). The viewer sees who's talking.
- **Lower half reserved for hook text.** Find the most attractive phrase of the spoken hook (a negative word, a big question, a number) and set it **large, in the special font, centred**. Put the rest of the hook words around it in the regular font, smaller.
- **Speaker call-out, bottom left:** main title = name, subtitle = position/credential (small, regular weight, tinted white; thin line or pill). Only on the speaker's first appearance.

### Subtitles for the rest
- **6–8 words per scene, or one phrase.** Change scene on phrase boundaries (use `words.json` timings).
- In each scene pick **one special word** → special font / weight 600–700 / vibrant accent. Arrange the regular words around it (stacked, offset, left-aligned block) so each scene looks designed, not like a caption bar.
- Text sits in the lower half / lower third, never over the face. Words animate in with a soft blur-to-sharp + 10–20 px rise, 0.2–0.3 s, slightly staggered.
- 16:9 version: speaker card left, subtitle block right; the previous line dims to ~25 % and the current speaker's name sits above in small caps letter-spaced (see p_165).

## Principle 3: B-roll and images

| Treatment | Build | Use when |
|---|---|---|
| **Textured B-roll** | full clip + rough paper/film texture overlay, darkened + blurred edges (vignette), cinematic text (regular + special word) centred | showing a situation or mood |
| **Arrow + text** | same clip, thin hand-drawn-style arrow + short text pointing to the subject | naming what's in the shot |
| **Tracked selector box** | thin rectangle with corner handles tracked to an element (+ small label) | highlighting one thing in the shot |
| **Leading lines** | thin lines that draw on with a slow camera pan; text enters along them and the lines lead out of the scene | text-only moment between shots |
| **Image side-by-side** | subject image on one side, cinematic text on the other; text may sit *behind* the subject (subject cut out) | showing a person/thing and explaining it |
| **Design inside the image** | subject centred, cinematic text **behind** the subject, graphic lines/outline stroke/textures around them | subject is central in the frame |
Cut out subjects with rembg / SAM when text goes behind them.

## Principle 4: Full-screen animations (the "bread and butter")
Pick by what the speaker is saying:
| Kind | Layout | Trigger |
|---|---|---|
| **Two-object alignment** (side-by-side) | object on one side with a **cast shadow**, cinematic text on the other, blurred + faded design pieces at the edges | one single thing to focus on |
| **Two-object alignment** (upper/lower) | cinematic text on top, design element filling the lower third into the centre, small filler elements around | same, when the object is wide |
| **Graphs and numbers** | line graph centred with text describing it / bar graph in the lower half with clean text on top / build-up patterns from illustrations | increases, decreases, numbers, growth |
| **Real elements** | real photos/videos snapping onto the background with a clean stroke; split apart with text centred, or in a row with a subject below and text above | an experience, something the viewer should see |
| **One object centred** | one element centred with a cast shadow + depth elements (blurred) at the edges / a clean centred illustration / an object in a realistic 3D scene with text | one singular object |
Backgrounds for animations: tinted white (light scenes) or tinted black (dark scenes) with subtle grain. Elements: rounded corners, soft long shadows, depth-of-field blur on edge items, slow push-in (3–5 %) through the scene.

## Workflow
1. Transcribe (`../style-trainer/scripts/analyze_refs.py`), get `words.json`.
2. Build `palette.json` + fonts (Principle 1). Show the user the 4 swatches before going on.
3. Write `plan.json`: one row per scene = `{start, end, type: hook|subtitle|broll|image|anim:<kind>, words, special_word, assets}`. Hook first, then subtitle scenes on phrase boundaries; promote lines that mention a number / object / experience to full-screen animations (aim 30–50 % of screen time as animations or B-roll).
4. Build scenes in HyperFrames (read the `hyperframes` skill first), 1080×1920, 30/60 fps. Check stills at the middle of each scene before rendering.
5. Render, master audio (−14 LUFS), deliver with the plan so the user can request changes per scene.
