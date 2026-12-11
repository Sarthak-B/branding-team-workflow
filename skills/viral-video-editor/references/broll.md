# B-roll: library + generation (100% free)

Two halves:
1. **Library (footage):** `scripts/broll.py` keeps a reusable clip library (~/.vve/broll, or $VVE_BROLL_LIB) fed by
   your own footage and the free stock APIs (Pexels, Pixabay). Every clip is tagged, credited and reusable across edits.
2. **Generation (motion graphics):** the engine turns any plain clip into a designed shot: brand colour grade,
   number pop-ups, glass callouts, labels that follow an object, focus zoom, giant word behind the subject, split
   screens. When no footage fits, the engine's 30 designed visuals ARE the B-roll (funnel, counter, radar, users,
   pipeline, prompt box…).
AI video generation (Veo, Grok Imagine) is paid, so it isn't wired in. A generated clip dropped into the library
works exactly like stock.

## Setup (free keys, once)
```bash
export PEXELS_API_KEY=...      # pexels.com/api (free)
export PIXABAY_API_KEY=...     # pixabay.com/api/docs (free)
export GROQ_API_KEY=...        # optional, console.groq.com (free): a vision model picks the best-matching clip
python3 scripts/broll.py import ~/Videos/company-footage --tags "flexifunnels,office,team"   # your own clips first
```

## In a plan: ask for B-roll by description
```json
{"start": 31.6, "type": "pbroll", "fx": ["counter"], "grade": "theme", "look": "clean",
 "from": 0, "to": 19567, "lead": "one AI agent made", "label": "calls in 8 hours",
 "broll": {"query": "call center headset night", "line": "we made 19,567 calls"}}
```
`python3 scripts/broll.py resolve plan.json` then, for every scene with `broll`:
- picks the best clip: library first (tag match), then Pexels → Pixabay, preferring portrait clips long enough for
  the beat and clips not used before (and the Groq vision score if the key is set);
- cuts exactly the scene's length from the most active part of the clip (1080 wide, 30 fps, muted) into `broll/`;
- sets `src`, and writes `broll/CREDITS.txt` (Pexels/Pixabay don't require credit, but it's recorded).
Photos are turned into slow Ken-Burns clips (`"photos": true`).

**Writing queries:** describe what's VISIBLE, not the idea: "woman answering phone office" (not "lead
qualification"); "hands typing laptop dark", "crowd applause conference", "indian rupee notes counting". Add mood
words ("night", "close up", "slow motion", "aerial"). Abstract ideas → use an engine visual instead.

## Treatments (`pbroll` scene, `fx` can be a list)
| fx | what it does | keys |
|---|---|---|
| text | cinematic lead-in + big italic word | lead, big, tail, textY, accentText |
| counter | big glowing number pops over the clip | from, to, prefix, suffix, dec, lead, label, countDur, textY |
| callouts | glass cards with icons appear one by one | callouts[{text, icon, x, y, at}] |
| label | pin + leader line + label FOLLOWING an object | labels[{text, track, anchor (top/center/left/right/bottom), side, dy, at}] |
| select | tracked corner-bracket box + label | track, label |
| arrow | hand-drawn arrow from text to the subject | target [x,y], lead, big |
| focus | camera pushes into a point + glowing focus ring | focus [x, y, zoom], focusAt, label |
| behind | giant word BEHIND the person/object | big, bigFont (sans/serif), bigColor, bigY, matte (folder) |
| lines | leading lines + camera pan | lead, big |
Scene-wide: `grade` = theme (duotone in your brand colours) · warm · cool · tealorange · bw · punch;
`look` = "clean" (no rough texture or vignette, for bright footage); `speed` (0.5 = slow motion); `title` (Kallaway title on top).
Other scene types: `psplit` (two clips stacked: src + srcB, labelA/labelB, vs), and `kstack` with `visual: "image"`
or `"phone"` + `broll` (the clip inside a rounded card or phone, Kallaway layout).

## Tracking an object (for label / select)
```bash
python3 scripts/track_object.py broll/s05_px-v123.mp4 --still          # writes s05_..._frame.jpg (1080x1920): look, read the box
python3 scripts/track_object.py broll/s05_px-v123.mp4 --box 364,607,408,408   # prints [[t,x,y,w,h],...]
```
Paste the output into `labels[0].track` (or `track` for select). Faces: you can get the box from face detection
(see face_track.py). Glitches and lost targets are held at the last good position.

## Text behind a subject in B-roll
`python3 scripts/matte_video.py broll/s03_xxx.mp4 -o broll/s03_matte --work 720`, then add `"fx": ["behind"],
"matte": "broll/s03_matte", "big": "HACK"`. The clip is held still for that effect so the cut-out lines up.

## Choosing: footage vs designed scene
- A concrete thing that exists (people, places, products, actions) → footage + a treatment.
- A number → `counter` over relevant footage, or the engine `counter`/`linegraph` visual.
- A process, system or idea → the engine visual (pipeline, funnel, roadmap, users…). Stock is weak at abstract ideas.
- Your product or screen → real crops / screen recordings (import into the library with tags).
Keep B-roll beats to 1–3 s, cut on the spoken word, and never use the same clip twice in one edit (resolve avoids repeats).
