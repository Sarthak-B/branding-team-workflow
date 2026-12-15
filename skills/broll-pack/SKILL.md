---
name: broll-pack
description: The team's B-roll and editing playbook. Analyses the creator's context, topic, script and captions together, picks the right editing style (retention scenes, premium talking-head, square explainer fast cut, podcast clipper, tutorial explainer) and plans B-roll, full-screen animations and shot prompts that show exactly what is being said, under the anti-slop craft rules. Use for every B-roll shot list and every video edit.
---

# B-roll pack: analyse everything, pick the style, show what is said

This folder holds six editing styles, a style trainer, and the research behind them. Read this file fully, then open
**only** the style file(s) the job needs. The research folder is background: open it when a decision needs evidence.

| File | What it is |
|---|---|
| `styles/retention-scenes.md` | 9:16 educational / business reel: 5 fixed fundamentals × 17 full-screen scene types, ~72 % animation, something new every 0.5–1 s |
| `styles/premium-talking-head.md` | 9:16 cinematic / aesthetic edit: palette from the footage, 2 fonts, hook layout, 6–8-word subtitle scenes, 4 kinds of full-screen animation |
| `styles/square-explainer-fastcut.md` | 1:1 square on a 9:16 canvas, a cut every ~1.5 s, ~25 % face, the rest real proof (real pages with highlights, screen recordings, lists, counters) |
| `styles/podcast-clipper.md` | long podcast / interview / webinar → 30–90 s multi-angle clips (question → answer → new angle every 2–3 cuts) |
| `styles/tutorial-explainer-style.md` | 16:9 YouTube tutorial / breakdown / course promo look |
| `styles/style-trainer.md` + `scripts/analyze_refs.py` | turn 5–10 reference edits into a new style (transcript, cuts, pacing, contact sheets) |
| `references/non-slop-workflow.md` | the research summary: what makes an edit feel like craft, not "AI slop" |
| `references/skills-overview.md` | how the styles were built from the reference videos and how they fit together |
| `references/square-kit-readme.md`, `examples/square_*.py` | the square kit's plan format (it was built for Remotion; here, build the same blocks in HyperFrames) |
| `references/research/*.md` | full research notes: craft vs slop, workflow stages, open-source tools, paid tools |

## 1. Analyse everything first (before choosing a single shot)

Read **all** of what the job gives you, together:
- **The creator's context / prompt**: what the video is about, who it is for, what must be shown. It is the brief.
- **The topic** of the project.
- **The full script**: the order of ideas, the hook, the payoff, the CTA.
- **The captions / transcript with timings**: what is *actually said* and *when*. Where the script and the captions differ, the
  captions are the truth for timing and wording on screen.
- Any assets, links, product names and numbers.

Write yourself a private brief: subject, audience, language (Hinglish stays Hinglish), placement (9:16 reel, 16:9 video),
the message of each beat, the facts and numbers that must appear, the moments that need **proof on screen**, the hook
and the payoff. Every later choice must trace back to something in these inputs.

## 2. Pick the style

Use what the creator asked for. If they named no style, choose by the material:

| The material | Style |
|---|---|
| Talking-head reel that teaches, explains a business idea, lists steps or numbers | `retention-scenes` |
| Talking-head that should feel cinematic, aesthetic, personal, emotional, a brand piece | `premium-talking-head` |
| Fast explainer about tools, launches, news, products, "X just released…", lots of names and proof | `square-explainer-fastcut` |
| A long podcast, interview, webinar or live recording to be clipped | `podcast-clipper` (then finish with retention-scenes or premium-talking-head) |
| A 16:9 YouTube tutorial, walkthrough, breakdown or course promo | `tutorial-explainer-style` |
| The creator gives reference edits and wants that look | `style-trainer` |

Take the **system** of a style, never a source creator's identity: no names, faces, logos or catchphrases from the
references. Fill the style with the creator's own content, brand colours and footage.

## 3. Craft rules for every job (from the research; see `references/non-slop-workflow.md`)

- **Every visual shows what is being said at that moment.** Never decoration. If no strong visual exists for a beat, keep the speaker.
- **New information, not just new cuts:** something new for the viewer every 10–15 s in long videos; in reels follow the style's pace.
- **Payoff early:** in a reel the value shows in the first 1–3 s; end right after the payoff.
- **One emphasis per idea:** a highlighted word *or* a zoom *or* a sound effect, never all three stacked.
- **No default look:** no bouncing yellow word-by-word captions, no constant zooms, no repeated whoosh on every cut. Vary
  structure, scene types and list designs within a video and from video to video.
- **B-roll honesty:** real product footage, the creator's own screen recordings and real pages first; free-licence stock
  second (Pexels, Pixabay, Mixkit, Wikimedia Commons); AI-generated shots only for abstract mood (light grain and grade so
  they don't look plastic); **never AI-made realistic people** without disclosure.
- **Facts, numbers and names are verified** from the inputs or real sources. Don't invent results, prices or claims.
- **Keep the speech natural:** keep the breath before a key line and the pause after a punchline; never cut inside a word.
  Music sits about 20 dB under the voice; master around −14 LUFS.
- **Captions:** one script per video (Roman Hinglish or Devanagari, never mixed on screen); proofread names, numbers, tech words.

## 4. When the job is a B-roll shot list

For each timed voiceover line, return the shot the task's JSON format asks for. Inside that format:
- Choose the shot from the **chosen style's scene library** (e.g. retention scene 6 "Graphs & numbers" when a number is said,
  scene 9 "Element pipeline" for automations, scene 15 "Calendar" for days/months; premium "Two-object alignment" for one
  focus object; square explainer "real page with a highlight" when a product or tool is named).
- The `ai_prompt` is specific and shootable: the subject, the one action and when it lands on the spoken word, the setting,
  light, camera (height, move, speed), what stays on screen as text (≤ 6–7 words, the key phrase marked), and how it hands
  off to the next shot. Use the measured layout of the style (e.g. retention: text top, animation centre, masked speaker
  bottom; square: everything inside the centred 1:1 square).
- Use "Screen recording" for anything that happens inside software or a website, "Motion graphic" for numbers, ₹ figures,
  lists, timelines and systems; real footage for people and products.
- The `stock` words name what a real stock search would find for that exact line.
- Respect the style's pace: retention ~72 % animation and a new element every 0.5–1 s; square a cut every ~1.5 s with
  ~25 % face; premium 30–50 % animation or B-roll; tutorial a graphic every 5–15 s.

## 5. When the job is a video edit

Follow the chosen style's workflow step by step. The pipeline here renders with **HyperFrames** (HTML + GSAP), not
Remotion: build the square kit's blocks (`SqUIInsert`, `SqRoadmap`, `SqCounterStage`, …) as HyperFrames compositions with
the same timing rules. Use the creator's words.json timings to land every element on its word. Check stills at the middle
of every scene before rendering (text readable on a phone, nothing over the face, the right page for each name).

## 6. If the job is unclear

Do the independent work first (analysis, beat table, style choice). Never invent a business, product or result. Name the
one missing input that would change the result, and finish everything that doesn't depend on it.
