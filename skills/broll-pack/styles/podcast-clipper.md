---
name: podcast-clipper
description: Turn a long podcast, interview, webinar Q&A or panel recording (multi-camera or single wide shot) into 30–90 s multi-angle vertical viral clips. Finds the strongest question→answer moments, opens every clip on the interviewer's question, keeps only the guest's value or story, cuts filler, adds a new camera angle every few cuts, and exports 9:16 rough cuts ready for reel-style/premium-talking-head. Use when the user says "clip this podcast", "find viral clips", "make shorts from this interview / webinar / live", "podcast to reels".
---

# Podcast clipper: long interview → multi-angle viral clips

Learned from 9 viral podcast clips (interviewer + guest format). The finding that drives everything:
> **A clip always starts with the interviewer's question, then moves to the guest's answer. The answer must concisely deliver the value or tell a story, and every few cuts a new camera angle keeps it interesting.**

Reference frames: `references/frames/` (c_57s = the interviewer/guest timeline, c_70–c_88 = question → answer → value/story → new angle).

## 1. Inputs
- One long recording (or one file per camera angle; synced). Ask: who is the interviewer, who is the guest, how many clips, target length (default 45–75 s).
- Single wide shot? Angles are made by cropping: wide 2-shot, guest close-up, guest medium, interviewer close-up (face-tracked 9:16 crops).

## 2. Transcribe with speakers
- Word-level transcript: `python -I ../style-trainer/scripts/analyze_refs.py analysis/ <video> --step 30`.
- Speaker labels: if `pyannote` is installed use it; otherwise label turns yourself from the transcript (questions = interviewer) and check 3–4 turns by ear/frames. Save `turns.json`: `[{speaker:"interviewer"|"guest", s, e, text}]`.

## 3. Find clip candidates (the selection rules)
Score every **interviewer question → guest answer** pair:
| Signal | + |
|---|---|
| The question alone is a hook: big question, contrarian, about money/career/fear/future ("Should people still learn to code?") | +3 |
| The answer has one clear point or one complete story (setup → turn → payoff) | +3 |
| Concrete specifics: numbers, names, a moment in time, a vivid example | +2 |
| Strong first answer sentence (can stand right after the question) | +2 |
| Needs context from earlier in the show to make sense | −3 |
| Rambles across several points | −2 |
Keep the top N. Write each as a candidate with the question line, answer summary and score, and **show the list to the user before cutting**.

## 4. Build the clip (what's cut, what's kept)
1. **Open on the question** (interviewer). Trim it to its sharpest form: drop "so, um, I wanted to ask you…" and keep the core question (often 1 sentence, 2–5 s). If the guest restates the question better, that can be the opener.
2. **Answer:** keep the sentences that deliver the value or the story. Cut: restarts, filler, tangents, hedges, "you know", repeated points, long setups. Rough target: keep 40–60 % of the raw answer.
3. **Transitional statements:** if a jump loses the listener, keep (or move in) a short bridge line from the guest ("And here's the thing…", "So what that means is…"). Never write new words.
4. **End on the payoff line**, the most quotable sentence. No outro.
5. Total 30–90 s; the question is ≤ 15 % of it.

## 5. Camera angles (multi-angle rule)
- Question = interviewer shot (or the wide 2-shot). Answer = guest.
- **New angle every 2–3 cuts** (roughly every 4–8 s), and **always on a jump cut** so the cut reads as an angle change, not a glitch.
- Cycle: guest medium → guest close-up → wide 2-shot → guest medium… Use the close-up for the emotional or key line, the wide for reactions/laughs.
- Never two cuts in a row on the same angle at the same framing.
- Export an EDL `clip_NN.json`: `[{src, in, out, angle, speaker}]`, then render 1080×1920 with ffmpeg crops (face-tracked; keep eyes on the upper third line).

## 6. Hand-off
- Output `clips/clip_NN_rough.mp4` + `clip_NN.json` + a 1-line title per clip.
- Ask which clips to finish, then style them with `premium-talking-head` (cinematic subtitles, speaker callout "name + position" on the guest's first appearance) or the user's `reel-style`.

## Visual style (for explainer videos about this skill)
The original tutorial showed the logic as a **two-row timeline**: "Interviewer" row with white blocks, "Guest" row with sky-blue blocks (#77CAFE), a strip of clip thumbnails underneath with blue dots marking angle changes, over a dark navy (#030207) background with vertical light stripes and a blue bottom glow (#223A5A). See `tutorial-explainer-style`.
