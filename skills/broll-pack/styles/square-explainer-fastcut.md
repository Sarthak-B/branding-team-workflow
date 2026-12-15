---
name: square-explainer-fastcut
description: Edit a talking-head recording into a "square explainer" Instagram reel, fast-cut version. A 1:1 square centred on a black 9:16 canvas, a cut about every 1.5 s, ~25 % the speaker's face (wide / punch-in with soft eased zooms) and the rest real proof on a flat grey stage — real web pages with yellow highlights and zoom-to-text, torn paper clippings, official product screen recordings, YouTube reference cards, X posts, lists, counters, B-rolls — with soft push-through camera moves, a few glitch cuts, 4–5 X-ray centre words and subtle SFX over the untouched voice. Use when the user says "square explainer", "square edit", "fast cut edit", "square-explainer-fastcut", or gives a raw talking-head video and asks for this style.
---

# Square explainer — fast cut

Everything runs inside this kit (a small Remotion project). Paths below are relative to the kit folder.
Keep updates to the user short and plain; they may not be a coder.

## Hard rules
- **Never cut, trim, speed up or process the speech.** Final audio = the camera file's own track + SFX on top. No music unless asked.
- **Same quality as the camera:** source resolution and fps, no grade, no tint. The comp is 1080×1920 and is rendered with `--scale = camera width / 1080` (1440-wide → `1.3333333333333333`, float-exact).
- **Every visual supports the exact line being spoken.** Facts, numbers, names verified; real pages only. If nothing strong exists for a beat, keep the face.
- **Never bypass paywalls, logins or bot checks.** YouTube blocks automated downloads → use the real thumbnail in an `SqYouTube` card (`https://i.ytimg.com/vi/<id>/maxresdefault.jpg`, title/channel/date via `yt-dlp --skip-download --print`). X posts: capture `https://platform.twitter.com/embed/Tweet.html?id=<id>` (renders without login). LinkedIn needs a login → skip it.
- **Screen recordings:** use official demo videos a product serves on its own website (find `<video>` sources on the page), or the user's own recordings. Trim to the relevant 3–4 s, re-encode to H.264 at the reel's fps, credit the site under the window.
- Stock only from free licences (Mixkit, Pexels, Pixabay, Wikimedia Commons); credit open-licence photos in small text.
- Nothing over a face except the centre words and small keywords under the chin.
- Hide anything the user keeps for a comment-to-DM call to action.
- Output names must be new (macOS ignores upper/lower case): never overwrite an earlier delivery.

## 1. Frame, stage, camera
- Everything lives in the centred square (comp y 420→1500); the bars stay black and empty.
- Plan meta (set by `tools/plan.py`): `sqStage "#4B4B4B"` (flat grey stage, white text), `sqCam "push"` (each shot arrives from an 11 % zoom with 5 px blur over 0.3 s and leaves by pushing 22 % with 7 px blur over 0.24 s). Frame 0 is never blurred.
- Face shots (`SqFace`): wide 1.0 / punch 1.13, alternating at sentence breaks. Each eases from halfway between the previous framing and its own over 0.9 s; shots > 2.5 s get a slow drift. `build()` does this for shots of kind `"wide"` / `"punch"`.

## 2. Pace (fast cut)
- A cut every **~1.45–1.55 s**; face ≈ **25 %** (up to ~30 % is fine).
- **Every visual stays at least ~0.75 s** (shorter can't be read on a phone). A cut every 1.1–1.25 s was rejected as "too fast".
- No face shot over ~2 s; no single page over ~2.5 s (lists up to ~4.5 s).
- One real page or recording per product/tool named, landing on the word (highlight on its name).
- No slam-in hook title: the reel opens on the face. At most a small `SqKeyword` (3–4 words) in the first second, only if asked.
- Normal ending, no loop.

## 3. Runs of names = one calm list
When several names come in one breath, don't cut a page per name. One list block adds each item exactly as it's said:
- events / products / tools → `SqRoadmap` with a real thumbnail per step (`steps: [{thumb, label, at}]`)
- categories → `SqTileCarousel` (or `SqChipWall`, unused `*At` = 99)
- reasons / benefits → `SqChecklist`
- a big number → `SqCounterStage`, held ~2 s so the unit can be read
Follow a list with one real page about it if there is time. **Every list in a reel gets a different design.**

## 4. Text
- **Small keywords** (`kw(...)` → `SqKeyword`) under the chin, one at a time, only on beats that matter: `serif` italic for spoken phrases, `sans` bold for labels/numbers, `mono` for file names.
- **Centre words** (`centre(...)` → `SqCenterWord`): only **4–5 per reel**, single key words, on a face shot with no other text. Anton, uppercase (`caps=False` keeps "70%"), 200–250 px, X-ray negative look. Sound: slam. The CTA word ("COMMENT") gets a riser that peaks on it (automatic).

## 5. Real pages (`page(...)` → `SqUIInsert`)
- Capture with `tools/capture.sh` (page_record.mjs): 900×1000 viewport at 2× → stills 1800×2000 + phrase rectangles in `public/reels/<slug>/screens/<name>_timeline.json`.
- **Look at every still before using it**: right page (read its title), no cookie banner, no "verify you are human". Pick the page that matches the name said (the product's launch/docs page, not an unrelated release note).
- Check each phrase rect on the still (draw it). Headings that wrap give one big union rect; measure a better one by eye if needed. Phrases on one line mark cleanly.
- `marks=[M(t, [x, y, w, h]), M(t, rect, "underline")]` land on the spoken word (0–0.1 s before it); at most 2 per page.
- Alternate the treatment: about every other page `clip=True` (torn paper clipping, `tilt` alternating −1.8…+1.6°, caption on top); the rest clean windows.
- `zoom=True` on alternate pages only: camera moves onto the marks (1.2 s, capped 1.4×); news headlines get a gentle 1.06 (`setup(slug, news={...})`). **Zoomed pages get no caption** (it overlaps the zoom).
- `crop=[x, y, w, h]` (source px) frames the part of the page that matters; keep the window height under ~800 px.

## 6. Blocks (all in `src/SqBlocks.tsx`)
| Block | Use |
|---|---|
| `SqFace` | the speaker (added by `build()` for "wide"/"punch" shots) |
| `SqKeyword`, `SqCenterWord` | text (see §4) |
| `SqUIInsert` | real page still, marks, zoom, pointer/clicks (`pointer=[{at, x, y, click}]`), clipping |
| `SqScreenRec` | screen recording in a browser window: `rec(a, b, name, [w, h], "site.com", caption, captionAt, view=[x, y, w, h])` — `view` crops into the UI so text is readable |
| `SqYouTube` | YouTube reference: `yt(a, b, id, title, channel, "Mon YYYY")` |
| `SqConnect` | apps connecting to something: logos pop on their words, lines draw on `connectAt` |
| `SqRoadmap`, `SqTileCarousel`, `SqChipWall`, `SqChecklist`, `SqTree`, `SqTimeline`, `SqThumbWall`, `SqRuns` | lists — a different one each time |
| `SqCounterStage` | number counting up over a page, unit after it stops |
| `SqTypeFile` | a folder → file typing (templates, file names) |
| `SqBRoll` | 1–1.5 s stock clip on literal lines, optional label |
| `SqPhotoCard` | a named person (Commons photo, name, role, credit, big logo) |
| `SqLogoTag`, `SqDocInsert`, `SqMontage`, `SqAgentMail`, `SqDeclineBars`, `SqOneInSeven`, `SqNoNeed` | special cases |
| `SqDMPack` | the comment → DM call to action at the end (glitch in is fine here) |
Timing props named `<lowercase>At` / `in` / `at` are absolute seconds in the plan; the loader makes them shot-local.

## 7. Glitch cuts
- ~4–5 per reel (`page(..., True)` / `ov(..., True)`), into real pages at energy points, and the final `SqDMPack`.
- **Never glitch into a full-stage dark block** (`SqRoadmap`, lists, counters): it shows ~0.2 s of black. Use a normal cut.

## 8. Sound
`build()` writes the SFX recipe automatically (`work/<slug>/sfx.json`) from the plan: whoosh into each page/graphic, glitch sound on glitch cuts, soft whoosh on zooms, marker sound on highlights, clicks for cursor/play buttons, swipe + pop for clippings, ticks for counters, pops for list items/logos, key taps for typing, slam on centre words, riser into COMMENT. Volumes 0.03–0.15. The mixer must report **voice peak = mix peak** (SFX never louder than the voice). Sounds: `public/sfx/*.wav` (made by `tools/make_sfx.py`, or the Earshot originals).

## 9. Workflow
1. **Prepare**: `bash tools/prepare.sh <camera file> <slug> hi` (use `hi` for Hindi/Hinglish speech, `en` for English). Makes the master, the voice copy, word times (`src/reels/<slug>/transcript.json`) and the face track.
2. **Beat table** from the transcript: one shot per ~1.5 s; for each line, what it means → the concrete proof → where it lives (official page / docs → Wikipedia → reputable news → official demo video → YouTube card → stock). Mark the 4–5 centre words and the CTA.
3. **Assets** into `public/reels/<slug>/`: page specs in `work/<slug>/pages/*.json` → `bash tools/capture.sh <slug> work/<slug>/pages/*.json`; demo clips → `demo/` (`ffmpeg -ss S -i in.mp4 -t 3.5 -an -vf "fps=60,scale='min(1920,iw)':-2,format=yuv420p" -c:v libx264 -crf 14 -g 30 demo/name.mp4`); thumbnails → `thumbs/`; stock → `stock/` (square 1080×1080); logos → `logos/`.
4. **Plan**: copy `examples/build_example.py` to `work/<slug>/build.py`, set `SLUG`, `DUR = master frames / fps`, write the shots, run it. It checks that shots are back to back, snaps every cut to the frame grid and prints shots / face % / pace.
5. `python3 tools/register.py` and `npx tsc -p .` (must be clean).
6. **Stills**: `node tools/stills.mjs SQ-<slug> work/<slug>/stills 0.4 <t1,t2,…>` at ~72 % of every shot, plus marks and centre words. Tile them (`ffmpeg -pattern_type glob -i 'f_*.jpg' -vf tile=8x6 sheet.jpg`) and look: nothing in the bars, nothing over the face, text readable on a phone, the right page for each name, no overlapping caption.
7. **Render** (one chunk at a time, never parallel): `bash tools/render.sh <slug> <camera file>` → `out/<slug>_final.mp4` (render → join → SFX mix → repair of randomly dropped frames).
8. **Check**: width/height/fps = the camera's, frame count = duration × fps; scan each glitch cut for a black frame (`signalstats` YAVG < 10 right after the cut). If one appears, re-render that frame with `npx remotion still` and overlay it (`overlay=enable='eq(n,N)'`, crf 10, audio copied).
9. **Deliver** under a new name, and report in plain words what each part shows and its sources (with dates and URLs).
10. **Clean up**: every Remotion bundle copies all of `public/` (can be GBs). `render.sh` and `stills.mjs` delete theirs; delete any leftover `remotion-webpack-bundle-*` in the temp folder.

## Feedback
Changes for one reel go into that reel's `work/<slug>/build.py`. When the user says a change is for every reel, update this file.

## Windows notes
Run every `bash tools/...` script from Git Bash. Python is `.venv/Scripts/python.exe`. Chrome is found at `C:/Program Files/Google/Chrome/Application/chrome.exe` (override with `CHROME`). Speech uses `bin/whisper/Release/whisper-cli.exe` (override with `WHISPER_CLI`). No Swift on Windows: the face position is fixed (centre) and HDR gets a plain ffmpeg tone-map.
