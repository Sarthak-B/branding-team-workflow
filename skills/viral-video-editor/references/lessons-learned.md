# Lessons from v1 (read before every edit)

v1 was rejected ("looks shit, avatar clipping not even close"). Root causes, and the fix in v2:

1. **Built from narration, not frames.** v1 never saw the reference videos. v2 specs come from frame grabs. When
   anything is unclear, pull frames: `ffmpeg -ss T -i ref.mp4 -frames:v 1 f.jpg` and LOOK at them.
2. **Wrong speaker treatment.** v1 cut Kallaway's speaker out and floated a small head at the bottom. Kallaway uses
   the original VIDEO in a bottom PANEL. Cut-outs are only for specific scenes (premium hook / text-behind / light
   overlap).
3. **Cheap cut-outs.** rembg per-frame (u2netp) flickers and keeps colour spill. v2 uses Robust Video Matting
   (recurrent, temporally stable) with despilled edge colour (matte_video.py).
4. **Flat, tiny graphics.** v1 elements were flat grey boxes at ~60% of the needed size. v2: glossy gradients,
   specular highlight, glow, real assets, and elements that fill ~85% of the width.
5. **Captions.** Kallaway = ONE word at a time above the panel, not a 6–7-word sentence. Premium = the lead-in /
   SPECIAL / tail trio revealing word by word.
6. **Titles.** v1 used underline-only, oversized 2-line titles. v2: 2–5 words, italic-serif accent word OR a
   red box, thin glow underline.
7. **No motion system.** v1 used linear CSS tweens. v2+ uses eased GSAP timelines (HyperFrames since v3), staggered entrances, line draws,
   counters, blur/whip/flash transitions with SFX, and a slow camera push.
8. **Invented assets.** Prefer REAL elements: crop the footage itself (screens, dashboards, products), the brand's
   website (fetch_assets.py site), logos (Simple Icons by name), stock (fetch_assets.py stock). Never fake real
   numbers or documents.
9. **Always review your own output.** Render the contact sheet, compare it side by side with reference frames, fix,
   re-render. Then pull a frame strip from the final MP4 for 3 scenes to check motion.

10. **Speaker framing ("the avatar looks so down").** v2 first shipped with the speaker sinking to the bottom of the panel (chin
    cut off) and a blurry vertical crop of 16:9 footage. Fix: never pre-crop. Run face_track.py on the original and let the
    engine frame each shot around the face. Landscape sources go into the panel at landscape framing. Transparent
    cut-outs are bottom-anchored, so make them BIG (face ≈ 36% of width) or they sink. Always check a still of every
    speaker shot type: face in the upper third, whole head visible.
11. Full-frame shots from 1080p landscape footage are upscaled ~1.8×, so they're slightly soft. That's a limit of the source.
    For crisp full-frame reels, shoot vertical or 4K. Prefer panel/designed scenes over full-frame when the source is 1080p landscape.
12. **Credits wasted on full re-renders.** Look at `--snapshot` contact sheets first (seconds, free) and fix the plan there.
    Render the full video once, at the end. Cloud renders (`--render cloud`) cost HeyGen credits per minute, so use them only when asked.
13. **Unattended dashboard runs.** No one will answer questions. Choose the style from the content, write it in
    `notes.md`, and keep going. A skipped asset is better than a stalled job.
