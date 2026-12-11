# plan.json reference (v3, HyperFrames)

All paths are relative to the plan's folder. `plan_to_hf.py` copies the media into `project/assets/media/`.
```json
{
  "fps": 30, "duration": 64.2,
  "theme": {"style": "kallaway", "accent": "#00C16A", "accentDeep": "#00592F"},
  "aroll": {"src": "raw.mp4", "track": "raw.faces.json", "cutout": "raw_cutout.webm"},
  "words": "raw.words.json",
  "music": {"src": "assets/music.mp3", "volume": 0.08},
  "sfx": [{"src": "assets/sfx/whoosh.wav", "at": 12.3, "volume": 0.4}],
  "scenes": [ {"start": 0, "type": "kfull", "title": "…"} ]
}
```
- `theme.style`: "kallaway" (accent, accentDeep, mode) or "premium" (vibrant, deep, white, black, mode).
  Per-scene `"mode": "light"|"dark"` flips that scene.
- `aroll.src`: the ORIGINAL footage. `aroll.track`: face track (auto-loaded from `<src>.faces.json`). The voice comes from it.
  `aroll.cutout`: a transparent speaker video (`hyperframes remove-background raw.mp4 -o raw_cutout.webm` or matte_video.py), for `pcutout`.
- `words`: `[{"w","s","e"}]` in seconds. It drives the Kallaway one-word captions and the premium word reveals.
- Timing: `start` (s). A scene ends at the next scene's start, or at its own `end`.
- `enter`: cut (default) · blur · whip · push · zoomout · flash · fade.
- Any scene: `"broll": {"query": "…", "line": "…"}` is filled by `scripts/broll.py resolve plan.json` (it sets `src`).

## Scene types
| type | what | keys |
|---|---|---|
| `kstack` | Kallaway: title / visual / one-word caption / A-roll panel | title, titleSize, titleTop, underline, visual + its keys, panel ("none" hides it), panelTop (1335), boxTop, boxH, panelZoom, emph[], glow, caption:false |
| `kfull` | Kallaway full-frame A-roll | zoom, title, captionY, emph[] |
| `kend` | CTA end card | word / title, src or cardText, cardColor |
| `phook` | Premium hook: speaker top, hook text, name call-out | text, special, spStyle ("serif"), spSize, name, role, calloutY, textY |
| `paroll` | Premium caption trio on full A-roll | text, special, zoom, textY, spStyle |
| `pcutout` | Speaker cut-out in front of a giant word | big, bigY, bigSize, text, special, cutZoom (needs aroll.cutout) |
| `pbroll` | Stock/reference clip or image + motion graphics | src (or broll{}), fx: text · counter · callouts · label (one or a list), grade (warm · cool · bw · punch · tealorange · theme · vintage · night), look:"clean", lead, big, textY, callouts[{text,icon,x,y,at}], labels[{text,track,anchor,side,dy,at}], title |
| `pfull` | Designed full-screen scene | headline (markup), size, upper, textY, visual + keys, boxTop, boxH |
| `html` | Anything else, hand-built | html (markup, ids prefixed with the scene number), css, js (GSAP lines on `tl`, times relative to the scene) |

Title markup: `*italic serif accent*`, `[accent box]`, `|` = line break.

## Visuals (`visual` + keys; kstack and pfull)
| visual | keys |
|---|---|
| image / card | src (image or video), w, h, fit |
| phone | src, h |
| list | items[], active (index or "all"), step |
| funnel | items[], badge |
| counter / number | from, to, prefix, suffix, dec, label, top, size, countDur |
| linegraph | points[], value, from, prefix, suffix, label, color, drawDur |
| bars | values[], labels[], active, prefix, suffix |
| selector | options[str or {label, icon, logo}], selected, select_at, cols |
| users | rows, cols, highlight 0–1, at, percent, percentLabel, hotColor |
| pipeline | nodes[{logo / icon, label}], size |
| prompt | prompt, label, typeDur |
| calendar | month, year, days, startDay (0 = Mon), highlight[], color |
| bigword | word, serif, size |
| neon | icon, label, size |
| cta | src or cardText, cardColor |

Icons: lucide names bundled in `hf/icons.json`. Logos: simple-icons slugs in `hf/logos.json` (whatsapp, instagram, youtube,
openai, claude, google, meta, shopify, razorpay…). Anything missing → use `image` with a real file, or an `html` scene.

## Rules the compiler already follows (keep them in `html` scenes too)
- One paused GSAP timeline per composition, `tl.fromTo(...)` only. No `Date.now()`, no random numbers, no timers, no infinite repeats.
- Timed media/elements carry `class="clip"` + `data-start`/`data-duration`. Never tween `display`/`visibility` on a clip.
- Never put a CSS transform on an element that GSAP also transforms. Animate a wrapper instead.
- 9:16 safe zone for text: x 120–960, y 150–1250 (the Kallaway panel owns y 1335–1920).
