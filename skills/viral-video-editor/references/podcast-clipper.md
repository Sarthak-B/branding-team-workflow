# Podcast clipper: multi-angle viral clips from long raw podcasts

Source: the "podcast clipper skill" video. The skill was trained on 9 viral podcast edits from Instagram, all
built from an **interviewer asking questions + a guest answering them**. Claude transcribed them, did a
frame-by-frame breakdown, and studied: the hook, how the clip was selected from the full podcast, how the story
plays out, what's cut and what's kept, where transitional statements sit, when the interviewer vs the guest
speaks, how often the camera changes angle, and how angles were chosen to tell a better story.

## What it learned (the rules)
1. **A clip always starts with the interviewer's question**, then transitions to the guest's answer.
2. **The guest's answer must concisely deliver the value or tell a story.** Cut everything that doesn't.
3. **Every few cuts, introduce a new camera angle** to keep the clip interesting.
4. The result should feel **very easy to watch**: a great question → great value → fresh angles.

## Selecting the clip from a long podcast
Read the full timestamped transcript (`transcribe.py podcast.mp4 --model small`). Score candidate Q→A pairs:
- **Question as hook:** short (under about 8 s), curiosity-loaded, specific ("How did you go from broke to $10M in 2 years?")
  beats vague ("Tell me about your journey"). If the real question is weak, a stronger line from the
  guest can act as a cold-open hook *before* the question, but the default is question first.
- **Answer payoff:** one clear idea, story or contrarian take that resolves inside 30–75 s. It has a
  beginning (setup), a turn (the insight), and a landing line you could end on.
- **Self-contained:** it makes sense with no outside context (no "like I said earlier").
- **Emotion/specifics:** numbers, names, stakes, vivid moments.
Rank the top 3–5 candidates and give each a one-line reason.

## Tightening the answer (what's cut vs kept)
- **Cut:** false starts, "um/you know", repeated sentences, tangents, long setup, the interviewer's
  "mm-hm"s, anything referring to off-clip context.
- **Keep:** the setup sentence, the turn, specifics, the landing line. Keep natural breaths at cuts
  (cut on word boundaries using `words.json` start/end times, plus about 0.05 s handles).
- **Transitional statements:** when two kept parts don't flow, keep (or borrow from elsewhere in the
  answer) a short bridge: "And here's the thing…", "So what we did was…". You can also use a brief
  interviewer reaction or follow-up as the bridge, which also gives a natural angle change.
- Typical final length: **30–90 s**.

## Camera / angle logic
- Interviewer on screen while asking (their close-up); cut to the **guest close-up** on the answer's first word.
- **Change angle every ~3–8 s** or at every sentence/idea boundary: guest CU → wide/two-shot → guest
  CU (punch-in 1.15×) → interviewer reaction → guest… New angles land on **new ideas**, never mid-word.
- Use the **interviewer's reaction shot** (nod or laugh) as a cutaway to hide a jump cut inside the guest's answer.
- **Split screen** (host top / guest bottom) works for fast back-and-forth exchanges.
- One wide camera only? Make **virtual angles** by cropping each person (`podcast_cut.py faces wide.mp4` → `cx, cy, zoom`).

## Procedure
1. `transcribe.py podcast.mp4` → read `.txt`. Label who speaks: the interviewer asks the questions
   (question marks, "how/why/what"), the guest gives long answers. With separate mic tracks, compare loudness.
2. Pick candidate clips (rules above). Write a short pitch for each and choose (or make several).
3. Build the **EDL** (`clip.edl.json`) with tight in/out points from `words.json` and an angle per segment.
4. `podcast_cut.py cut clip.edl.json -o clip_raw.mp4` → a 9:16 multi-angle raw clip.
5. Optional: finish it with an editing style. Transcribe `clip_raw.mp4`, then build a `premium` or
   `kallaway` plan on top of it (hook text on the question, captions on the answer).
6. Watch the result (contact sheet via `analyze_reference.py clip_raw.mp4`) and check: does it start on
   the question, does every segment carry value, is there an angle change at least every 8 s?

## What the finished clips look like (frame-verified from the podcast-clipper video)
- 9:16, each speaker framed alone (close-ups); the interviewer appears only for the short opening question,
  the guest for the rest. On the reference timeline: interviewer = 2 short blocks, guest = 7 blocks, with an angle
  change at every block boundary (about every 3–6 s).
- Captions in the premium style: small lowercase sans + ONE special word in italic serif or bold, centred
  mid-lower (`paroll`).
- The guest is introduced with a name call-out: either a big serif name in uppercase + a small spaced-caps role
  (`"callout": "editorial"`), or an accent bar + name/role (`"callout": "bar"`). Show it in the first answer segment.
- B-roll inserts (`pbroll`) whenever the guest names something concrete (cinema, money, a product), 1–2 s each.
- Workflow: podcast_cut.py → clip_raw.mp4 → transcribe clip → plan with `paroll`/`pbroll` scenes → plan_to_hf.py --render local.
