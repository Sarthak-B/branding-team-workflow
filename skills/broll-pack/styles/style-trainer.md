---
name: style-trainer
description: Teach Claude a new video editing style from reference videos and package it as a reusable editing skill. Transcribes every reference, cuts it into timestamped contact sheets and per-cut frames, measures pacing, then studies hooks, story structure, layouts, colours, fonts, scene types and camera changes, writes a style spec, tests it on one sample edit and packages it as SKILL.md. Use when the user drops 3+ reference videos/reels and says "learn this style", "train Claude on this style", "make a skill from these edits", "reverse-engineer this editor", "break down this editing style".
---

# Style trainer: reference videos → editing skill

The method from the "podcast clipper" and "4 principles" reference videos: **upload real viral edits → transcribe + frame-by-frame breakdown → find the common patterns → write rules → test on a raw video → package as a skill.** A style skill is only as good as the breakdown, so do the breakdown properly before writing any rule.

## 1. Collect references
- Ask for **5–10 reference edits in the same style** (one is not a style). Same format (all 9:16 reels, or all podcast clips).
- If possible also get the **raw source** of at least one (the full podcast, the raw talking head) so you can see what was cut out.
- Put them in `<project>/refs/<style-name>/`.

## 2. Mechanical breakdown (run the script, never by eye)
```
python -I "<this skill>/scripts/analyze_refs.py" "<project>/analysis/<style-name>" refs/<style-name>/*.mp4 --step 2
```
- `--step 1` for reels under 60 s, `2–3` for 1–3 min, `6` for long videos.
- Output per video: `transcript.txt`, `words.json`, `cuts.txt` (cut times, avg/median shot length, cuts/min), `sheets/`, `cuts/`, `summary.json`.
- Hard-cut detection **undercounts motion-graphic edits** (elements animate in without a cut). For those, count "new element on screen" events by reading the 1 s contact sheets yourself.
- Read **every** contact sheet. Open full-res frames (`ffmpeg -ss T -i v -frames:v 1 f.jpg`) for anything you need to measure: colours, font sizes, corner radius, margins.

## 3. Pattern study: answer every question, with timestamps as evidence
**Script / story**
1. What does the hook look like across all videos (first 1–3 s)? Question, bold claim, negative word, number?
2. How was the clip chosen from the source? What was cut out, what was kept?
3. How does the story play out: setup → value / story → payoff? Where are the transitional lines?
4. Words per scene, words per minute, sentence length.

**Visual system**
5. Layout: where do speaker, text and graphics sit (thirds/halves)? Is it the same in every scene?
6. Colour: ground colours, accent colour, where the accent is used (only the focus object?). Sample real hex values.
7. Fonts: how many families, which weights for normal vs special words, case, tracking.
8. Shapes: corner radius, stroke width, shadow, circles vs rounded rects vs pills.
9. Backgrounds and textures (grain, dot grid, halftone, vignette, edge blur).

**Scene types and pacing**
10. List every distinct scene type, give each a name, and write **when** it is used (which kind of spoken line triggers it).
11. Share of screen time: speaker (A-roll) vs B-roll vs full-screen animation (%).
12. Seconds between new elements / scene changes. Camera-angle changes (for podcasts: how often, why).
13. Motion: entrance/exit (pop, slide, blur-in, mask wipe), easing, duration, camera push-ins.
14. Sound: music bed, whooshes, risers, hits on cuts.

Write the answers to `analysis/<style-name>/STYLE_SPEC.md` with timestamps (`ref2 @ 0:14`) for each claim. Where the references disagree, say so; don't average them.

## 4. Turn the spec into rules
- Convert observations into **if-then rules**: "When the speaker names a number → graph scene", "Every clip starts on the interviewer's question".
- Each rule needs **numbers** (px, weights, seconds, hex) taken from the measurements, not adjectives.
- Separate **fixed fundamentals** (same in every scene: layout, palette, type, shapes, background) from **variable scene types** (the library). Then each scene type is just the fundamentals in another arrangement.
- Do not copy a creator's name, logo, face, catchphrases or brand assets into the skill. Extract the *system*; fill it with the user's brand (see brand profile in `reel-style`/`it-reelsmaker`).

## 5. Test before packaging
1. Run the draft rules on **one raw video** of the user's.
2. Render a 10–20 s preview (or stills at 5 key moments) and compare side by side with a reference frame.
3. List what doesn't match yet, fix the rule (not the one video), re-render. Two rounds minimum.

## 6. Package
Create `<skills dir>/<style-name>/` with:
- `SKILL.md`: frontmatter (`name`, `description` with trigger phrases), fundamentals, scene library with triggers, pacing numbers, step-by-step workflow, user overrides section.
- `references/frames/`: 10–30 key reference frames named by what they show.
- `templates/`: HyperFrames/HTML scene templates for each scene type.
- `references/STYLE_SPEC.md`: the full evidence from step 3.
Use the `anthropic-skills:skill-creator` skill to check the SKILL.md format, then ask the user before installing it into `~/.claude/skills/`.
