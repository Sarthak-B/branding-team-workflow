# plan.json

```json
{
  "face": {"x": 0.5, "y": 0.3},
  "options": {"banner": null, "captions": true, "sfx": true, "cta": {"button": "REGISTER NOW", "sub": "20 December, 7 PM"}},
  "scenes": [ ... ],
  "captions": [{"start": 0.1, "end": 1.2, "text": "within just 10 min"}]
}
```
- `face`: centre of the speaker's face as a fraction of the frame, read from `work/speaker_sheet.jpg`.
- Scenes must touch: each `start` equals the previous `end`, the first is 0. Minimum 0.4 s.
- A caption is cut at the end of its scene, so split captions at scene changes.

## Every scene
`type`, `start`, `end`, and optionally `in` (`cut`, `flash`, `leak`), `bg` (`lime green purple violet dark black card` or `#hex`), `zoom` (speaker, 1.0-1.5), `captions: false`, `caption_y`.

| type | needs | shows |
|---|---|---|
| `speaker` | | full-screen speaker |
| `split` | `asset` or `anim` | visual on top, speaker below; `lower: {asset}` replaces the speaker |
| `circle` | `asset` or `anim` | speaker in a green ring; `side`: `top` (room for tags on the right) or `left` (big phone) |
| `card` | | speaker in a frame, room for `icons` below |
| `asset` | `asset` | full-screen real footage, slow push-in |
| `stack3` | 3 `assets` | three wide clips stacked |
| `live` | `asset` | red dot + typed `title` above a framed clip |
| `anim` | `anim` | full-screen animation |
| `cta` | | speaker, button, arrows, optional `sub` line |

**asset:** `{"file": "demo.mp4", "in": 12.5, "speed": 1.5, "crop": [x, y, w, h], "fit": "cover"}`. `file` is relative to `assets/`; images work too. `crop` is in fractions of the source. `fit: "blur"` keeps a landscape clip whole on a blurred background.
The FlexiFunnels vertical phone demos (1080x1920, one centred phone) need `"crop": [0.15, 0.102, 0.678, 0.81]` in a `circle` scene. Their landscape versions fit `split` without a crop.

## Word-timed extras (any scene; `at` is the absolute time of the word)
- `tags`: `[{"text": "Checkout", "at": 4.2, "style": "lime"}]`. Use `lime` for the first one only. Up to 8 on a circle scene.
- `icons`: `[{"icon": "funnel", "label": "Funnel", "at": 5.1}]`, 4 per row, best on `card`. Icons: website funnel course checkout lead data payment sales domain mail phone chat user idea bolt live calendar check.
- `hook_boxes`: `["Mujhe aapke", "sirf 10 min", "chahiye"]`, for `split`.
- `timer`: `{"from": "10:00", "until": 3.2}`, for `split`. Only for a duration the speaker says.

## Built-in animations: `"anim": {"kind": ...}`
| kind | fields |
|---|---|
| `phone_chat` | `prompt`, `steps` [..], `app` |
| `title` | `big`, `sub` |
| `counter` | `to`, `prefix`, `suffix`, `label`, `decimals` |
| `flow` | `nodes`: [{`icon`, `label`, `at`}], 2-5 |
| `domain` | `url`, `ok` |
| `checkout` | `product`, `price` |

## Your own animation: `"anim": {"file": "anims/name.html"}`
The canvas is 1080x1920. Keep key content in x 90-990, y 250-1290; captions sit at y 1380 on `anim` scenes. `__ID__` and `__D__` (length in seconds) are filled in by the build. Prefix every id with the animation's name. Use `fromTo`, never `repeat: -1`, and leave the background transparent to show the scene's `bg`.
```html
<template>
  <style>
    #root { position: absolute; inset: 0; font-family: "Inter"; }
    #pulse-dot { position: absolute; left: 340px; top: 560px; width: 400px; height: 400px; border-radius: 50%; background: #c6f24e; }
  </style>
  <div id="root" data-composition-id="__ID__" data-width="1080" data-height="1920">
    <div id="pulse-dot"></div>
  </div>
  <script>
    const tl = gsap.timeline({ paused: true });
    tl.fromTo("#pulse-dot", { scale: 0.2, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.4, ease: "back.out(2)" }, 0);
    tl.fromTo("#pulse-dot", { y: 0 }, { y: -60, duration: __D__ - 0.45, ease: "sine.inOut", immediateRender: false }, 0.42);
    window.__timelines["__ID__"] = tl;
  </script>
</template>
```
