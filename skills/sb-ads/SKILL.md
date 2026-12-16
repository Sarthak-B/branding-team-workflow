---
name: sb-ads
description: SB_ADS - turn a raw talking clip plus real assets into a finished 9:16 FlexiFunnels-style workshop / demo ad, automatically, in the style of the two SB reference ads (split-screen hook, speaker in a green circle over a phone demo, word-timed tags and icons, real proof footage, LIVE WORKSHOP scene, karaoke captions, REGISTER NOW ending). Real assets come first; gaps are filled with HyperFrames animation. Use when the user says "SB_ADS", "sb ads", "SB style ad", "make an SB ad", or gives a job folder with speaker.mp4 and assets.
---

# SB_ADS

Style source: `I NEED 10 min.mp4` (57 s) and `10 min visual demo_ads.mp4` (55 s). Key frames: `references/frames/`, look at them before planning.
Plan fields: `references/plan.md`. Working example that uses every layout: `references/example_plan.json`. A full 50 s ad with 9 custom animations: `examples/9dec_reel/` (copy its `anims/` as a starting point).

`ad-reel-style` is a different skill, made from the same references, with captions, banner and button removed and no generated visuals. Use that one only when the user names it.

## Job folder
```
<job>/speaker.mp4      raw talking clip (required)
<job>/assets/          REAL footage, photos, phone demos, logos
<job>/music.mp3        optional
<job>/anims/*.html     animations you write for this ad (optional)
<job>/plan.json        you write this
```
If the user gives loose files, make the folder and copy them in. Never edit or move the originals.

## Setup (once per computer)
Python 3.10+ with `numpy` and `pillow`, FFmpeg, Node.js 22+. HyperFrames: the HeyGen plugin (`claude plugin marketplace add heygen-com/hyperframes`, then `claude plugin install hyperframes@hyperframes`), or nothing at all, because the script falls back to `npx hyperframes`. Speech to text: whisper.cpp if HyperFrames installed it, else `pip install faster-whisper`. Sound effects come from the `media-use` skill and are skipped without it. `python K doctor` lists what is missing.

## Workflow
`K = scripts/sb_ads.py` in this skill's folder (`~/.claude/skills/sb-ads/scripts/sb_ads.py` when installed for Claude Code; `.skills/sb-ads/scripts/sb_ads.py` when a runner copies it next to the job).
1. `python K prep <job> [--lang hi|en]`: cuts silences, transcribes with word times, makes contact sheets. If it warns that speech is unclear, ask the user what is said there.
2. **Look** at `work/speaker_sheet.jpg` (set `face` from it) and every sheet in `work/sheets/`. Note which asset shows what, and at which second.
2b. Optional gradient look: `python K gradient <job>` cuts the speaker out (several minutes on CPU) and puts a brand gradient behind. Use it for plain studio backgrounds, then re-check `work/speaker_sheet.jpg`. Plan backgrounds `aurora` and `night` match it.
3. Write `plan.json` using the rules below. All times are in `work/speaker.mp4`. Start each scene, tag and icon on the exact `start` of the word it shows.
4. Show the user a short table (time, words, visual, real or animated) and list any proof line that has no real asset. Wait for an OK, unless they asked for no stops.
5. `python K build <job>`: fix every error and weigh every note.
6. `python K render <job>`: checks, renders and masters the sound. Then **look at `work/final_sheet.jpg`** and fix anything covered, cropped or wrong before you deliver `out/<job>.mp4`.
7. For changes, edit `plan.json` and repeat 5 and 6. Never hand-edit `project/`; build overwrites it.

## Choosing the visual: what is the speaker saying?
| Line | Scene |
|---|---|
| Hook or time promise ("sirf 10 minute") | `split`: phone demo on top + `timer` or `hook_boxes`, speaker below |
| Trust, explanation, objection ("you can leave the workshop") | `speaker`, full screen |
| Demo ("sirf chat karna hai") | `circle`, phone demo, `side: left` |
| List of features | `circle` + `tags`, or `card` + `icons`; one item per spoken word |
| Product name reveal | `anim: title` |
| Result ("business live", "collect payments") | `asset` phone demo, or `anim: checkout / flow / domain` |
| Proof (customers, crores, awards, events) | `asset`, then `stack3`; **real footage only** |
| Big number | `anim: counter`, next to real proof footage |
| "Live workshop / live demo" | `live` |
| Call to action | `cta`, the last 6-9 s |

## Story order (both references)
Hook 0-4 s → promise and demo 4-16 → feature list 16-24 → proof 24-34 → what you get 34-44 → live workshop 44-48 → CTA. Follow the speaker's real order when it differs.

## Style rules
- **Pace:** a new shot every 2-4 s. Nothing holds over 5 s without a new tag, icon or zoom, except the CTA.
- **Speaker:** visible at least half the time; full screen for the CTA. Never two animation scenes in a row for over 4 s.
- **Mix:** do not repeat one layout back to back. Use `zoom` 1.0 and 1.12-1.2 alternately on speaker scenes.
- **Transitions:** mostly `cut`. `flash` into proof or a reveal, `leak` when leaving the speaker for a demo. About one in three cuts gets one.
- **Captions:** 2-4 words, white box; upcoming words grey, spoken words black. One language through the whole ad: the references use English over Hinglish speech. Ask once if the user has not said. Hinglish goes in Latin letters. Translate the meaning, never word by word.
- **Captions hide** by themselves while tags are on a circle scene.
- **Colours:** purple #5126CD / #7600F4, green #4EFE00, lime #C6F24E, pale lime background, red only for banner and CTA.
- **Sound:** whoosh on transitions, pop on tags, typing on chat, master at -10 LUFS. All automatic.

## Assets: real first
1. If a supplied asset shows the line, use it. Pick the second that matches the word.
2. If none does, animate it: built-in `anim` kinds first, then your own HTML in `anims/` (read the `hyperframes` skill; start from the template in `references/plan.md`). You are free to design these: clean, readable, one idea per scene.
3. **Never animate or generate proof.** Customers, awards, testimonials, events and screenshots of results must be the user's own files. Without one, keep the speaker on screen and tell the user what to supply.
4. Every number, price, date and name on screen must be spoken or given by the user.
5. Do not generate or alter the speaker or any real person.
6. No AI clips with garbled text or watermarks. The references had both ("Filness Bumel", a sparkle mark). Build interfaces in HTML so the text is real.

## Switches (`options` in plan.json)
| Option | Default | Note |
|---|---|---|
| `captions` | true | false removes them all |
| `banner` | none | text turns on the red top bar; `\|` breaks the line |
| `cta.button` | REGISTER NOW | `""` removes button and arrows |
| `sfx` | true | |
| `music_volume` | 0.14 | used when `music.*` exists |

## Before delivering
Open the final sheet and confirm: no text over the face · tags and icons land on their words · the demo moment matches the line · spelling · every proof shot is real · the CTA is readable. You cannot hear the video: say so, and name any word or sound the user should check.
