# Premium talking head: frame-verified spec (the 4 principles)

Source: the "4 principles" video. The reels are shown full-screen from 1:10 to 6:10, and the measurements below
come from those frames.

## 1. Colours & fonts
- Take the accent from the footage (e.g. the lamp): `scripts/palette.py raw.mp4` → `--pick N`. The reference
  palette was: Gold #F2E186 (vibrant), Orange #8E4A2B (deep, rich), Warm white #F6EBE2, Warm black #15110E.
  Theme: `{"style":"premium","vibrant":…, "deep":…, "white":…, "black":…}`.
- Fonts: regular = Urbanist (PP Neue Montreal if licensed) 300–400. Special words = BOLD sans 700 (his favourite),
  or italic serif. Editorial headlines in full-screen scenes are Didone / serif display (Bodoni Moda / Playfair),
  often stacked UPPERCASE ("PEOPLE BUILD TRUST", "MITOCHON-DRIAL function", "LOOK THE BEST").

## 2. A-roll & subtitles
- **Hook** (`phook`): speaker in the upper ~60% fading into the background, hook text in the lower half:
  small light lead-in → the attractive phrase big, bold, in the vibrant colour → small tail aligned right.
  Name call-out bottom-left: the name in a WHITE BOX with black bold text, the role in light white text underneath.
- **Captions** (`paroll`): the same trio on every phrase (6–8 words), e.g. "what's your best advice for /
  **improving memory** / and focus". Words reveal as they're spoken. Alternate punch-in `zoom` 1.0 / 1.12.

## 3. B-roll & images (`pbroll`, `pbehind`)
- B-roll: full clip + rough texture + dark, blurred edges + cinematic text in the middle (light sans lead-in +
  big italic serif word, e.g. "UV light we know / *does damage*") → `fx: "text"`.
- An arrow from the text to the subject (`fx: "arrow"`, `target: [x,y]`), or a tracked selector with corner
  brackets (`fx: "select"`, `track: [[t,x,y,w,h]…]`, `label`).
- Text only: leading lines + camera pan (`fx: "lines"`).
- Images: side-by-side (image on one side, text on the other) → `pfull` with `layout:"side"`, `visual:"image"`.
  Text BEHIND the subject with a graphic outline around them → `pbehind` (`cutout` from scripts/cutout_image.py).

## 4. Full-screen animations (`pfull`, often `mode:"light"` on warm-white paper)
1. Two-object alignments: an object on one side with a cast shadow + text on the other (`layout:"side"`,
   `visual:"object"`), or upper/lower (headline top + element lower, `layout:"upper"`).
2. Graphs & numbers: a graph in the centre with text around it (`visual:"linegraph"`), bars in the lower half, build-ups.
3. Real elements: real images/videos snapping in with a clean stroke (`visual:"collage"`), split layouts with text in the centre.
4. One-object centred: a single element with a cast shadow and depth elements on the edges (`layout:"center"`, `visual:"object"`).
Highlight boxes inside headlines: `[volatile off]` → accent box, white text.

## Speaker cut-out scene (`pcutout`)
Giant word behind the speaker (needs `aroll.matte` from scripts/matte_video.py): `big`, `outline`, `glow`.
