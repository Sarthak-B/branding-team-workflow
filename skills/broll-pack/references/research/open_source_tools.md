# Open-source building blocks for AI-assisted video editing (Claude Code + ffmpeg/Python, Windows + NVIDIA), as of Dec 2026

Method note: Star counts, license (SPDX id as GitHub reports it), last-push date and archived flag were pulled live from the GitHub REST API (`https://api.github.com/repos/<owner>/<repo>`) on 2026-12-14. "Pushed" means the last push to any branch, which shows activity but is not a release date. The unauthenticated API limit ran out before 5 repos were checked: lagmoellertim/unsilence, Shaarav4795/ClippedAI, OpenTimelineIO adapters (OTIO core was checked through its web page), and remotion-dev/remotion (also checked through its web page). Some repos have been renamed or moved, and the API followed the redirect. Those are flagged below.

## Cutting / silence / filler removal

### Takeaway
auto-editor is the clear default. It is actively maintained (pushed 2026-12-13), Unlicense, and exports to NLE timelines. Use lossless-cut for manual lossless trims. jumpcutter is effectively abandoned. Filler-word ("um/uh") removal has no strong standalone OSS tool. Build it from word-level timestamps (WhisperX/faster-whisper) plus an ffmpeg concat or EDL step.

### Cited Findings
- **WyattBlue/auto-editor**: 6,430 stars, Unlicense, pushed 2026-12-13, not archived. "Effort free video editing!" — [GitHub API](https://api.github.com/repos/WyattBlue/auto-editor) / [repo](https://github.com/WyattBlue/auto-editor)
- **carykh/jumpcutter** (the original silence-speedup script): 3,147 stars, MIT, last push 2024-02-28. Treat as abandoned/reference only — [GitHub API](https://api.github.com/repos/carykh/jumpcutter)
- **mifi/lossless-cut**: 47,078 stars, GPL-2.0, pushed 2026-12-14. "The swiss army knife of lossless video/audio editing" — [GitHub API](https://api.github.com/repos/mifi/lossless-cut)
- **lagmoellertim/unsilence**: exists (the API returned data, but a console encoding error hid the stats). Status unverified — [repo](https://github.com/lagmoellertim/unsilence)

### Inferences
- For a Claude Code skill, auto-editor is the best CLI to wrap. From training knowledge (not re-verified here), it ships Windows binaries via pip and can export Premiere XML, FCPXML, Resolve and ShotCut timelines, which fits the "AI rough cut, human finishes in NLE" goal. Check this with `auto-editor --help` before relying on it.
- Filler removal: transcribe with word timestamps (see next section), have Claude choose word spans to drop, then render with ffmpeg `select`/`aselect` or the concat demuxer, or emit an EDL/OTIO.

### Gaps
- No dedicated, maintained OSS "filler word remover" with Hindi support was verified.
- I did not check unsilence's maintenance date (rate limit).

## Transcription / alignment / diarization (incl. Hindi/Hinglish)

### Takeaway
For Windows + NVIDIA, the core stack is faster-whisper (CTranslate2, CUDA) or WhisperX (faster-whisper + wav2vec2 alignment + pyannote diarization). All are active in late 2026. stable-ts is now archived. The easiest Windows route is Purfview's standalone faster-whisper executables (no Python needed, but no license file). For Hinglish, stock Whisper large-v3 is weak. Open fine-tunes (Trelis/tara Apache-2.0, Trelis whisper-hinglish-preview) report large WER gains.

### Cited Findings
- **openai/whisper**: 114,718 stars, MIT, pushed 2026-08-31 — [GitHub API](https://api.github.com/repos/openai/whisper)
- **SYSTRAN/faster-whisper**: 27,501 stars, MIT, pushed 2026-11-25. "Faster Whisper transcription with CTranslate2" — [GitHub API](https://api.github.com/repos/SYSTRAN/faster-whisper)
- **m-bain/whisperX**: 26,804 stars, BSD-2-Clause, pushed 2026-11-21. "ASR with Word-level Timestamps (& Diarization)" — [GitHub API](https://api.github.com/repos/m-bain/whisperX)
- **jianfch/stable-ts**: 2,293 stars, MIT, **archived = True** (last push 2026-05-30). Flag: no longer maintained — [GitHub API](https://api.github.com/repos/jianfch/stable-ts)
- **linto-ai/whisper-timestamped**: 2,866 stars, **AGPL-3.0**, pushed 2026-09-28. Word timestamps plus confidence — [GitHub API](https://api.github.com/repos/linto-ai/whisper-timestamped)
- **pyannote/pyannote-audio**: 10,907 stars, MIT, pushed 2026-12-03. Diarization building blocks — [GitHub API](https://api.github.com/repos/pyannote/pyannote-audio)
- **NVIDIA/NeMo** now redirects to **NVIDIA-NeMo/Speech**: 18,841 stars, Apache-2.0, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/NVIDIA/NeMo)
- **ggml-org/whisper.cpp**: 56,181 stars, MIT, pushed 2026-12-11 — [GitHub API](https://api.github.com/repos/ggml-org/whisper.cpp)
- **Purfview/whisper-standalone-win**: 3,276 stars, **no license** reported, pushed 2025-11-07. "Whisper & Faster-Whisper standalone executables for those who don't want to bother with Python" — [GitHub API](https://api.github.com/repos/Purfview/whisper-standalone-win)
- **MahmoudAshraf97/whisper-diarization**: 5,677 stars, BSD-2-Clause, pushed 2026-08-15. Whisper plus speaker diarization — [GitHub API](https://api.github.com/repos/MahmoudAshraf97/whisper-diarization)
- **AI4Bharat/vistaar** (Indian-language ASR benchmarks and training sets): 102 stars, MIT, last push 2025-06-08 — [GitHub API](https://api.github.com/repos/AI4Bharat/vistaar)
- Hinglish models (model cards, vendor-reported numbers):
  - **Trelis/whisper-hinglish-preview**: Whisper-large-v3 fine-tune. Reports 13.67 WER on CoSHE-500 vs 29.74 for base large-v3. Training data is CC-BY-NC-4.0, which may limit commercial use — [HF](https://huggingface.co/Trelis/whisper-hinglish-preview)
  - **Trelis/tara**: ~2B params, built on Whisper large-v3, has a "mixed-code" mode, Apache-2.0. Reports 8.37 WER on CS-FLEURS — [HF](https://huggingface.co/Trelis/tara)
  - **shunyalabs/zero-stt-hinglish**: Whisper Medium fine-tune on code-switched speech. License not confirmed — [HF](https://huggingface.co/shunyalabs/zero-stt-hinglish)
  - **hitl-systems/lipi-hn**: small, CPU-oriented, Roman-script output. Reports 29.0 WER on its own Hinglish split — [HF](https://huggingface.co/hitl-systems/lipi-hn)
- OpenShorts uses faster-whisper, or Parakeet on GPU, for word-level timestamps and says 8 GB VRAM is enough for `large-v3-turbo` — [openshorts README](https://github.com/mutonby/openshorts)

### Inferences
- Recommended pipeline for a skill: faster-whisper (large-v3 / large-v3-turbo, CUDA float16) → WhisperX alignment for tight word timings → pyannote only when multi-speaker. For Hinglish, test Trelis/tara (permissive license). Whisper-family fine-tunes can usually be converted to CTranslate2 so faster-whisper can run them, but this was not verified per model.
- Script choice matters for captions. Whisper on Hindi audio tends to output Devanagari, while creators often want Romanized Hinglish. Some fine-tunes above output Roman script. Decide output script explicitly.
- pyannote models are gated on Hugging Face (ClipsAI's README notes an HF token is required), so the skill setup must include accepting the model terms and providing a token — [ClipsAI](https://github.com/ClipsAI/clipsai)

### Gaps
- No independent (non-vendor) Hinglish WER comparison was found. All numbers are self-reported.
- Windows CUDA/cuDNN version requirements for faster-whisper/CTranslate2 were not re-verified this session.
- AI4Bharat IndicConformer and similar NeMo-based Indic models were not checked.

## Clip finding / shorts generation (OpusClip alternatives)

### Takeaway
The active, popular projects are full apps (Docker/web UI) rather than libraries: OpenShorts (10.6k stars), AI-Youtube-Shorts-Generator (6.8k), and SupoClip (4.5k). They all use the same recipe: Whisper transcript → LLM ranks "viral" moments → face-tracking crop → burned captions. The quality of their "virality" picks depends on the LLM prompt. These repos are better as references or components than as a finished editorial product. ClipsAI, the cleanest library, has been dormant since Jan 2024.

### Cited Findings
- **mutonby/openshorts**: 10,559 stars, MIT, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/mutonby/openshorts)
  - Gemini ranks the transcript and scene boundaries to pick 3–15 moments of 15–60 s with a virality score. It can point `LLM_BASE_URL` at a local OpenAI-compatible server (Ollama/LM Studio/vLLM).
  - Auto layout, on-screen content detection and silent videos still require Gemini.
  - Reframing: PySceneDetect scenes, then per-scene modes TRACK (MediaPipe + YOLOv8 face tracking), GENERAL (blur bg), SPLIT (two speakers stacked), SCREENCAST.
  - Self-hosted via Docker Compose, CPU by default. The README says an 8-min video takes 5–8 min on CPU.
  - NVIDIA GPU is optional (NVIDIA Container Toolkit, NVENC, CUDA Whisper). On Windows it needs Docker Desktop with the WSL2 backend.
  - The `cloud/` directory is under a separate commercial license — [README](https://github.com/mutonby/openshorts)
- **Anil-matcha/AI-Youtube-Shorts-Generator** (formerly SamurAIGPT/…, redirected): 6,799 stars, MIT, pushed 2026-12-11. Describes itself as an "Open-source alternative to Opus Clip, Vidyo.ai, Klap & SubMagic" — [GitHub API](https://api.github.com/repos/SamurAIGPT/AI-Youtube-Shorts-Generator). Uses an LLM for highlight detection and Whisper for transcription, and needs an LLM API key — [search summary of repo](https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator)
- **FujiwaraChoki/supoclip**: 4,533 stars, license NOASSERTION (custom/non-standard; check before reuse), pushed 2026-12-14. "An open-source OpusClip alternative" — [GitHub API](https://api.github.com/repos/FujiwaraChoki/supoclip)
- **ClipsAI/clipsai**: 849 stars, MIT, **last push 2024-01-17 (dormant)** — [GitHub API](https://api.github.com/repos/ClipsAI/clipsai)
  - Python library. Transcribes with WhisperX, finds clips from the transcript, and `resize()` reframes to 9:16 following the current speaker using pyannote diarization (needs an HF token).
  - Designed for "audio-centric, narrative-based videos" (podcasts, interviews) — [README](https://github.com/ClipsAI/clipsai)
- **Shaarav4795/ClippedAI**: exists, local OpusClip alternative. Stats not retrieved (encoding error) — [project page](https://shaarav4795.github.io/ClippedAI)
- Other listed (unverified) projects: OpenClipper (GrepCut, MIT desktop), vibeclip (AGPL-3.0), clippyme — [openalternative](https://openalternative.co/alternatives/opusclip), [GitHub topic opus-clip](https://github.com/topics/opus-clip)

### Inferences
- Honest quality assessment: none of these has published evaluation of clip quality. Their "virality scores" are LLM opinions on transcript text. For a non-slop workflow, Claude Code itself (reading a timestamped transcript plus scene list) can do the moment-selection step. Borrow only the mechanical parts: OpenShorts' TRACK/SPLIT/GENERAL reframing logic, or ClipsAI's speaker-follow resize.
- OpenShorts is Docker/WSL2-first on Windows, which adds friction for a native-Windows Claude Code skill. Reuse its approach rather than running the whole app.

### Gaps
- No independent benchmark or blind comparison of OSS clippers vs OpusClip was found.
- I did not test any of the apps.

## Reframing / face tracking, scene detection, audio cleanup, loudness

### Takeaway
Build reframing from MediaPipe (Apache-2.0) face detection plus smoothing; YOLO (Ultralytics) is more robust but AGPL-3.0. PySceneDetect (BSD-3, active) is the standard for scene cuts. For audio, use DeepFilterNet for speech denoise (active) and ffmpeg-normalize for EBU R128 loudnorm (active). Demucs is archived; use python-audio-separator (active, wraps Demucs/MDX/RoFormer models) instead. resemble-enhance is stale since Dec 2024.

### Cited Findings
- **google-ai-edge/mediapipe**: 38,156 stars, Apache-2.0, pushed 2026-12-12 — [GitHub API](https://api.github.com/repos/google-ai-edge/mediapipe)
- **ultralytics/ultralytics**: 64,254 stars, **AGPL-3.0**, pushed 2026-12-14. Describes YOLO27/YOLO26/YOLO11/YOLOv8 — [GitHub API](https://api.github.com/repos/ultralytics/ultralytics)
- OpenShorts combines MediaPipe and YOLOv8 for face-tracking crops, plus PySceneDetect for per-scene layout decisions. This is a working reference implementation — [openshorts README](https://github.com/mutonby/openshorts)
- **Breakthrough/PySceneDetect**: 5,830 stars, BSD-3-Clause, pushed 2026-12-05 — [GitHub API](https://api.github.com/repos/Breakthrough/PySceneDetect)
- **Rikorose/DeepFilterNet**: 5,228 stars, license NOASSERTION (dual MIT/Apache in repo per training knowledge, unverified), pushed 2026-11-06. "Noise supression using deep filtering" — [GitHub API](https://api.github.com/repos/Rikorose/DeepFilterNet)
- **facebookresearch/demucs**: 10,447 stars, MIT, **archived = True**, last push 2024-04-24 — [GitHub API](https://api.github.com/repos/facebookresearch/demucs)
- **nomadkaraoke/python-audio-separator**: 1,562 stars, MIT, pushed 2026-12-14. Stem separation via CLI or Python package with many models — [GitHub API](https://api.github.com/repos/nomadkaraoke/python-audio-separator)
- **resemble-ai/resemble-enhance**: 2,527 stars, MIT, last push 2024-12-03 (stale) — [GitHub API](https://api.github.com/repos/resemble-ai/resemble-enhance)
- **slhck/ffmpeg-normalize**: 1,551 stars, license NOASSERTION, pushed 2026-12-07. "Audio Normalization for Python/ffmpeg" — [GitHub API](https://api.github.com/repos/slhck/ffmpeg-normalize)

### Inferences
- The old Google AutoFlip (inside MediaPipe) has no maintained standalone successor that was verified. A MediaPipe face detector with EMA/Kalman smoothing that emits an ffmpeg `crop` expression or a per-segment crop list is the practical DIY path, and fits a Claude Code skill well.
- Prefer MediaPipe over Ultralytics if the AGPL license is a concern for distributed or commercial skills.
- Loudness targets (e.g., -14 LUFS for social, -16 LUFS for podcasts) use ffmpeg's two-pass `loudnorm`, which ffmpeg-normalize automates.

### Gaps
- No maintained AutoFlip successor repo was verified.
- No GPU benchmark for DeepFilterNet on Windows was found.

## Programmatic video / motion graphics / captions

### Takeaway
Two code-first renderers dominate and both ship official Claude Code skills. HyperFrames (HeyGen, Apache-2.0, HTML→MP4 via headless Chrome + FFmpeg) and Remotion (React, ~79.5k stars, special license that requires a paid company license in some cases). Motion Canvas and Revideo are alive but slower. Revideo moved to midrender/revideo. MoviePy (MIT) remains the Python option. editly is stale. Captacity is small and stale.

### Cited Findings
- **heygen-com/hyperframes**: 103,336 stars (as reported by API; unusually high for its age, but that is the API value), Apache-2.0, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/heygen-com/hyperframes)
  - "Write HTML, render MP4." Headless Chrome (Puppeteer) seeks each frame and FFmpeg encodes. Needs Node.js 22.19+ and FFmpeg.
  - Studio app for Windows/macOS/Linux.
  - Claude Code install: `npx skills add heygen-com/hyperframes`, or `claude plugin marketplace add heygen-com/hyperframes` then `claude plugin install hyperframes@hyperframes`, then `/hyperframes` — [README](https://github.com/heygen-com/hyperframes)
- **remotion-dev/remotion**: ~79.5k stars. "Remotion has a special license and requires obtaining a company license in some cases." The repo has `.agents/skills` and `.claude` folders — [repo](https://github.com/remotion-dev/remotion)
- **remotion-dev/skills** (official Remotion agent skills): 9,362 stars, no license reported, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/remotion-dev/skills)
  - Install with `npx remotion skills add`, `npx skills add remotion-dev/skills`, `gh skill install remotion-dev/skills`, or `npx create-video@latest --skills`.
  - Slash commands include `/remotion-best-practices`, `/remotion-create`, `/remotion-markup`, and `/remotion-license` (v4.0.540+).
  - There is also a Remotion MCP server — [Remotion docs](https://www.remotion.dev/docs/ai/skills)
- **motion-canvas/motion-canvas**: 21,016 stars, MIT, pushed 2026-07-02 — [GitHub API](https://api.github.com/repos/motion-canvas/motion-canvas)
- **redotvideo/revideo** now redirects to **midrender/revideo**: 4,277 stars, MIT, pushed 2026-07-15 — [GitHub API](https://api.github.com/repos/redotvideo/revideo)
- **Zulko/moviepy**: 15,314 stars, MIT, pushed 2026-08-26 — [GitHub API](https://api.github.com/repos/Zulko/moviepy)
- **mifi/editly**: 5,677 stars, MIT, last push 2025-05-12 (slowing) — [GitHub API](https://api.github.com/repos/mifi/editly)
- **unconv/captacity** (auto captions for Shorts): 141 stars, MIT, last push 2024-06-07 (stale) — [GitHub API](https://api.github.com/repos/unconv/captacity)

### Inferences
- For animated word-by-word captions, the most maintainable route is to generate an ASS subtitle file from word timestamps and burn it with ffmpeg (`subtitles`/`ass` filter). Use HyperFrames or Remotion only when designed motion graphics are needed.
- Remotion license threshold: from training knowledge, it is free for individuals and companies of up to 3 people. Not verified this session; the `/remotion-license` skill or remotion.dev/license is the authoritative source.

### Gaps
- GPU acceleration for HyperFrames/Remotion rendering on Windows was not documented on the pages fetched. Both are CPU/Chrome-bound for frame capture, with NVENC possible only at the encode step (inferred).
- No dedicated, maintained OSS "captions renderer" repo was verified.

## Claude Code / agent ecosystem (skills, marketplaces, MCP servers)

### Takeaway
Everything listed here was verified to exist via the GitHub API.
- **Official:** anthropics/skills and anthropics/claude-plugins-official.
- **Curated lists:** ComposioHQ/awesome-claude-skills, travisvn/awesome-claude-skills, hesreallyhim/awesome-claude-code.
- **Video skills:** HyperFrames, Remotion skills, heygen-com/skills, kajisho5/ffmpeg-skill.
- **NLE MCP servers:**
  - samuelgursky/davinci-resolve-mcp (4.8k stars, very active). Full power needs Resolve **Studio**.
  - Premiere Pro MCPs (hetpatel-11, leancoderkavy).
  - After Effects MCP (Dakkshin).
- **CapCut automation:** VectCutAPI (formerly CapCutAPI).
- **FFmpeg MCP servers:** mostly small. Kinocut (formerly mcp-video) is the most active.

### Cited Findings
- **anthropics/skills**: 207,979 stars, no license field (per-skill licenses), pushed 2026-12-04. "Public repository for Agent Skills" — [GitHub API](https://api.github.com/repos/anthropics/skills)
- **anthropics/claude-plugins-official**: 49,862 stars, Apache-2.0, pushed 2026-12-13. "Official, Anthropic-managed directory of high quality Claude Code Plugins" — [GitHub API](https://api.github.com/repos/anthropics/claude-plugins-official)
- **ComposioHQ/awesome-claude-skills**: 81,631 stars, pushed 2026-09-18 — [GitHub API](https://api.github.com/repos/ComposioHQ/awesome-claude-skills)
- **travisvn/awesome-claude-skills**: 16,103 stars, pushed 2026-04-28 — [GitHub API](https://api.github.com/repos/travisvn/awesome-claude-skills)
- **hesreallyhim/awesome-claude-code**: 60,016 stars, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/hesreallyhim/awesome-claude-code)
- **heygen-com/skills**: 604 stars, MIT, pushed 2026-12-08. HeyGen avatar/video-agent skills (requires HeyGen API) — [GitHub API](https://api.github.com/repos/heygen-com/skills)
- **kajisho5/ffmpeg-skill**: 16,660 stars, MIT, pushed 2026-12-12. "Local video editor for coding agents: 41 FFmpeg tools with a machine-readable contract and an MCP server" — [GitHub API](https://api.github.com/repos/kajisho5/ffmpeg-skill)
  - Installs via `npx ffmpeg-skill` into `~/.claude/skills/ffmpeg-skill`.
  - Python stdlib only, includes a `doctor` check — [README](https://raw.githubusercontent.com/kajisho5/ffmpeg-skill/HEAD/README.md)
- Other community FFmpeg skills listed in skill directories (not individually verified): erichowens/some_claude_skills video-processing-editing, sundial-org/awesome-openclaw-skills ffmpeg-video-editor, affaan-m/everything-claude-code video-editing — [skills.sh](https://skills.sh/erichowens/some_claude_skills/video-processing-editing), [claudemarketplaces](https://claudemarketplaces.com/skills/sundial-org/awesome-openclaw-skills/ffmpeg-video-editor)
- **samuelgursky/davinci-resolve-mcp**: 4,769 stars, MIT, pushed 2026-12-14 — [GitHub API](https://api.github.com/repos/samuelgursky/davinci-resolve-mcp)
  - Tools: 37 compound tools (137 actions), or 390 granular tools with `--full`, plus an 18-tool offline server for .drp/.drt files.
  - **Studio vs free:** Studio is needed for external scripting. On free, an "in-app bridge" via the Workspace▸Scripts menu is "supported-until-it-is-not"; Python scripting appears to move to Studio in 21.1.
  - Windows is supported (confirmed by user reports on Win 11).
  - Setup: `npx davinci-resolve-mcp setup`, which configures Claude Code.
  - Version support: Resolve 18.5+. Tested on Studio 19.1.3/20.3.2/21.0.2.
  - Features: timeline, markers, render, color, Fairlight — [README](https://github.com/samuelgursky/davinci-resolve-mcp)
- **Tooflex/davinci-resolve-mcp**: 22 stars, no license, pushed 2026-07-25 (minor alternative) — [GitHub API](https://api.github.com/repos/Tooflex/davinci-resolve-mcp)
- **hetpatel-11/Adobe_Premiere_Pro_MCP**: 1,049 stars, MIT, pushed 2026-11-28 — [GitHub API](https://api.github.com/repos/hetpatel-11/Adobe_Premiere_Pro_MCP)
- **leancoderkavy/premiere-pro-mcp**: 657 stars, MIT, pushed 2026-12-13. Independent, local-first — [GitHub API](https://api.github.com/repos/leancoderkavy/premiere-pro-mcp)
- Other Premiere MCPs (not stat-checked): antipaster/Adobe-Premiere-Pro-MCP (CEP panel + ExtendScript, 170+ tools), morim3/mcp_adobe_premiere (UXP) — [antipaster](https://github.com/antipaster/Adobe-Premiere-Pro-MCP), [morim3](https://github.com/morim3/mcp_adobe_premiere)
- **Dakkshin/after-effects-mcp**: 1,020 stars, MIT, pushed 2026-04-01. Compositions, text, shapes, solids, properties — [GitHub API](https://api.github.com/repos/Dakkshin/after-effects-mcp). Aodaruma/adobe-mcp-rs is a Rust alternative — [repo](https://github.com/Aodaruma/adobe-mcp-rs)
- **KyaniteLabs/kinocut** (formerly kyanitelabs/mcp-video, redirected): 308 stars, Apache-2.0, pushed 2026-12-13. "Guardrailed video editing MCP server for AI agents. FFmpeg, Hyperframes, repurposing tools" — [GitHub API](https://api.github.com/repos/kyanitelabs/mcp-video)
- **video-creator/ffmpeg-mcp**: 159 stars, MIT, pushed 2026-05-20 — [GitHub API](https://api.github.com/repos/video-creator/ffmpeg-mcp)
- **misbahsy/video-audio-mcp**: 91 stars, MIT, last push 2025-05-24 (stale) — [GitHub API](https://api.github.com/repos/misbahsy/video-audio-mcp)
- **Kush36Agrawal/Video_Editor_MCP**: 54 stars, no license, last push 2025-01-04 (abandoned) — [GitHub API](https://api.github.com/repos/Kush36Agrawal/Video_Editor_MCP)
- **sun-guannan/CapCutAPI** now redirects to **sun-guannan/VectCutAPI**: 2,429 stars, Apache-2.0, pushed 2026-12-10. "Open Cut API" (CapCut/Jianying draft automation) — [GitHub API](https://api.github.com/repos/sun-guannan/CapCutAPI)

### Inferences
- Since Claude Code can run ffmpeg directly through Bash, generic FFmpeg MCP servers add little. Skills with tested ffmpeg recipes (such as kajisho5/ffmpeg-skill) are the more useful pattern. MCP servers matter mainly for GUI apps (Resolve, Premiere, AE) that have no CLI.
- For a Windows editor, the Resolve MCP is the strongest NLE bridge but effectively requires Resolve Studio (paid) for dependable scripting.

### Gaps
- No open-source Descript automation or MCP was found or verified.
- Star counts for some skills repos (e.g., kajisho5/ffmpeg-skill at 16.6k) are unusually high relative to visibility. They are reported as the API gave them; possible star inflation was not investigated.

## NLE automation and interchange (OTIO / FCPXML / EDL, Resolve API)

### Takeaway
OpenTimelineIO (Apache-2.0, Academy Software Foundation) is the standard interchange library. Since v0.16, all non-native adapters (FCPXML, CMX3600 EDL, etc.) live in separate repos and ship together in the `OpenTimelineIO-Plugins` PyPI package. An AI rough cut can be emitted as OTIO, then FCPXML/EDL for Resolve/Premiere/FCP, or pushed live via the Resolve scripting API/MCP.

### Cited Findings
- **AcademySoftwareFoundation/OpenTimelineIO**: ~2.2k stars, Apache-2.0, 897 commits on main.
  - Supports "Final Cut Pro XML" and "CMX 3600 EDL".
  - "All adapters except the native .otio, .otioz and .otiod have been relocated to separate repositories", with the full set in the `OpenTimelineIO-Plugins` PyPI package after v0.16 — [repo](https://github.com/AcademySoftwareFoundation/OpenTimelineIO)
- DaVinci Resolve MCP offers "conform, and interchange import/export" and writes analysis results back to Media Pool markers — [davinci-resolve-mcp README](https://github.com/samuelgursky/davinci-resolve-mcp)
- Blackmagic gates external scripting to Resolve Studio; free 21.0.x is reachable only via an in-app bridge — [davinci-resolve-mcp README](https://github.com/samuelgursky/davinci-resolve-mcp)

### Inferences
- Simplest robust path: Claude writes an EDL (CMX3600) or FCPXML via OTIO and the human imports it into Resolve (free edition imports EDL/FCPXML/XML without scripting). Live scripting is optional and Studio-dependent.
- auto-editor's built-in timeline exports (training knowledge, unverified here) could cover silence-cut rough cuts without custom OTIO code.

### Gaps
- OTIO latest release version/date and individual adapter repo activity were not retrieved (rate limit / page lacked release info).
- Whether Premiere imports OTIO-generated FCP7 XML cleanly was not verified.
