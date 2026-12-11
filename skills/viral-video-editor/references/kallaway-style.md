# Kallaway style: frame-verified spec

Source: frame-by-frame analysis of the Kallaway breakdown video. About 40 of his reels are shown full-screen inside it
(checked at 1080p, 2:00 to 7:50). Everything below was measured from those frames. The narration rules (28/72,
0.5–1 s, 17 scene types) are from the voice-over.

## The layout (every non-A-roll scene)
```
y 0–130     safe margin (pure black)
y 150–330   TITLE: white, bold tight sans (Inter Tight 700 ≈ 80 px), 1–2 lines, letter-spacing −0.035em
            · accent words in ITALIC SERIF (Instrument Serif) in the accent colour ("The First *View Ceiling*")
            · OR the key words in a solid accent BOX with white text ("[Weekly Analysis]", "[6 Hook Power Words]")
            · thin glowing accent UNDERLINE under the title when there's no box
y 330–1200  THE VISUAL (one focal object, glowing / real asset in a rounded card)
y ≈1230     ONE-WORD CAPTION: the word being spoken right now, white bold ≈54 px, pops in per word.
            Sometimes 2 short words ("a guide"). Emphasis words switch to italic serif.
y 1335–1920 A-ROLL PANEL: the speaker's ORIGINAL VIDEO (background and all), full width (18 px side inset),
            rounded top corners, thin border. NOT a cut-out. Engine: type "kstack".
```
The only time he's cut out is on light scenes where the speaker's head overlaps the panel edge ("BIG IDEAS"):
`"panel": "cutout"` (needs a matte).

## Full-screen A-roll scenes (the 28%)
His face fills the frame. One-word caption mid-lower (≈62 px, italic serif on emphasis words, e.g. *content*). Cut
in hard, often with a punch-in (zoom 1.1–1.2). Engine: type "kfull", `zoom`.

## Colour & texture
- Ground: near-black #050505 with a fine dot grid (22 px) + heavy vignette. Light variant: #EDEDEC with halftone
  dots and a grid that fades out toward the centre.
- ONE accent (red #E5172F by default; use the brand colour if asked), always on the single focal object, with a
  GLOW (box-shadow / drop-shadow ≈40 px at 50% alpha) and a soft radial bloom behind the visual.
- Objects look glossy and 3D: vertical gradients (accent → deep accent → accent), a white specular highlight
  on top (≈25% height), 1.5 px light stroke. See the funnel.
- Secondary colours appear only inside UI (script bars yellow, green and purple; graph line green; podium greys).

## Shape language
Circles = avatars and profiles (thick white or coloured ring). Rounded rectangles (20 px) = cards, rows, UI. Pills
and boxes = emphasis. Strokes are thin (1.5 px, ~13% white).

## The 17 scene types → engine visuals
| # | Scene (from the video) | Engine `visual` |
|---|---|---|
| 1 | One-object showcase: a real object or document, rounded corners | `image` (src, w, h, tilt) |
| 2 | iPhone / video showcase | `phone` (src video) |
| 3 | Multiple videos / circular previews: avatars rotating around an object | `orbit`, `cluster` |
| 4 | Listicles & chapters: dark rows with red number tabs; funnel as chapters | `list`, `funnel` |
| 5 | Script box ("Video Script", coloured label bars) | `script` |
| 6 | Graphs & numbers: revenue card + green line; podium bars; big glowing numbers | `linegraph`, `bars`, `counter` |
| 7 | Personal-brand profile card (IG-like: avatar ring, stats, Follow) | `profile` |
| 8 | Claude prompt box / real documents | `prompt` (typing), `image` |
| 9 | Element pipeline: social logos → curved lines → hub | `pipeline` (nodes with `logo`, `hub`) |
| 10 | UI elements & selectors (one highlighted with a glow) | `selector` |
| 11 | User icon fields (coloured by the logic; "91%" header) | `users` (grid or circle, percent) |
| 12 | Brain animations (realistic 3D brain + icons) | `brain` (supply a PNG via fetch_assets stock / cutout_image), icons[] |
| 13 | Circular lines: radar with sweep, avatars on rings | `radar`, `bullseye` |
| 14 | Line road map / constellation / infinity story loop | `storyline`, `roadmap`, `loop` |
| 15 | Calendar UI (days light up as he says them) | `calendar` |
| 16 | Artistic illustrations / metaphors (bullseye, road, chess horsemen) | `object` (PNG asset), `bullseye`, `neon` (line icon with glow) |
| 17 | CTA end card: `Comment “WORD” To Get This` + glowing preview card | type `kend` |
Extra: `bigword` ("STEP 1"), `split` (A vs B), `chips`, `collage`.

## Rhythm
- A new scene every ~1–2.5 s, and inside each scene something new every 0.5–1 s: staggered rows, counters,
  line draws, a selector lighting up, the word caption changing on every word.
- About 1 in 4 scenes is `kfull`. Never two `kfull` in a row longer than ~4 s total.
- Transitions are mostly hard cuts. Use `blur` / `whip` / `flash` on topic changes (with automatic whoosh/hit SFX),
  `push` for chapter changes. Don't put a transition on every cut.
- Alternate dark and light by section (`"mode": "light"`).

## Writing titles
2–5 words, Title Case, the payoff word in `*italic*` or `[box]`. Titles NAME the idea ("The Fandom *Progression*",
"Registered *Same Day*"). They don't transcribe the sentence; the one-word caption does that.
