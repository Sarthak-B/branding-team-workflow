---
name: clip-ads
description: Edit short-form ads, talking-head reels, podcast clips and product explainers in the clip_ads style. Use for speech-timed motion graphics, cuts, punch-ins, smooth slides, kinetic captions, animated proofs and Kallaway-style breakdowns, or to plan and critique those edits.
---

# clip_ads

Build the cut around what the viewer needs to see at each spoken beat. For an editing request, produce and review the actual edit with the available editor or renderer. For a breakdown or plan, give timecoded decisions. Preserve requested format, brand, duration, assets and delivery method. For a new vertical reel with no format specified, start at 1080 × 1920, preserving source cadence where practical.

## Make the voice cut first

1. Inspect media, frame rate, audio, alternate angles, graphics and transcript. Align words to audio. Mark the opening tension, explanation, evidence, payoff and any requested action. Remove false starts and repeated setup. Keep qualifications, cause and effect, and enough breath for the thought to land.
2. Choose the structure. **Podcast** — open on a self-contained interviewer question, cut to the answer, retain a concrete example and finish the story. **Ad** — open with the result or problem, reveal the mechanism, show actual evidence, then one clear action. **Teaching reel** — show the example, isolate the detail, demonstrate what changes, return to the presenter for the takeaway. Use only supported claims, amounts and testimonials.
3. For each beat record time in/out, spoken cue, focal object, crop, motion start → landing → hold, transition and sound cue. Let the important noun or stressed syllable coincide with the landing. Start movement earlier. Keep the face when expression carries meaning, switch to evidence when the viewer needs to inspect it.
4. Treat the reference videos as two layers. The landscape tutorials use boards, callouts and camera moves to explain examples. The vertical examples use much simpler framing. For a vertical deliverable, enlarge the useful example to fill the phone. Reserve tutorial boards for comparisons and behind-the-scenes stories.

## Choose a visual system

- **Speaker-led.** Place eyes in the upper half, keep the mouth clear and reserve space below for the hook. Sample an accent from the footage, derive bright and deep variants, tint light and dark neutrals. Use a clean sans at 300–400 and a key phrase at 600–700 if legible. An optional serif or script can replace the weight change. Briefly identify an unfamiliar speaker with name and role.
- **Graphic-led.** Short headline above, demonstration in the center, masked speaker below. Use charcoal with a faint dot texture and vignette, or off-white with a fading grid. Reserve one accent, often red, for the target. Use circular portraits, rounded cards, fine strokes and emphasis pills. The tutorial's blue annotations belong to its explanation layer.
- **Dark presentation.** For process breakdowns use a dark ribbed surface, restrained colored light near the lower edge, bright foreground panels and dim neighbors. Gold works for chapter tiles, cool blue for a timeline. Keep the texture stationary during small reveals.
- **Captions.** Compose around one meaningful phrase. Aim for one breath or roughly 6–8 words when readable. Split sooner for fast delivery. Set the anchor word first, arrange surrounding words, and reveal in speech order. Lock final line breaks before animation. Change emphasis by weight, color, underline or a short highlight wipe. Keep previous and upcoming lines dim only when context matters. Avoid simultaneous duplicate headline and caption text.

## Cut and move

These are adjustable implementation settings. The observation notes below identify specific reference timings. Use elapsed seconds and round absolute event times to output frames. W and H refer to the canvas. Scale pixel values with canvas width relative to 1080.

| Intent | How to execute |
|---|---|
| Clean splice | Cut directly on a clause, gesture or speaker handoff. Maintain eye line and action. Carry the same dialogue bed across B-roll. Use a brief audio crossfade on room tone if a splice clicks. |
| Emphasis punch | At the stressed word switch from 100% to approximately 112–120% in one frame, pinning the eyes. Hold through the point. Reset wider on the next thought. For a gradual build use a 100→105% push over 1.5–3 s instead. Respect source resolution. |
| Soft scene change | Ease outgoing defocus in over 0.13–0.20 s. Switch sources at peak blur. Sharpen the incoming shot over 0.16–0.24 s. Start with 8–16 px blur. Preserve a sharp reading interval on either side. |
| Push into proof | Zoom the whole board toward the selected tile, then enlarge the tile locally if needed. Keep its center under the focal point. Fade or crop neighbors as it fills the stage. Reverse to the same grid position for orientation. |
| Vertical slide | Move title, labels and old panel upward as a group. Bring the next panel from below on the same path. Use 0.45–0.75 s for a page change, strongest vertical blur at mid-travel. Mask overflow. Let a persistent background bridge both scenes. |
| Sideways handoff | Move outgoing content left as the next item enters from the right. Space cards by one card width plus a gap. Keep their labels attached. Reduce opacity and scale slightly at the edges. Stop exactly on the selected card. |
| Focus change | Hold the camera, dim neighbors to 15–35%, pull the selected object forward by 4–10% and sharpen it. Add a leader or selection box only after it settles. |
| Light transition | For a major reveal, expand one localized glow, briefly cover the cut near peak brightness, then let the light recede. Keep peaks isolated. Substitute a soft cut for reduced motion or flash-sensitive work. |

### Smoothness

- For a short entrance try cubic-bezier(0.16, 1, 0.3, 1) over 0.28–0.48 s. Start 2–5% H away, opacity 0 and scale 94–98%. End sharp, opaque and exactly aligned. Pick only the properties needed.
- For continuous page travel use cubic-bezier(0.65, 0, 0.35, 1). For a departure use cubic-bezier(0.55, 0, 1, 0.45) over 0.18–0.30 s. Keep velocity continuous across a shared pan. Avoid stopping on an empty intermediate frame.
- Parent moving panels, masks, shadows, leaders and labels together. Separate camera motion from local content. For depth, let distant layers travel about half as far as the foreground. Use direction-aligned motion blur during fast translation, zero at rest. Use defocus for a change of attention.
- Stagger related items by 0.05–0.10 s. Reveal the container, content, emphasis, then explanatory label. Let the next event start during the previous settle when they belong together. Use a small 102→100% settle only on playful badges. Keep document text and faces stable.
- For the fast Kallaway rhythm, test a new element every 0.5–1 s. A line extending or one word lighting up counts. Hold longer for a chart, unfamiliar product screen or emotional line. Check the result at real speed.

## Motion graphics library

Select by the spoken idea. Build graphics as separate editable layers when the editor supports them.

### Presentations, hooks and B-roll

- **Floating examples.** Lift one portrait clip from below, dim the underlying presenter, then fan supporting clips out behind it with staggered starts. Keep the central example largest. For a return to the speaker pull the group away and restore background clarity.
- **Chapter tile.** Arrange four tilted luminous tiles. Push toward one, let the other three leave the crop, straighten the chosen tile and reveal its label. For the light version use a numbered square, slide the title beside it and wipe accent color behind one word.
- **Comparison wall.** Build rows outward, drift across the wall, isolate a single example, then reveal two neighbors for comparison. For a curved filmstrip, distribute clips along shallow arcs above and below an empty headline lane. Maintain a readable center.
- **Tracked explanation.** Start a thin line at the object, draw toward free space, reveal the label at the endpoint. Track the anchor through movement. For a palette, sample the original shot, detach color dots into a row, then expand each into a labeled swatch.
- **Cinematic insert.** Cut to relevant footage, darken edges and use restrained grain. Put text in negative space or behind a properly masked subject. Use a tracked rectangle for a small detail. For a single product, center it with a grounded shadow and soft edge elements. For a comparison, align two objects or stack title over object.
- **Transcript and timeline.** Highlight matching opening lines across examples, zoom to one passage and dim the rest. Build interviewer and guest lanes from actual speech spans. Reveal angle thumbnails underneath as the preview changes. Collapse into a horizontal sequence of question, answer and payoff. For a finished podcast clip use the resulting cuts directly.

### 17 Kallaway scene choices

| Spoken idea | Build and animate |
|---|---|
| 1. Document or object | Bring the evidence to center, enlarge the relevant section and expose one annotation. |
| 2. Phone or video | Slide a rounded viewport into place. Play the example inside the mask while the frame stays fixed. |
| 3. Multiple creators | Fan previews around a hub. Rotate positions on a shallow arc, keeping portraits upright. |
| 4. List or funnel | Reveal one row per step, dim completed rows and advance the accent downward. |
| 5. Script | Show the passage, then wipe a highlight behind the exact words being discussed. |
| 6. Numbers | Establish axes and units. Grow bars from a shared baseline or draw a line left to right. Land on the verified value. |
| 7. Profile | Reveal avatar, identity and relevant profile detail in order. Crop away distractions. |
| 8. Prompt or output | Show the input, reveal the critical phrase, then expand the actual result from the same panel. |
| 9. Workflow | Show the first node. Draw a connector to the next, activate that node, repeat in process order. |
| 10. Selector | Expose the options, move the outline and settle on one choice. Change the corresponding result. |
| 11. Audience | Populate an icon field in waves. Recolor the relevant group together. Avoid implying unsupported proportions. |
| 12. Psychology | Hold a brain illustration centrally and reveal one related icon or label per concept. |
| 13. Relationships | Draw a ring around a fixed idea, add satellites and illuminate only the current connection. |
| 14. Roadmap | Draw a path between milestones. Fill each dot as the narration reaches it. |
| 15. Calendar | Establish the time scale and highlight dates or blocks in sequence. Hold the final range. |
| 16. Metaphor | Pick one recognizable object such as a target. Animate the action that explains the comparison, then stop. |
| 17. End card | Show the actual resource or product. Reveal one requested action beside it. Allow enough time to read and act. |

## Reference observations for calibration

Times are local to the three supplied 60 fps recordings. Measurements come from reduced-resolution frames. The easing curves and most design settings above are practical reconstructions. The original project keyframes are unknown. The source files are optional for using this skill.

| Source and elapsed time | Observed sequence and editing implication |
|---|---|
| Four Principles 00:42–00:44 | A portrait example rises over the speaker and the backdrop darkens. Set the card above a separate dimming layer. |
| Four Principles 00:50.75–00:59.92 | A bright radial reveal leads to chapter tiles. The overview returns and narrows to one tile. Use the overview to establish the chapter order. |
| Four Principles 01:23–01:25 | The shot shrinks as sampled dots move below it. Reserve the destination space before releasing the dots. |
| Four Principles 02:29.52–02:33 | A small stack spreads horizontally behind a front card, then travels upward. Keep the front card above the others throughout. |
| Four Principles 04:57.95–04:59.12 | A pair of examples travels left, the next group resolves from the right and its members appear in sequence. |
| Four Principles 06:15.78–06:16.35 | The entire row lifts past the top as the presenter comes up from below. Move both on one continuous vertical track. |
| Kallaway 01:35.62 | The presenter jumps to a tighter crop at frame 5737. Use a direct cut for this emphasis. |
| Kallaway 02:30.45–02:31.35 | The numbered title clears upward. The reel rises from below in the same direction. |
| Kallaway 03:06.60–03:07.20 | At offsets 0, 0.2, 0.4, 0.6 s the centered card occupies approximately 53%, 64%, 73%, 78% of frame height. Interpolate these heights smoothly with diminishing speed. Preserve aspect ratio. |
| Kallaway 04:15.90–04:16.50 | The annotated group sweeps up through vertical blur. The grid is briefly exposed before the next examples enter. |
| Podcast Clipper 00:12.42 and 00:45.78 | Soft cuts at frames 745 and 2747. Detail falls across roughly the last 10 frames and recovers over about 12–14 frames. At 30 fps try 5 frames out and 6–7 in. |
| Podcast Clipper 00:20.72–00:31.22 | An upload panel clears upward, a strip expands across the frame, then the strip rises to reveal aligned transcripts and a second row. Keep each column tied to its clip. |
| Podcast Clipper 00:54.05–01:08 | Speaker blocks build left to right. Thumbnails follow below. The preview changes independently before the assembly slides up. |
| Podcast Clipper 01:11.30–01:12.20 | The outgoing portrait moves left and slows near the edge as the incoming answer takes center. Keep the baseline fixed. |
| Podcast Clipper 01:25.52 and 01:36.68–01:37.08 | A localized wash peaks over the interface. A later broader bloom bridges the recap to the icon. Reserve this emphasis for a major change. |
| Podcast Clipper 01:30.75 and 01:32.58 | Interviewer and guest switch inside a stationary video window. Cut the nested footage while the checklist remains stable. |

## Final pass

Watch at phone size with sound, then muted. Check that each landing matches speech, the eye can follow the subject, the proof is readable and the action is clear. Keep sound effects selective and below dialogue. Scrub the frames around every transition for exposed edges, accidental blank frames, text reflow, mask drift, blur that lingers and discontinuous velocity. Verify crop, interface-safe margins, first and last frame, audio sync and exported duration. Fix visible defects and review the rendered file before delivery.

