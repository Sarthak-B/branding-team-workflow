# End-to-end AI-assisted video editing workflow (talking-head 9:16, podcast clips, YouTube tutorials), 2025-2026

Research date: 2026-12-14. About 18 tool calls. Source quality caveat: most "time saved" and "accuracy" numbers come from vendors (OpusClip, Submagic, Sarvam, Descript, Adobe). Independent practitioner evidence such as r/editors threads did not come up in searches, so practitioner opinion below comes mostly from editor blogs (RedShark, Frame.io) and review sites.

---

## Stage-by-stage map (summary, built from the cited findings below)

| Stage | Where AI saves time with good quality | Where it fails | Essential human decision / checkpoint |
|---|---|---|---|
| Ingest / logging | Scene-edit detection, multicam sync, bin logging (HeyEddie, Premiere Scene Edit Detection) | Little documented | Naming and organising takes; flagging the "good take" |
| Transcription | English word-level transcripts in Premiere, Resolve, Descript and Scribe are good enough to edit from | Hindi/Hinglish code-switching (script mixing, dropped English words); speaker labels wrong; timestamps drift 50-100 ms | Proofread names, jargon, brand terms; set a script convention (Roman vs Devanagari); fix speaker labels |
| Selects / paper edit | Text search, highlight-to-sequence (Premiere Paper Edit, Resolve IntelliScript best-take matching) | Picks on "loud words and keywords" | Editor chooses the story beats; approve the selects list before cutting |
| Rough cut | Transcript deletes ripple automatically; draft rough cuts from prompts (HeyEddie) | "won't replace deep narrative editing" | Approve the plain-English cut plan before render |
| Story / structure | LLM can propose orderings from the transcript | Misses setup→payoff, slow builds, subtle or emotional moments | Hook, arc, ending: human |
| Reframe / multicam | Active-speaker centering; Resolve SmartSwitch for multicam | Overlapping speech, off-camera faces, background people, screen recordings | Scrub every reframed clip; manual-override keyframes |
| Silence / filler | Bulk removal with "avoid harsh cuts"; adjustable silence | Choppy, synthetic speech when too aggressive | Keep the hesitations that show thinking and the pauses that add weight; listen on headphones |
| Captions | Auto word-level captions; code (Remotion) captions are easy to change | Spelling errors, accent slips, drift after concat, hidden behind overlays | Proofread every caption; set the style once in a template |
| B-roll / graphics | Lower thirds, titles, data callouts in code; AI mood or abstract inserts | ~36% of auto B-roll inserts contextually wrong in one test; "plasticky" AI footage; AI faces | Real footage for people and products; approve every insert |
| Sound / music | Enhance Speech / Studio Sound rescue bad rooms | Robotic, "gated" sound; strips breaths and laughter; v2 strength slider unreliable | Use a lower strength; A/B against the raw audio; loudness measured, not guessed |
| Color | Look matching / LUT transfer gets "about 80%" | ChatGPT grading no better than a standard LUT | Final grade and skin tones: human |
| QC | ffprobe / ebur128 metrics, frame-sampling at cut boundaries, critic pass | Agent can't "watch" video or "hear" audio | Human watches the final file end to end before publish |
| Export / publish | Batch renders, presets | n/a | Title, thumbnail, first frame, platform checks |

---

## 1. Text-based editing / paper edits and transcript-first workflows; Hindi/Hinglish accuracy

### Takeaway
Transcript-first is now the default first pass for interview, podcast and tutorial content in Premiere (Text-Based Editing plus the newer Paper Edit), Resolve 20 (IntelliScript) and Descript. Pros treat it as a selects and rough-cut engine, not a finishing tool. For Hindi/Hinglish, stock Whisper large-v3 struggles with code-switching. Indic-specialist models (Sarvam Saaras/Saarika, ElevenLabs Scribe v2, Hinglish Whisper fine-tunes) do much better on vendor benchmarks, but no independent head-to-head Hinglish benchmark exists, so test on your own audio.

### Cited Findings
- Adobe documents a "Create a sequence with Paper Edit" workflow inside Text-Based Editing; you open the Text panel and select the Paper Edit icon — [Adobe Help](https://helpx.adobe.com/premiere/desktop/edit-projects/edit-video-using-text-based-editing/create-a-sequence-with-paper-edit.html)
- Paper Edit appeared in Premiere Beta (build 34, 2026 post). It lets users highlight transcript sections and preview them before building a sequence. Testers asked for multi-take comparison, named range markers and in-mode search, and noted that selections persist only once you create a sequence — [Adobe Community](https://community.adobe.com/productUpdates/1546792/replies/7485763) (GA status not confirmed)
- Premiere's text-based flow: transcribe on import, build the rough cut through three-point edits from the transcript; deleting text in the sequence transcript ripple-deletes the clip — [Adobe Express tutorial page](https://new.express.adobe.com/webpage/UEgMRadmYVNSw)
- A Frame.io staff editor (2023, older) said in a documentary project the transcript became the primary working view, shrinking a process that once took several days — [Frame.io blog, 2023](https://blog.frame.io/2023/10/16/premiere-pro-text-based-editing/)
- TechRadar calls text-based editing "an integral part of the workflow for experienced and professional video editors" — [TechRadar](https://techradar.com/news/adobe-premiere-pro-update-lets-you-edit-videos-like-its-a-word-doc)
- Resolve 20 (April 2025) IntelliScript "will match the transcribed audio in media clips to the script and construct a timeline of the best selected takes, with any alternative takes placed on additional tracks for editor review" — [Blackmagic press release](https://www.blackmagicdesign.com/media/partial/release/20250404-02); [Engadget](https://www.engadget.com/apps/davinci-resolve-20s-latest-ai-feature-can-create-an-entire-timeline-based-on-a-script-120009351.html). No hands-on accuracy reviews found.
- RedShark (Matt Gregory, June 2025): Descript transcript editing cut a 30-minute interview to 5 minutes in half the usual time, but Descript fails at complex timeline edits and cinematic sequences — [RedShark News](https://redsharknews.com/ai-tools-for-video-editing-that-are-actually-useful-in-2025)
- Agent/code pipelines need **word-level verbatim** transcripts: phrase-level or normalized output loses the sub-second gap data cut decisions depend on. Scribe timestamps can drift 50-100 ms, so cuts are padded 30-200 ms — [browser-use video-use SKILL.md](https://cdn.jsdelivr.net/gh/browser-use/video-use@main/SKILL.md)
- **Hinglish / Indic ASR:**
  - CS-FLEURS (2025): Whisper-large-v3's CER on distinct-script code-switched pairs is about 3x higher than on same-script pairs. The authors say the limit is "the ability to interchangeably produce two distinct scripts within a single utterance-level decoding" — [arXiv 2509.14161](https://arxiv.org/pdf/2509.14161). Hindi-English is a distinct-script pair.
  - On code-switched Arabic, Whisper "failed to produce any code-switched words in all scenarios" and transliterated or translated them instead — [Casablanca, arXiv 2410.04527](https://arxiv.org/pdf/2410.04527) (analogous evidence, not Hinglish)
  - Trelis reports whisper-large-v3 at 29.74 WER on CoSHE-500 conversational Hinglish vs 13.67 for its fine-tune (vendor self-report) — [Trelis whisper-hinglish-preview](https://huggingface.co/Trelis/whisper-hinglish-preview). Its Tara model has a mixed mode that writes English in Latin script and Hindi in Devanagari — [Trelis Tara](https://huggingface.co/Trelis/tara)
  - Oriserve Whisper-Hindi2Hinglish (romanized output) claims to minimize hallucinations, with no comparison data — [Hugging Face](https://huggingface.co/Oriserve/Whisper-Hindi2Hinglish-Prime)
  - Sarvam Saaras V3: about 19.3% WER on IndicVoices top-10 languages, claimed better than Scribe v2, GPT-4o Transcribe, Gemini 3 Pro and Deepgram Nova-3 (vendor claim, Feb 2026) — [Business Standard](https://business-standard.com/technology/tech-news/saaras-v3-beats-gemini-gpt-4o-on-indian-speech-benchmarks-says-sarvam-ai-126021200384_1.html)
  - Saarika v2.5: 11.81% WER for Hindi on VISTAAR, 18.32% across 11 languages; flagged for deprecation — [Sarvam docs](https://docs.sarvam.ai/api-reference-docs/models/saarika)
  - Josh Talks independent report on ElevenLabs Scribe v2 (closed "Voice of India" set, OI-WER metric that credits spelling variants and code-mixing): 5.9% in Hindi up to 19.6% in Telugu — [Josh Talks report](https://elevenlabsreport.ai.joshtalks.com/)
- Speaker diarization errors are common: Adobe Podcast and Premiere mislabel speakers or switch them mid-sentence — [Adobe Community](https://community.adobe.com/bug-reports-728/transcribe-bug-switching-speakers-mid-sentence-1331745)

### Inferences
- For Hinglish creators, decide the caption and transcript **script convention** first: romanized Hinglish (most Reels audiences), Devanagari, or mixed. Then pick a model whose output matches it. Script inconsistency, not raw WER, is the main source of editing friction.
- Benchmarks use different metrics (WER, OI-WER, CER) and datasets, so the numbers are not comparable. A 10-minute in-house test set of your own speakers is the only reliable selector.
- Human checkpoint: proofread the transcript for names, brand terms, numbers and English technical words before any cut decisions. Errors there propagate into captions and LLM selects.

### Gaps
- No independent head-to-head Hinglish WER for Whisper large-v3 vs WhisperX vs Sarvam vs Scribe vs Deepgram found.
- No Deepgram Nova-3 Hindi/Hinglish figures found beyond Sarvam's comparative claim.
- No hands-on reviews of Resolve IntelliScript accuracy found. Paper Edit GA status unconfirmed.
- No r/editors threads surfaced in search.

---

## 2. AI clip selection (OpusClip virality score etc.): how pros view it; what humans do better

### Takeaway
Practitioners treat AI clippers as **candidate generators and shortlists, not pickers**. In the most detailed 2026 test (76 clips), about 62% were usable as-is, about 25% needed light edits and about 13% were unusable. The virality score did not predict performance: the best performer scored 64 and the weakest 87. Humans are better at setup→payoff, slow builds, quiet or emotional moments, and making sure the clip starts with the question that gives the answer context.

### Cited Findings
- BIGVU (Nov 5, 2026), summarizing a 30-day paid test by ScaleReach (a competitor) of 76 clips from 6 videos: 47 usable as-is, 19 needed light editing, 10 unusable. 4 of 11 auto B-roll inserts were contextually wrong. The best-performing clip had a virality score of 64 and the weakest 87. A long-time user said OpusClip gets clips to "70-90% of finished" — [BIGVU](https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/)
- Same source: the AI "finds hooks based on loud words, emotional tone, or keywords". It misses the strongest parts of slow-building content and struggles with quiet, layered, context-dependent moments. Captions have spelling errors and slip on some accents, clips end awkwardly, and default templates feel repetitive — [BIGVU](https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/)
- Reviewers describe the virality score as a useful shortlist, not a reliable predictor. Some creators found low-scoring clips beat the "winners" — [eesel.ai review](https://www.eesel.ai/blog/opusclip-reviews); [Marc Andrews](https://marcandrews.com/?p=6263)
- Officially the score runs 0-99 and estimates engagement and share likelihood. It is available only on paid plans — [OpusClip help](https://help.opus.pro/docs/article/virality-score)
- AI timestamps often start too late, skipping the interviewer's question that sets up the answer, and end too early, before the guest's closing line. Missing context is called the most common clipping problem — [NemoVideo](https://www.nemovideo.com/blog/ai-video-generator/how-to-use-ai-to-make-podcast-clips)
- Hybrid recommendation: AI produces a pool of candidates and an editor picks the best 5-8 and polishes them — [VidPros](https://vidpros.com/podcast-clips/). Reject any clip that needs more than one sentence of setup from outside the video — [Gen.pro](https://gen.pro/blog/how-to-build-an-interview-clip-channel/). A clip should reach a conclusion or useful turn rather than stop mid-thought — [CapCut guide](https://www.capcut.com/create/podcast-clips-for-social-media-long-form-editing)
- A 2026 roundup: "every AI clipper still needs human review before publishing" — [Foximusic](https://www.foximusic.com/blog/?p=621)
- Academic: PodReels studied human-AI co-creation of podcast teasers — [arXiv 2311.05867](https://arxiv.org/html/2311.05867v2) (2023)

### Inferences
- Human checkpoint for clips: (1) does the clip open on a hook that stands alone? (2) is the setup inside the clip? (3) does it land a payoff or turn? (4) does the ending resolve? Run this test on every AI candidate. Expect to discard or rework roughly 35-40%.
- Ignore the virality score for ranking across videos. At most, use it to order candidates within one source.

### Gaps
- No controlled study comparing retention of human-picked vs AI-picked clips.

---

## 3. Best practices: reframing, silence/filler removal, captions, AI B-roll, AI audio cleanup

### Takeaway
Each automation works as a first pass that needs a scrub-through. Reframing fails on crosstalk, off-camera faces and background people. Filler and silence removal goes wrong when it is too aggressive: speech without any hesitation sounds synthetic, so keep meaningful pauses. AI speech enhancement can go robotic and strip breaths and laughter, so run it at lower strength. AI B-roll suits only abstract or mood shots; use real footage for people and products.

### Cited Findings
**Reframing / multicam**
- Face-dependent tracking can't handle screen recordings or off-camera speakers. In rapid three-person talk, the crop "can hesitate or land on the wrong person for a second or two". Separate mic channels help identify the active speaker — [ClipSpeed blog (vendor)](https://clipspeed.ai/blog/speaker-tracking-ai-video.html)
- Premiere Auto Reframe locked onto people in the background and panned away from the subject — [Adobe Community](https://community.adobe.com/questions-729/can-t-get-auto-reframe-to-track-my-subject-1402358)
- OpusClip offers manual tracking when auto fails; manual crop changes take priority over the AI — [OpusClip help](https://help.opus.pro/docs/article/subject-tracking). Descript has "Center active speaker" (beta, uses AI credits) — [Descript help](https://help.descript.com/visuals/center-active-speaker)
- Resolve 20 SmartSwitch analyzes speaker activity to switch multicam angles automatically, aimed at interviews and panels — [Digital Camera World](https://www.digitalcameraworld.com/tech/software/davinci-resolve-20-mega-update-announced-with-over-100-new-features-including-ui-upgrades-and-ai-galore); [Blackmagic](https://www.blackmagicdesign.com/media/partial/release/20250404-02)
- RedShark lists Premiere Auto Reframe as genuinely useful for social and corporate work — [RedShark](https://redsharknews.com/ai-tools-for-video-editing-that-are-actually-useful-in-2025)

**Silence / filler removal**
- Descript's own editorial guidance: speech with no hesitation sounds synthetic. Cut repeated tics and keep the hesitations that show real thinking; an editor sometimes leaves silence in for pacing or emotional impact — [Descript blog: the art of filler word removal](https://www.descript.com/blog/article/the-art-of-filler-word-removal); [Descript fine cuts](https://descript.com/blog/article/fine-cuts-making-your-video-screen-ready)
- The "Avoid harsh cuts" option skips fillers that can't be removed without clipping neighbouring words — [Descript help](https://help.descript.com/script-editing/filler-words)
- Users report batch removal makes cuts feel "abrupt and choppy". Some skip removal because of the audio damage and ask for a smoothing-strength slider — [Descript feedback](https://feedback.descript.com/feature-requests/p/smoother-transitions-when-removing-filler-words-from-script); [Descript feedback 2](https://feedback.descript.com/features/p/filler-words-dont-ignoreremove-unless-they-can-be-cleanly-removed)
- Descript "Smooth jump cuts" uses generative Regenerate. You review the list of cuts and smooth only the ones you choose — [Descript help](https://help.descript.com/script-editing/smooth-jump-cuts)
- Code-pipeline thresholds (video-use skill): silences ≥400 ms are the cleanest cut targets; 150-400 ms only after a visual check; <150 ms unsafe (mid-phrase). Leave about 400-600 ms of air at speaker handoffs. Extend past laughs and punchlines. Use a 30 ms audio fade at every boundary to prevent pops. Never cut inside a word — [video-use SKILL.md](https://cdn.jsdelivr.net/gh/browser-use/video-use@main/SKILL.md)
- ffmpeg `silencedetect=noise=-35dB:d=0.6` combined with the transcript avoids mid-word cuts — [Christopher Alarcon blog](https://christopheralarcon.com/blog/claude-code-video-editing)

**Captions**
- Failure modes in agent pipelines: captions hidden behind overlays, captions drifting after concatenation (build the subtitle file with output-timeline offsets), and web fonts silently falling back to system fonts. Burn subtitles last in the filter chain — [video-use SKILL.md](https://cdn.jsdelivr.net/gh/browser-use/video-use@main/SKILL.md)
- Auto-caption spelling errors and accent slips in OpusClip — [BIGVU](https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/)
- Remotion handles word-by-word captions, lower thirds and title cards well, and keeping them in code lets you change a word without re-exporting — [OpenReplay blog](https://blog.openreplay.com/making-videos-claude-code-remotion/); [MindStudio](https://www.mindstudio.ai/blog/claude-code-video-editing-motion-graphics)

**AI B-roll vs real footage**
- Auto B-roll was contextually wrong in 4 of 11 inserts in OpusClip testing — [BIGVU](https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/)
- Common advice is a hybrid: AI for "environment" and "mood" shots, filmed footage for product demos; use real footage for any face the audience recognizes — [CapCut](https://www.capcut.com/create/stock-footage-vs-ai-b-roll); [Genra/dev.to](https://dev.to/genra_ai/ai-generated-video-vs-stock-footage-which-should-you-use-in-2026-19e7)
- Raw AI footage reads "over-sharp and plasticky"; a light pass of blur, grain and grade helps — [Hailuo knowledge](https://hailuoai.video/knowledge/ai-b-roll-vs-stock-footage-cost-analysis)
- Animoto survey (vendor): 82.6% of consumers think they've watched a video they suspected was AI; 36% say AI videos lower brand trust; tells cited are robotic gestures (67%), unnatural voice (55%) and lack of emotional tone (51%) — [Animoto State of Video](https://animoto.com/state-of-video)
- Generic filler B-roll "breaks trust" — [Pictory guide](https://pictory.ai/?p=18927)

**AI audio cleanup**
- Adobe's own guide: stick with the default enhancement level, and dial it back "if things start sounding a little too robotic" — [Adobe Podcast guide](https://podcast.adobe.com/en/guides/what-is-enhance-speech)
- User reports: robotic or garbled results; heavy noise removal makes the voice choppy; v2 (2024-25) "sometimes filters away laughter". A bug report says the 1-100% strength settings sound the same; a March 2026 post says the slider only lowers the processed channel's volume and causes distortion — [Adobe Community: robotic](https://community.adobe.com/t5/audition-discussions/enhance-causing-robotic-voice/m-p/14905124); [Enhance v2 thread](https://community.adobe.com/t5/adobe-podcast-discussions/enhance-speech-v2-is-here/m-p/14997753); [got worse thread](https://community.adobe.com/questions-514/adobe-podcast-enhance-got-worse-1498619) (anecdotal forum posts)
- Studio-Sound-type processing at maximum can sound "gated", stripping natural breath and room tone — reported via search summary of a guide; primary source not verified (see Gaps)
- Agent pipelines can't judge audio by ear, so measure loudness and peaks with ffmpeg `ebur128` and check duration with `ffprobe` — [video-use SKILL.md](https://cdn.jsdelivr.net/gh/browser-use/video-use@main/SKILL.md)

**Color**
- Colourlab AI "doesn't grade for you" but gets you "about 80% of the way there". Grading via ChatGPT tested no better than a standard LUT. Topaz is a rescue tool, "not a replacement" for grading or finishing — [RedShark](https://redsharknews.com/ai-tools-for-video-editing-that-are-actually-useful-in-2025)

### Inferences
- Reframe checkpoint: scrub every reframed clip at 2x looking for wrong-speaker frames during crosstalk; keyframe manual overrides. For multicam podcasts, per-speaker isolated audio is the most reliable switch signal.
- Silence policy for talking-head reels: cut silences ≥400 ms and keep breaths before key lines, which gives pacing without the "robot" feel. Tutorials need looser pacing, since viewers need time to process screen actions (inference, not sourced).
- Audio: process at reduced strength, A/B against the raw audio, and check that laughs and breaths survive. Normalize to platform loudness and verify by measurement.

### Gaps
- No primary 2025-26 source on Descript Studio Sound pitfalls specifically; the "gated" claim came from a search summary only.
- No authoritative sourced guidance on caption *style* (word count per line, karaoke highlight, safe zones) from editors; this is left to the platform-specs research.
- Music selection and AI music: not researched in depth.

---

## 4. Published case studies / time-savings data (2025-2026)

### Takeaway
Almost all quantified savings are vendor-published and self-reported (OpusClip, Submagic, MindStudio). They indicate large throughput gains for clip repurposing (roughly 3-10x more output, 24-60 hours saved per month or week). The most balanced data point is Descript's own observation that some enterprise teams cut editing time by 70% while others see little change.

### Cited Findings
- Submagic case study (Sept 2025): a short-form agency saves at least 24 hours/week after consolidating its workflow — [Submagic](https://www.submagic.co/case-studies/isaak-kesmen-agency)
- OpusClip agency case studies: 40+ hours/month saved and 8x more videos; one agency went from 3 videos/week to 2-3/day — [OpusClip](https://www.opus.pro/how-opusclip-saves-marketing-agencies-40hours-monthly-and-boosts-productivity-8x)
- OpusClip (Feb 2026, vendor) claims manual clip selection takes 2-3 hours per video vs minutes with AI, and 5-10 clips/day per editor vs 50+ per operator — [OpusClip blog](https://opus.pro/blog/ceos-say-ai-hasnt-boosted-productivity-but-ai-video-tools-prove-otherwise)
- MindStudio (2026): agency rose from 8 to 85 client videos/month (AI video *generation*, not clip editing) — [MindStudio](https://www.mindstudio.ai/blog/marketing-agency-scaled-video-production-10x-ai)
- Wyzowl 2026: 63% of marketers depend on AI tools to create or edit video; Descript commentary says some enterprise teams cut editing time 70% while others see little change — via [DesignRush](https://news.designrush.com/ai-video-editing-enterprise-marketing-speed-cost-quality)
- A user previously paid human editors about $10 per short before switching to OpusClip — [BIGVU](https://bigvu.tv/blog/opus-clip-tested-2026-where-ai-wins-40-percent-discard/)
- RedShark: half the time for a 30→5-minute interview cut in Descript; HeyEddie drafts "often need only minor tweaks" for interview rough cuts — [RedShark](https://redsharknews.com/ai-tools-for-video-editing-that-are-actually-useful-in-2025)

### Inferences
- How teams run it at volume (pattern built from the sources): AI generates candidates (clips, transcript, rough cut) → an operator triages using the human-checkpoint rubric → an editor polishes the top 5-8 → QC → publish. The savings come from replacing *scrubbing* with *reviewing*, not from removing review.
- Hidden costs the case studies omit: the roughly 13% unusable and 25% light-fix rate, and caption proofreading.

### Gaps
- No independent, audited time-savings study found. No data on quality or retention outcomes alongside the time savings.
- No agency SOP documents (e.g., review checklists) published by an agency were found.

---

## 5. Code/agent-built workflows (Claude Code, LLM agents, ffmpeg, Remotion)

### Takeaway
The working pattern in 2025-26: word-level transcript + silence detection → the LLM writes a cut list or EDL → ffmpeg executes per-segment extracts and a lossless concat → overlays and captions via Remotion/HyperFrames → automated QC (frame stills at cut boundaries, ebur128 loudness, ffprobe duration) → human review. It works well for cutting, captions, lower thirds and title cards. It breaks on visual judgment (agents read stills, not motion), on timing mismatches (fps/duration), text wrapping and layout, repeated re-encodes, and audio judgment.

### Cited Findings
- Core pattern: Claude reads the timestamped transcript and writes a cut list (EDL) that ffmpeg executes — [ChatPRD How I AI](https://www.chatprd.ai/how-i-ai/workflows/claude-code-short-form-video-editing); [MindStudio](https://www.mindstudio.ai/blog/automate-video-editing-claude-code)
- "Claude Code never watches the video directly": it relies on the transcript plus still frames — [Christopher Alarcon](https://christopheralarcon.com/blog/claude-code-video-editing)
- video-use skill rules: get the user to approve a plain-English plan before cutting; render a preview; inspect the *rendered output* at every cut boundary for visual jumps, waveform spikes, hidden subtitles and misaligned overlays; sample the opening, middle and close for grade consistency; run a critic review; cap self-evaluation at 3 passes, then report remaining issues to the user. Extract segments separately and use a lossless concat, because a single-pass filtergraph re-encodes repeatedly once overlays are added. Linear easing looks mechanical — [video-use SKILL.md](https://cdn.jsdelivr.net/gh/browser-use/video-use@main/SKILL.md)
- Existing tools: an ffmpeg skill with self-checking output — [kajisho5/ffmpeg-skill](https://raw.githubusercontent.com/kajisho5/ffmpeg-skill/HEAD/README.md); mcp-video with 26 MCP tools — [mcp-video](https://pastorsimon1798.github.io/mcp-video); ChatCut, where Claude cuts takes onto a live multi-track timeline that can be refined by hand — [ChatCut](https://chatcut.io/blog/edit-youtube-videos-with-claude-code-workflow)
- Anthropic-related deck "How Fable Edited Its Own Video" (June 2026) shows 17 takes across 4 scenes with take selection; body text not machine-readable — [deck](https://thariqs.github.io/cc-video-editing-deck/)
- Remotion failure points: a duration/fps mismatch with the component's frame numbers is "the single most common source of 'the video is the wrong length'"; text wraps badly (a title broke across lines; fixed-pixel positions failed in vertical); Claude reads images, not video, so export stills and check them for overlaps and cut-off text. Reliable uses are captions, lower thirds, title cards and data callouts. Installing Remotion's official skill helps — [OpenReplay](https://blog.openreplay.com/making-videos-claude-code-remotion/); [AutoAE: why Remotion videos look flat](https://autoae.online/blog/claude-remotion-videos-look-flat); [Motionbox](https://motionbox.io/blog/remotion-for-coding-agents)
- Inputs (prompt, fonts, assets) matter more than which model writes the code — [AutoAE](https://autoae.online/blog/claude-code-remotion-tutorial)

### Inferences
- Agent pipelines need explicit human gates at: (1) cut plan / selects approval, (2) rough-cut preview, (3) final watch-through with sound. Automated metrics (loudness, frame stills) catch technical faults but not pacing or story.
- Cache transcripts and don't re-transcribe unchanged sources (listed as a failure mode in video-use).

### Gaps
- Several agent-workflow sources are vendor-adjacent tutorials with unverified claims (e.g., "95% automated" Skool post) and were not relied on.
- No quantitative reliability data (e.g., % of agent cuts needing a fix).
