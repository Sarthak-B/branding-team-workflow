# Training this skill on a NEW editing style (the meta-method from the videos)

All three source videos built their skills the same way. Repeat it for any style the user wants:

1. **Collect references:** about 5–10 viral videos in the target style (the podcast skill used 9).
2. **Break them down frame by frame + word by word:**
   `python scripts/analyze_reference.py ref*.mp4 -o analysis/ --every 0.5`
   Then LOOK at every `sheet_XX.jpg` and read every `report.md` (cut timing, face vs graphic share, colours,
   transcript aligned to shots).
3. **Study the common patterns.** Ask these questions explicitly:
   - **Script:** what does the hook look like across the videos? How was it chosen? How does the story play
     out? How does the speaker explain the point or tell the story? What's cut, what's kept, where are the
     transitional statements?
   - **Visual system:** layout bands, fonts and weights, colour palette (ground vs accent), backgrounds,
     shape language (radius, stroke), textures.
   - **Scene types:** list every recurring scene and *when* it's used (what the speaker is saying at that moment).
   - **Rhythm:** average shot length, how often a new element appears, the A-roll vs full-screen ratio.
   - **Camera (if filmed):** angle-change frequency, who is on screen when, how angles serve the story.
4. **Write it down** in `references/<style>.md` using `style-template.md`: fundamentals, scene-type table
   (trigger → recipe), numbers, procedure.
5. **Map it to the engine:** add a theme in `theme()` in `scripts/plan_to_hf.py`. Map each scene type to an existing scene
   `type` + `visual`. If one is missing, write a React component in `components/Visuals.tsx` (add it to VISUALS) or
   `scenes/Scenes.tsx` (add it to SCENES), using `useScene()` plus `sp()`/`lin()`/`enter()` for motion. Re-run
   setup.sh (or copy into ~/.vve/engine) so renders pick it up.
5b. **Pixel-check against the references:** grab a reference frame and your still at the same moment and look at them
   side by side (layout bands, sizes, colours, glow, fonts). Repeat until they match. This is the step v1 skipped.
6. **Test on a sample:** edit one raw video, render a contact sheet, compare it side by side with the
   references, fix the differences, re-render.
7. **Package it:** add the style to SKILL.md's style router.
