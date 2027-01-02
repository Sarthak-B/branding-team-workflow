# Creator Studio

Creator Studio — the team's content automation dashboard: reel covers, B-roll, scripts, captions and video compression, powered by GitHub Actions.

| Generator | Workflow | What it does |
|---|---|---|
| Thumbnails | `.github/workflows/thumbnail.yml` | Pinterest references + SB reference (from one Drive project) → 4 reel covers (9:16): money, hype, curiosity and authority angles |
| B-roll | `.github/workflows/broll.yml` | Script → timed shot list with AI prompts / stock search terms |
| Script | `.github/workflows/script.yml` | Topic → hook-first script in the team's tone |

## Simplified (rebuilding one feature at a time)

The dashboard was reset to the basics so features can come back one by one. What you see now:

- **B-roll Lab:** context + reel script + visual style + speaking pace → **Build shot list**. Each shot card shows its time, shot type, the script line and an AI prompt with a copy button; the list has **Copy all** and **CSV**.
- **Settings:** Start the runner, the passcode, where runs happen (Studio device / This computer), setting up this computer, the passcode, and **Share this laptop** / **Team Studio device**.
- **Admin:** GitHub connection, the dashboard passcode, the secret word.

Taken off the dashboard: **Cloud run** (Thumbnails, B-roll and Script on GitHub Actions with Groq; a browser that was on Cloud moves to This computer, or to the Studio device if it has no runner; the Runs page's *Cloud runs* list is gone too; the Compressor, caption video export and Captions' Drive fetching still use the cloud behind the scenes); B-roll **Edit a video** (HyperFrames / HeyGen), Pixabay asset picks and the **Stock library**, the credits meter on B-roll; Settings → **AI accounts**, **Skills**, the AI / Model / Effort fields, *Connect manually*, the tour replay and cursor-trail switch; Admin → **Public compressor**, **Pixabay**, **HeyGen**, **Google Drive**, **Access requests**, **AI limits & budget**. What was already saved keeps working underneath (connected AI accounts, the team Drive, the public compressor), and the older sections below describe features that are now off the dashboard. Every removed part is in the git history and can be brought back.

## Dashboard

Open the dashboard and pick **Cloud run** (needs the access key — admin settings or a team code) or **Local run** (Settings → Local run → Set up this computer). There is no demo mode; every run is real.

To trigger the real workflows, click **Connections & settings**, turn on **Live mode** and enter:

- Owner: `Sarthak-B`
- Repository: `branding-team-workflow`
- Branch: `main`
- A fine-grained personal access token scoped to **only this repo** with **Actions: Read and write**. It is stored only in your browser. Never commit it or share it.

## Projects — one reel, five connected steps

Every reel is a **project** that moves through **Script → Shoot → Captions → B-roll → Thumbnail**. A bar at the top of
Script Studio, Captions, B-roll Lab and Thumbnails shows the active project, its five steps and what to do next.

- **Script** is saved to the project and named after the topic.
- **Shoot** happens on the phone; mark it done, then add the video in Captions (Drive link or upload).
- **Captions** gets the script as context for Claude. When the video is transcribed it joins its project by itself.
- **B-roll Lab** opens with the project's video, transcript, word timings and script already loaded. The script is sent
  with every edit; the prompt, context and links you add are kept per project.
- **Edit types** in B-roll Lab:
  - **Make Reel**: a creator's own content. Pick the content type (educational, story, listicle, tutorial, news, vlog).
  - **Edit Ad**: the SB Sir ad structure (Hook → Problem → Solution → Proof → Offer + CTA). It adds a
    Saurabh Bhatnagar name call-out. Set the offer, goal, target length and CTA.
  - **Event Edit**: a promo for a webinar, workshop, summit, launch or meetup. Fill in the event name, type, date and
    time, where, and how to register.

  Each type has its own guide in `skills/viral-video-editor/references/` (`reel-edit.md`, `ad-edit.md`,
  `event-edit.md`), which Claude follows before the style guide. Edit types need runner 1.16 or later; restart a
  runner once and it updates itself.
- **Rendering:** B-roll Lab renders on **HeyGen cloud** by default, which uses HeyGen / HyperFrames credits per render
  minute; **Free (local)** is still one tap away.
  - **The key:** the HeyGen API key goes in Admin → GitHub & cloud → **Cloud rendering (HeyGen)**. It's hidden, kept
    inside the encrypted access file like the Pixabay key, and each laptop's own dashboard hands it to its runner over
    localhost (`/heygen/key` → `~/.creator-studio/heygen.key`). It never goes through the team channel or into a job.
  - **Showing or copying keys:** both key fields have **Show** and **Copy** for the admin, and they hide again when
    Admin closes.
  - **Runner version:** this needs runner 1.17.
- Script Studio's visual notes never name the speaker. They say "the speaker" or "face-cam".
- **Assets** are pulled automatically once B-roll Lab has a project's video. For every moment of the video (from the
  word timings and the script's visual notes), plus one search from your prompt, it finds stock clips and images, and it
  lists your reference links. The best two per moment start ticked; tick or untick anything, change a moment's search
  and press ↻, then **Edit the video** uses only the ticked assets and links.
- **Thumbnails** gets the script's hook as the reel idea and remembers the project's folder.

Press **New project** to start another reel while the first is still running. Every run stays tied to the project that
started it, and its result lands there even if you're looking at a different one (cover runs are one at a time).
Projects are listed on Home under **Your reels**. The Compressor stays separate.

## Run modes

Switch in the dashboard's top bar (or Settings):

| Mode | Where it runs | AI | Needs |
|---|---|---|---|
| **Studio device** | The team's office Mac | that Mac's Claude Code / Codex | the passcode on this device; the office Mac shared as the Studio device |
| **This computer** (Local run) | Your Mac | Claude Code (`claude -p`, model: Opus / Sonnet / Haiku, picked in the dashboard) or Codex (`codex exec`), on the plans you're signed in with | the local runner running + its pairing token in Settings |

### Local run setup (once)
Easiest: dashboard → **Settings → Local run → Set up this computer**. Pick macOS or Windows, copy the one command and paste it:
- **macOS** — into Terminal (`curl … install.sh | bash …`).
- **Windows** — into Command Prompt or PowerShell (`powershell … install.ps1 …`). `bash` doesn't exist on Windows, so the Mac command won't work there.

The installer downloads the project to `~/Creator Studio`, installs Python packages and Chromium, saves the pairing token and starts the runner; the dashboard shows each step and pairs itself. Afterwards start the runner with `local-runner/start-mac.command` (Mac) or `local-runner/start-windows.bat` (Windows).

You also need at least one AI CLI signed in: `npm i -g @anthropic-ai/claude-code` then run `claude` once, and/or `npm i -g @openai/codex` (on a Mac, if it says EACCES: `sudo npm i -g @openai/codex`) then `codex`. Use Chrome; if it asks to let the page reach devices on your local network, allow it.

Local runs read a **project folder on your Mac** (with `Pinterest Research` and `SB Reference` inside; Google Drive for desktop folders work too) and save results to `<project>/Output/<date time> - <idea>/`. The thumbnails also show up in the dashboard. Drive links work in local runs too if you save the Drive OAuth JSON as `~/.creator-studio/gdrive.json`.

The runner listens only on `127.0.0.1`, runs one job at a time, and refuses any request without the pairing token, so other websites can't use it.

## Setting up a laptop (Mac or Windows)

Dashboard → Settings → Local run → **Start setup**, then paste the command it shows into Terminal (Mac) or Command Prompt (Windows). No admin password needed. It installs everything:

- **uv** with Python 3.12 and every Python package (no system Python needed)
- the renderer browser (Chromium) and the person-cutout model
- **Claude Code** (official installer), plus **Google Chrome** for B-roll if it's missing
- the pairing with the dashboard

Then the runner works as a **background service** (Mac: LaunchAgent, Windows: hidden task at sign-in): it starts with the computer, restarts itself if it stops, keeps the laptop awake while a job runs (and on the charger), and updates itself from GitHub when idle. The Terminal window can be closed. If Claude Code isn't signed in, a window opens for a one-time sign-in.

Restart it any time with `start-mac.command` / `start-windows.bat` in the "Creator Studio" folder. Logs: `~/.creator-studio/runner.log`.
`start-windows.bat` checks the PC is set up, unblocks the downloaded scripts, restarts the runner and opens the dashboard when it answers. If it can't start, it says why (not set up, port taken, last log lines) instead of closing.

### Start the runner from the dashboard

Settings opens with a big **Start the runner** card that shows whether this computer's runner is on.
- **Start the runner** opens a `creatorstudio://start` link. The computer starts its runner quietly (`local-runner/wake.sh`, or `wake.ps1` on Windows), and the card turns green once it answers.
- When the runner is already on, the card offers **Restart runner** instead.
- The first time, the browser asks to open **Creator Studio Runner**: tick **Always allow**.
- The link registers itself on every runner update:
  - Mac: a hidden helper app in `~/Applications`;
  - Windows: a current-user registry entry;
  - Linux: an xdg handler.

  Computers set up earlier get it the next time their runner starts. If the button does nothing, double-click `start-mac.command` / `start-windows.bat` once.

## Studio device (the office Mac runs everyone's jobs)

Settings has three run modes: **Cloud**, **Studio device** and **This computer**. With **Studio device**, Thumbnails, B-roll and Script Studio go to the team's Studio device (the office Mac) and run there with its Claude Code / Codex / Antigravity. The **Compressor always runs in the cloud**, whatever the mode.

1. **On the office Mac, once:** run setup (Settings → This computer), then turn on **Share this laptop with the team**, name it (e.g. "Office Mac") and turn on **Team Studio device**. Keep it on, awake and plugged in. Only one device holds the role; turning it on somewhere else moves it there.
2. **On phones, tablets and other computers:** Settings → **Studio device** → Save. A device without its own runner switches to Studio device by itself after the access code is entered.

What teammates see, live: the device's status (online / running Script Studio for iPhone / offline) in Settings and on every tool page, their place in line ("yours is next", "2 more ahead"), the Mac's log lines under the working card, and the finished script, covers or clips. Jobs run one at a time in the order they were sent. If the Mac is offline, the job waits in its queue for up to 3 hours and starts when it comes back; if the Mac goes offline mid-run, the phone shows an error after 90 s. Settings → Studio device can also send runs to "Any free laptop" or a specific shared laptop instead.

### Studio laptops (any shared laptop)

Phones and computers without the runner can also send jobs to any shared team laptop.

1. On a laptop with Claude Code / Codex / Antigravity (and FFmpeg for compression): start the runner, open Settings → This computer, turn on **Share this laptop with the team** and give it a name.
2. On a phone: Settings → **Studio device** → pick "Any free laptop" or a specific one.

Under the hood: laptops say hello on the team's private live channel every 40 s. A run request goes out as a job message; free laptops claim it and the first claim wins (everyone sees the same order, so a job never runs twice). The winner runs it exactly like a local run and streams progress and small result images back on a one-off channel. Videos never go through the relay — they stay on the laptop and in Drive. Several laptops take jobs in parallel, one job each.

The Compressor always runs on GitHub's cloud machines: long videos are split into parts, each part is compressed on its own machine at the same time, then joined into one file in Drive. Nothing to install on anyone's computer.

**Uploading from your device needs nothing set up** (no runner, no Drive): Compressor → Videos from → **This computer**. The browser sends each video (any size) to this repository's git object store in 40 MB pieces, the cloud run joins and compresses it (any mode, AiSensy included), stores the result the same way, and the dashboard shows a **Download** button that rebuilds the MP4. The pieces are only reachable by their random ids and are never listed. If you also paste a Drive folder under "Save results to", the result is saved there too. The GitHub key needs **Contents: Read and write** for uploads.

### When the connection drops or a computer goes off

- **Uploads** go to the cloud in 16 MB pieces:
  - A dropped connection never fails the job. Each piece is retried until the internet is back, and the card says it's waiting.
  - If the page or computer closes mid-upload, the job shows **Upload paused · nothing lost**. **Continue upload** with the same file sends only the missing pieces, then starts the cloud job. This also applies to caption and export uploads.
- **Laptop / Studio jobs:** if that computer goes offline for about 80 seconds (shut down, asleep, no internet) while compressing Drive videos, the job moves to the cloud automatically and finishes there. Videos that lived only on that laptop can't move, so the card says to run it again.
- **Open to everyone, no code:** the Compressor never asks for the access code or PIN. Browsers without the team key reach GitHub through a small Google Apps Script gateway (`compress-gateway/Code.gs`). The gateway keeps the GitHub key server-side and can only store upload pieces and start, watch and stop compressor runs. Switch it on once: Admin settings → **Public compressor** → follow the 3 steps → paste the Web app URL → **Open the compressor to everyone**. The address is saved to `config/gateway.json`, so every browser picks it up.
- **Every result can be opened by anyone with its link:** each compressed video saved to Drive is shared "anyone with the link · viewer", so whoever ran it can open and download it.
- **Videos from This computer:** with Save to left empty, results go to the team folder → Compressed if one is set, otherwise to **Creator Studio Compressed** in the cloud's Drive. Either way the card also has a Download button. The public compressor, for people outside the team, only gives a Download button.
- **Saving to Drive:** the cloud and the runners retry a dropped Drive upload for up to about 10 minutes, picking up where it stopped. Only then does the result fall back to the Download button, so it's never lost.
- **After it starts:** a cloud job keeps running even if your computer shuts down. Reopen the dashboard to see it.

## Skills (what the AI reads before it works)

**Settings → Skills.** A skill is a folder with a `SKILL.md` of instructions, plus any reference files it points to.
- **B-roll pack** (`skills/broll-pack`, one entry in Settings): a main guide plus everything under it in the backend:
  - six editing styles: retention scenes (17 scene types), premium talking-head (4 principles), square explainer fast cut, podcast clipper, tutorial explainer, and a style trainer with its `analyze_refs.py`;
  - the anti-slop research report and the four full research notes;
  - the square kit's plan format.

  The main guide makes the AI analyse the context, script and captions together, pick the style, apply the craft rules (B-roll honesty, one emphasis per idea, real proof first) and plan shots from that style's scene library. It's on for B-roll, for both Claude and GPT.
- **Built-in skills** ship in `skills/`:
  - **Video director — B-roll from context**, for GPT on B-roll: `skills/saas-video-director`;
  - **Viral video editor**, which B-roll Lab's Video edit always uses.
- **Adding skills:** use **Add a skill** (pick the files), **Add a skill folder** or **Paste one**. Added skills are saved encrypted in `config/skills.json`.
- **Per skill:** turn it on or off, tick the tools that use it (**Used by**: Thumbnails, B-roll, Script, Captions) and the AI that must read it (**Read by**: Claude, GPT).
- **How a run uses them:** every run names the skills that match its tool and its AI. The runner copies those folders next to every AI call of the run and tells Claude / Codex / Antigravity to read each `SKILL.md` first. The run log says "Skills it reads first: …".
- **Delivery:** each dashboard hands the added skills to its own runner over localhost (`POST /ai/skills`). Open the dashboard once on the Studio device after adding skills.

**B-roll context:** the B-roll shot list also gets the **Context for the AI** box, the project's topic and the project's captions. When the captions match the script word for word, every line is timed to when it is really said.

**Model and Effort** dropdowns sit next to every run button, with or without extra AI accounts.
- **Model:** Plan default, Fable 5.2, Opus 5.5, Sonnet 5.5, Haiku 5.5. After **Check models**, each shows **Available** / **Not on plan**.
- **Effort:** Default, Low, Medium, High, Extra high, Max. For Codex, Max becomes Extra high, its deepest level.

## AI accounts (several Claude and GPT logins, picked per run)

**Settings → AI accounts** (just under Start the runner; shown to anyone signed in with the passcode). Connect as many accounts as you like, then pick one per run in **Build with**, just above the run button on Thumbnails, B-roll Lab, Script Studio and Captions. The first account in the list is the default, and **↑** moves an account up. With no accounts connected, runs use each computer's own `claude` / `codex` login, as before.

- **Connect a Claude:**
  1. On the computer signed in to that Claude account, run `claude setup-token`. It prints a token that starts with `sk-ant-oat`.
  2. Run the one-time command the dashboard shows (Mac/Linux or Windows) and paste the token when it asks.
- **Connect GPT:**
  - **ChatGPT login:** run `codex login`, then the one-time command; it sends `~/.codex/auth.json`.
  - **OpenAI API key:** paste the `sk-…` key.
  - Give the studio its own ChatGPT login: Codex renews it, and a copy used in two places can sign the other out.
- **Paste a token** does the same without a terminal.
- **How the token travels:** the command locks the token with a one-time AES key that only the open admin page knows. It then sends it in pieces through the relay, with caching off. The relay only ever sees ciphertext. Each code works once, for 15 minutes.
- **Where it's kept:** accounts are saved in `config/ai.json`, encrypted with the team key, the same way as the run log. Each dashboard hands them to its own runner over localhost (`POST /ai/accounts` with the pairing token). The runner keeps them in `~/.creator-studio/ai_accounts.json` (owner-only) and gives each run that account's login:
  - Claude: `CLAUDE_CODE_OAUTH_TOKEN`, or `ANTHROPIC_API_KEY` for an API key;
  - GPT: a private `CODEX_HOME` for a ChatGPT login, or `OPENAI_API_KEY` / `CODEX_API_KEY`.
- **Studio device:** open the dashboard on the office Mac once after connecting, so its runner gets the accounts.
- **Check models:** makes one tiny call per model with that account and shows ✓ or ✗ for each (for example, Fable isn't on every plan).
- **AI usage:**
  - tokens today and this month;
  - cost this month (the API-equivalent value, since plans aren't billed per call);
  - tokens per finished run;
  - tokens per day for the last 14 days;
  - per-account lines.

  The numbers come from every run record the dashboard sees: yours, plus the team's from the shared run log.
- **Limits & budget (admin only):** in Admin settings → **Team access → AI limits & budget**, set runs per day, tokens per day and a monthly $ budget. Settings only shows what is left. When one is used up, new AI runs stop for the whole team until midnight, or the 1st of the month for the budget.

## Clipping Studio (one long video → ready-to-post Reels)

1. Open **Clipping Studio** and drop in a webinar, podcast or call (MP4, MOV or WebM, any length).
2. Choose how many best moments you want (1–30), how long each should be, and the language.
3. Choose who does the work: **the AI** (best with Hinglish; writes down every word, picks the moments, writes hooks and
   captions; only the sound is sent) or **this browser** (free and private, nothing is sent). A transcript from Captions, or an
   .srt / .vtt file, skips the listening.
4. Edit each clip live: trim, click words to cut or fix them, captions, framing, hook, call to action. Everything can be undone.
   Each clip arrives already edited: framed on the main speaker with his name tag, and with pauses, fillers, stumbles and weak bits cut. The
   first time, the studio asks which face is his. Switch any of this off under Words, Frame or Text.
5. Approve the ones you like and export. Each is a 1080×1920 MP4; titles, captions and hashtags are saved next to them in `posts.csv`.

Edits are kept in that browser, so you can close the page and pick the same video again later. Saving videos needs Chrome or Edge on a
computer. The code is in `clipping-studio/`; after a change run `npm install && npm run build` there and commit `app.js`.

## Caption Transcriber (speech model + the AI → transcript, SRT, TXT, VTT)

Dashboard → **Captions**. Paste Google Drive links (one video per line) or upload from any device, choose **Hinglish** or **English** and **Subtitles** or **Reel captions**, optionally tell Claude what the video is about, and press **Transcribe**. It runs on the **Studio device** (office Mac) — or on this computer if its own runner has the speech model — as a runner job (`agent/transcribe.py`):

1. **Get the file** — uploads come as git blob pieces (no Drive needed); Drive links use that computer's Drive connection. FFmpeg makes a small MP3 of the speech.
2. **Transcribe** — a free Whisper model (`faster-whisper`, model `large-v3-turbo`, override with `STUDIO_ASR_MODEL`) runs offline on that computer; the first run downloads about 1.6 GB. This is the only way captions are transcribed.
3. **Claude checks** — Claude fixes misheard and misspelled words, names and product terms using the dashboard context, and writes it in Hinglish (Hindi in English letters) or English. It works line by line, so every caption keeps the speech model's timing; any batch it can't return cleanly keeps the heard words.
4. **Claude verifies** (on by default; the **Claude verifies before showing the captions** box under *Transcript in*) — a last pass over every line against the option chosen. Claude fixes or translates only the lines that break it: Hindi still in Hindi letters, an English word spelled the Hindi way, Hindi left untranslated in an English transcript, a misheard word, a misspelled name. In Auto and Hinglish a line in English letters can't be rewritten wholesale. The speech model first checks every ~30 seconds by ear: a stretch that sounds Hindi but came out in English is listened to again as Hindi before Claude writes it in English letters. The result card says **Verified by Claude**, with how many lines were fixed and how many parts were re-heard.
5. **Captions** — Subtitles (up to two 42-character lines) or Reel captions (2–4 words), returned to the dashboard with the full transcript, the list of fixes, and **Copy / SRT / TXT / VTT**.

Any line still in Devanagari after the check goes back to Claude once more, so the files are English or Hinglish only. The computer needs runner 1.11+ (it updates itself), the AI picked for the run, and FFmpeg. The dashboard says which of these is missing.

### Fast Drive (this computer's runner)

When the dashboard has a runner with Google Drive connected, Drive links never wait for a cloud machine: the runner lists a folder in about a second (`/drive/list`), serves the thumbnails (`/drive/thumb`, so private files work) and streams videos with seeking (`/drive/stream`) for the caption editor's preview. Caption jobs pull only the sound straight from Drive into FFmpeg instead of downloading the whole video first (falls back to a full download if streaming fails). Without a runner (phones), the cloud reads the folder as before; its Python libraries are now cached between runs.

**Transcript language — hard rule: word for word.** Every option writes the speaker's exact words. Nothing is grammar-corrected, reworded or summarised, and there is no punctuation.
- **Auto:** detects the language and writes what is said. English stays English, Hindi is written in English letters, and nothing is corrected.
- **Hinglish:** the same, but Claude also fixes clearly misheard words and the spelling of names and brand terms.
- **English:** English words stay exactly as spoken; only the Hindi parts are translated into plain English, word for word.
- A guard keeps the original line whenever Claude tries to reword one (in Auto, any change at all).
- Needs runner 1.11.

### Caption editor

Every finished transcript has **Edit captions**: an editor with a font library (Coolvetica, Satoshi Bold / Black, The Bold Font, Komika Axis, Clash Display, Cabinet Grotesk, General Sans, Montserrat, Poppins, Bebas Neue, Anton, Inter), size, colours (text, spoken-word highlight, emphasis, outline), shadow, background box, position, ALL CAPS, animation (highlight as spoken / pop / none) and words per caption. Each block's start and end can be typed or nudged ±0.1 s; blocks can be joined or deleted; each word can be edited, coloured, emphasised, split onto a new line or have its style copied. Undo / redo, a live preview over the video (uploads play straight away; add the file for Drive videos) and autosave. Downloads: SRT, VTT, TXT and **ASS** (keeps the font, colours, highlight and position — the font must be installed where the ASS is played or burnt in). House rule: captions and transcripts never contain punctuation (digit separators like 8:30 stay). Fonts load from Fontshare, Google Fonts and CDNFonts — Coolvetica, The Bold Font and Komika Axis are free for personal use only; check their licences before commercial use.

The left panel has two tabs. **Style & templates** has collapsible sections, each with a reset button:
- **Text:** font, size, colour (picker, hex and swatch), letter spacing, line height, max width, ALL CAPS.
- **Position & layout:** horizontal / vertical position and words per caption.
- **Highlight & animation:** fill as spoken, current word, pop, bounce, fade in, slide up or none; the active word can change colour or get a box behind it; emphasis colour; transition speed.
- **Outline:** colour and width.
- **Shadow:** colour, opacity, blur and X / Y offset.
- **Background:** colour and opacity, corner radius linked or per corner, width / height padding, drop shadow, outline.

Sliders and pickers update the preview live, without redrawing the panel, so nothing jumps or resets. Every change can be undone.

**Templates** live in the editor. Style the captions, then type a name and press **Save as template**. Click a template on any later edit to put that look on all its captions. Your templates can be renamed (✎), deleted (✕), and updated with **Update "name"** after you tweak them. Five built-in looks are included. A template stores the look, not the words per caption, and lives in this browser. Transcription itself never applies a template.

**Play with captions.** Every finished transcript has a **▶ Play with captions** button. It opens the video and its captions side by side:
- The captions are drawn on the video with their real look and animation.
- The caption list follows along, lighting up each word as it is spoken, so you can check the timing before editing.
- Click any word to jump to it; Space plays and pauses, and ← / → skip 5 s.
- **Edit captions** opens the editor at the same moment.
- Uploads play straight away. Drive videos stream through the runner; otherwise add the file.

**Layout & timing** (in the editor's Style tab):
- **Single line**, **Double line** or **Single word**, plus **max characters** per line. These regroup the captions from the spoken words; Undo brings your blocks back.
- **Min duration** and **gap between captions** (in frames, at 30 fps).

**Alignment:**
- One-press **Left / Centre / Right** and **Top / Middle / Bottom**, ▲▼◀▶ nudges and **Centre both**.
- Exports use the matching ASS alignment.

**Extra bold:** stacks more weight on any font. In ASS it widens the outline.

**Word menu:**
- **↑ Previous line:** this word and the ones before it join the previous caption.
- **↓ Into next caption:** this word and the ones after it move down.
- **⤶ Line break here:** two lines inside one caption. SRT, VTT and ASS keep the line breaks.

**Animations.** Fill as spoken, Current word, Pop, Bounce, Fade in, Slide up, Zoom in, Soft focus, Typewriter, and **None**.
- None is truly static: no fade, zoom, movement or highlight.
- Every frame is computed from the time, so the preview, a seek and the exported video look identical.
- New ready-made looks: **Yellow box** (uppercase, the spoken word on a yellow box with black text), **Clean motion**, **Creator soft**, **Anchor bold** and **Plain · no animation**.

**Edit on the video and the timeline.**
- **Captions move as whole sentences.** Click a caption on the video to select it, then drag it. Positions move in steps of 4 video pixels and lock onto the centre lines.
- **Timeline under the player.**
  - Click, Shift-click, or drag a box over blocks to select them. Ctrl / Cmd + A selects all, and Delete removes the selection (Undo brings it back).
  - Drag blocks left or right to retime them, or drag an edge to trim. Times always land on whole frames (30 fps), and blocks snap to the playhead and neighbouring captions.
  - Zoom and Fit are in the timeline toolbar.
- **Position X / Y** in video pixels, like Premiere: type exact numbers, or use **Copy**, then **Paste** onto other selected captions. **Centre** and the reset button are next to them.
- Double-click a word on the video to type over it.
- **Spacing**: letter, word and line spacing.
- Captions appear directly, with no whole-caption zoom or fade.

**🎬 Export video** (editor bar) burns the captions, with their exact look and animation, into the original video:
- A cloud machine (`caption-export.yml` → `agent/caption_export.py`) draws every caption frame with the dashboard's own caption code in headless Chromium. Identical frames are drawn once.
- FFmpeg lays the frames over the video. The video is never compressed:
  - **Original** (default): encodes at the source's own bitrate or more, in the source's codec family. H.264 stays H.264; iPhone HEVC keeps 10-bit and HDR colour. Original resolution and sound.
  - **Maximum**: 1.6× the source bitrate.
  - **ProRes 422 HQ**: a 10-bit `.mov` editing master with uncompressed sound.
- **Frame rate**: keep the original, or 24 / 25 / 30 / 50 / 60 fps. The captions are drawn at that rate, and the bitrate grows with it.
- The video used is the original from Drive, or the file you added. It's never the small preview copy.
- The result goes to the "Save to" folder, or to the team Drive folder → **Captioned**. Without Drive, it waits behind a **Download** button.
- Progress shows live, and the export keeps running if you close the editor.

## Hosting (auto-updates from GitHub)

Paste the full contents of `embed.html` into the hosting page's custom HTML/code element **once**.
On every page load it fetches the latest `index.html` from `main` and runs it in an isolated frame, so:

- Push to GitHub → the hosted page shows the new version on the next refresh. No re-pasting.
- Workflow (backend) changes in `.github/workflows/` take effect on the next run. The page doesn't need updating.
- Quick temporary UI test: paste the full `index.html` into the element instead of the loader, then switch back to the loader once the change is pushed to GitHub.

The loader uses the GitHub API (newest commit, about 60 page loads per hour per network) and falls back to raw.githubusercontent.com (can lag about 5 minutes behind).

## Drive project structure (thumbnail generator)

```
📁 <Project folder>          ← paste this link in the dashboard
 ├── 📁 Pinterest Research   ← reference thumbnails saved from Pinterest
 ├── 📁 SB Reference         ← SB photos + brand kit (logo, fonts, colors)
 └── 📁 Output               ← created by the agent; generated PNGs land here
```

Share the parent Drive folder with the service account email (Viewer for the inputs, Editor for Output).

## Stack (free for testing)

- **GitHub Actions**: runs every job (unlimited standard-runner minutes on a public repo)
- **Groq API**: vision (reference analysis, pose matching) and text (headlines, scripts, shot lists)
- **Google Drive API** (service account): reads the inputs and writes the outputs
- **rembg**: SB background removal
- **Playwright**: renders the HTML thumbnail to a 1280×720 PNG and runs a small-size readability check

## Secrets (Settings → Secrets and variables → Actions)

| Name | Required | Used for |
|---|---|---|
| `GROQ_API_KEY` | yes (works without it, but much worse) | Reading reference layouts, matching SB poses and writing headlines |
| `GDRIVE_OAUTH_JSON` **or** `GDRIVE_SA_JSON` | yes, one of them | Reading the Drive project and uploading results |

Optional **variables** (same page, *Variables* tab): `GROQ_VISION_MODEL` / `GROQ_TEXT_MODEL` (default `qwen/qwen3.8-27b`).

## Drive access

Google does not let service accounts upload into a normal *My Drive* folder. Pick one option:

**Option A: OAuth refresh token (works with any My Drive folder)**
1. Google Cloud Console → create a project → enable **Google Drive API**.
2. *OAuth consent screen*: user type **Internal** if you're on Google Workspace, otherwise External and **Publish app** (in *Testing* mode the token expires after 7 days).
3. *Credentials* → Create OAuth client ID → **Web application** → authorised redirect URI `https://developers.google.com/oauthplayground`.
4. Open https://developers.google.com/oauthplayground → ⚙ → *Use your own OAuth credentials* → paste the client ID/secret.
5. Step 1: scope `https://www.googleapis.com/auth/drive` → Authorize → sign in with the Google account that owns the Drive project → Step 2: *Exchange authorization code for tokens*.
6. Save this as the `GDRIVE_OAUTH_JSON` secret:
   ```json
   {"client_id": "…", "client_secret": "…", "refresh_token": "…"}
   ```

**Option B: service account (only if the project lives in a Shared Drive)**
1. Google Cloud Console → enable Google Drive API → *Service accounts* → create one → *Keys* → add JSON key.
2. Add the service-account email to the Shared Drive as **Content manager**.
3. Save the whole key file as the `GDRIVE_SA_JSON` secret.

## How the thumbnail agent works

1. Reads the Drive project: `Pinterest Research` (up to 9 references) and `SB Reference` (up to 12 SB photos; files with `logo` in the name = logo; `.ttf/.otf/.woff2` = brand font; `colors.json` with a `highlight` hex = brand highlight colour).
2. Groq vision ranks the references for the video idea and picks the best ones (one per variant).
3. For each chosen reference: rembg measures exactly where the person stands, Groq reads the headline box, font style, colours, outline and any arrows/circles/badges.
4. Groq describes the SB photos and picks the one whose pose/expression matches each reference person.
5. rembg cuts SB out; Groq writes the headlines (or uses yours).
6. The layout is rebuilt as HTML (SB placed where the reference person was, headline fitted into the reference text box, brand logo in the free corner) and Playwright renders a 1280×720 PNG, plus a readability check at YouTube's 168px list size.
7. Results go to `Output/<date time> - <idea>/` in the Drive project: `1 Money.png`, `2 Hype.png`, `3 Curiosity.png`, `4 Authority.png` (1080×1920), `Preview - all covers.jpg`, `summary.json`.

The reference image itself is never copied into the result. Only its layout and colour mood are used.

Local test without Drive: `python -m agent.thumbnail --local ./my-project --idea "…" --variants 2 --out ./out`

## Status

- [x] Dashboard (demo + live dispatch)
- [x] Workflow scaffolds that accept the dashboard inputs
- [x] Thumbnail pipeline (Drive → Groq vision → rembg → HTML compose → Playwright → Drive)
- [ ] B-roll pipeline (Groq)
- [ ] Script pipeline (Groq)

## Security notes

This repo can be public. Keys live only in Actions secrets. Workflows never print Drive links or file contents to the logs, and outputs go to Drive, not to public run artifacts.

### How local runs design covers
On Local run (Claude Code / Codex) the AI is the designer: for each angle it gets the matched Pinterest
reference, SB's cutout + original photo, the logo, brand font and headline, writes the cover as HTML/CSS
copying the reference's layout, then reviews the render next to the reference and fixes it. Automatic
checks (text off the canvas, SB missing or small, headline outside the profile-grid crop, broken images)
feed every review. Effort sets the review rounds: Low 0 · Medium 1 · High 2. The 4 covers run in parallel.
Cloud runs (Groq) still use the built-in template.

### Antigravity (third local AI)
Install the Antigravity CLI on the Mac (`curl -fsSL https://antigravity.google/cli/install.sh | bash`), run `agy` once
and sign in. Restart the runner; Antigravity then appears next to Claude Code and Codex in Run settings, with its
models (from `agy models`) and Low/Medium/High effort. Headless calls use `agy -p … --output-format json`.

### Video edits (Captions → B-roll Lab → HyperFrames)
Captions can send a finished transcript straight into B-roll Lab, and B-roll Lab edits the whole video with the **viral-video-editor** skill (`skills/viral-video-editor/`).
1. **Captions:** transcribe the video and press **Send to B-roll Lab** on the result. This sends the video (the same upload or Drive file), the word timings and the context.
2. **B-roll Lab → Edit a video:** add a **prompt**, more **context** and **links**:
   - pages are read for text, images and colours (`hyperframes capture`);
   - image/video files and Drive links are used as reference B-roll.
3. Pick a style (Auto / Kallaway / Premium) and where to render, then press **Edit the video**.
   - **Free (local):** renders on the machine that runs the job.
   - **HeyGen cloud:** uses HyperFrames credits.
4. The job runs on **this computer**, the **Studio device**, or **the first free Studio laptop**, the same as the other tools. In Cloud mode it goes to the Studio machines. On that machine (`agent/edit.py`):
   - it gets the video, tracks the face and downloads the Pixabay clips;
   - **Claude Code** plans the edit with the skill, and the plan passes `hyperframes check`;
   - **HyperFrames** renders it.
5. A light preview comes back to the dashboard. The full 1080×1920 file goes to the team Drive folder (B-roll) and stays on that machine in `~/Movies/Creator Studio Edits/`, together with the HyperFrames project for fine-tuning in HyperFrames Studio.

**Pixabay inside edits:** the dashboard searches Pixabay for what's said and sends only the clip links, so the key never travels with the job. A runner on the same computer as the dashboard also gets the key over localhost (`POST /pixabay/key`, saved in `~/.creator-studio/pixabay.key`), so it can search more on its own.

**Needs on the machine:**
- Runner **1.15+**, Claude Code, FFmpeg, and **Node.js 22.19+**.
- The Mac/Linux updater installs a portable Node 22 and `hyperframes@0.10.33` on its own the next time the runner starts.
- On Windows: `winget install OpenJS.NodeJS.LTS` once.

**HeyGen cloud renders:** sign in once on that machine with `npx hyperframes auth login`, or set `HEYGEN_API_KEY` for the runner.

### Stock library (Pixabay)
B-roll Lab has a **Stock library** panel that searches the whole Pixabay library: photos, videos, illustrations and vectors. You can filter by type and by shape (9:16, Any, 16:9). Video previews play on hover, and each result has **Download**, **Open** and **Link** buttons.
- Every shot in the shot list has a 🔍 button that searches with that shot's stock keywords. **Find stock for every shot** puts three matches (vertical videos first, then photos) under each shot. This also happens automatically after a run when Source is *Stock* or *Both*.
- **Key:** the admin types the secret word, opens Admin settings → **GitHub & cloud** → **Stock library**, pastes the Pixabay API key and presses **Save for the whole team**. The key is stored inside the encrypted `config/access.json` (the same file as the GitHub and Drive keys), so every dashboard gets it when it unlocks with the access code. It is never kept in the repo in plain text.
- Searches go from the browser straight to Pixabay and are cached on the device for 24 hours, which is what Pixabay's API terms ask for. "Find stock for every shot" spaces out its requests to stay under Pixabay's limit of 100 searches a minute.

### HeyGen (cover images + B-roll clips)
Google Flow is gone; picture and video generation now goes through the **HeyGen API** only
(`agent/heygen_gen.py`, which runs the HyperFrames CLI `media-use generate` with `HEYGEN_API_KEY`).
- **Key:** Admin settings → **AI accounts** → **HeyGen** → paste the API key (app.heygen.com → Settings → API),
  **Test key**, then **Save for the whole team**. It is stored in the encrypted `config/access.json`; each dashboard
  hands it to its own runner (`/heygen/key`, saved as `~/.creator-studio/heygen.key`) and, when the cloud is set up,
  to the `HEYGEN_API_KEY` Actions secret.
- Thumbnails → Run settings → Images: **HeyGen** — the AI writes an exact prompt per reference and HeyGen
  (Nano Banana) renders each 9:16 cover with the reference, SB's photo and the logo attached.
- B-roll Lab → **HeyGen clips**: 3/6/12 real-looking 9:16 clips (5–15 s each) spread across the shot list, playable
  and downloadable in the shot cards.
- Costs come out of the HeyGen account's API credits (about $0.10 for a 5 s clip). Needs runner 1.41+ and Node.js.

### Video Compressor (cloud only)
The **Compressor** page compresses big videos (1–20 GB) like HandBrake, but **all encoding runs on GitHub's cloud machines** (`.github/workflows/compress.yml` → `agent/compress.py`, FFmpeg) — never on your computer.
- Input: Google Drive links to videos or folders (one per line), or *This computer* — the browser streams the files through the local runner straight into a Drive folder (no encoding locally), then the cloud takes over.
- Goal: **target size** (MB, GB or % of original; two-pass H.264/H.265, single-pass VBR for AV1; ~1.5% + 1 MB kept for MP4 overhead) or **constant quality** (CRF). Resolution and frame rate are only ever lowered, never raised.
- Presets: Maximum quality, Balanced, Maximum compression, Webinar recording, Social media, Zoom compatible, Custom target size.
- A batch runs one cloud job per video in parallel (up to 6 at once). Each job frees disk space first (~70 GB), downloads from Drive, encodes, uploads `<name> (compressed).mp4` to the output folder (default: a `Compressed` folder next to the source) and deletes its temp files.
- Live progress (pass, fps, speed, time left, sizes) goes over the private ntfy channel; the public Actions log shows numbers only, never file names or links. Progress survives page refreshes; Cancel stops the cloud run.
- Limits: a GitHub job stops at 6 hours, so very long videos with H.265/AV1 at Slow may not finish — the dashboard warns, and the job warns live if it's falling behind. No GPU on the free machines (CPU encoding gives the best quality per MB anyway). Needs the same `GDRIVE_OAUTH_JSON` secret as the other tools.

### Admin settings (secret word)
Connection settings — the GitHub access key, account/project, the Drive key and team codes — are no longer in the normal Settings drawer. Type the **secret word** anywhere on the dashboard (outside text boxes) to open **Admin settings**; on a phone tap the pink “Studio / …” label 5 times and type it. The default word is `admin` — change it in Admin settings → Security straight away (only a PBKDF2 fingerprint is saved, in `config/admin.json`). Admin settings lock after 15 minutes idle or when the tab closes.

Teammates get cloud access with a **team code + passcode** (Admin settings → Team access): the access key travels AES-encrypted and their browser never shows it. Honest limit: this is a static page, so a technical person could still dig a key out of their own browser's storage — keep the key fine-grained (this repo only, Actions read/write) and replace it if someone leaves.

### Credit meters
Each tool shows what the current AI is burning: this run (live), today, and what's left —
Groq's daily request/token limits (cloud), Codex's 5-hour/weekly limit %, Claude Code / Antigravity token use
(plus plan % when their /usage panel reports it; Claude's $ is the API-equivalent value). The local runner keeps the ledger in `~/.creator-studio/usage.json`.

## Request access (guests without the passcode)

The **dashboard passcode** still opens everything on a device. Anyone without it sees **Request access** on Thumbnails, B-roll Lab, Script Studio and Captions: they type their name and send the request. The Compressor needs nothing.

1. **The request:** it goes to the team's request topic, with the person's name, their browser and a one-time public key.
2. **What the admin sees:** a card in Admin settings → **Team access → Access requests**, and a toast on the admin's own dashboard.
3. **What the admin picks:** the tools, the AI accounts (the others show 🔒 for the guest) and **Runs allowed**. Then **Approve** or **Decline**.
4. **The approval:** it is signed with the team key (HMAC-SHA256) and sent back encrypted to the guest's key (ECDH P-256 + AES-GCM). It lasts 7 days.
5. **The guest's view:** their tools open with a **Build with** row showing only their accounts, plus "Guest access · N runs left".
6. **Where guest runs go:** always to the **Studio device**.
7. **When the runs are used up:** the tools lock again, and the guest can **Ask for more runs**.

**Enforced by the Studio device, not the browser** (`agent/worker.py`):
- It checks the signature, the tool, the account, the 7-day expiry and revocations.
- It counts the runs itself, so changing a browser can't raise a limit.
- Every teammate's job carries `auth = HMAC(team key, job id)`. Knowing the channel name alone runs nothing.
- The Studio device needs the team key: open the dashboard there once with the passcode.
- Dashboards still open from before this change must be refreshed.

**Revoke:** **Recent** lists approvals, with a **revoke** link that tells the Studio device and locks the guest's page. Approvals are kept encrypted in `config/grants.json`.

**What a guest can see:** they get the team channel name so their jobs reach the Studio device. Their dashboard doesn't show the team's runs, but they could read the channel's plain messages: Studio hellos, job and run summaries. AI tokens never travel there.

## Access code

Thumbnails, B-roll Lab, Script Studio and Captions need the team's short **access code** (6 characters). Nothing pops up when the dashboard opens: the code boxes are on those four pages, and Home and the Compressor stay open. Typing it on any of them unlocks every tool on that device and locks again after **15 minutes without activity** (a running job counts as activity). The **Compressor never needs the code.**

**Team Google Drive (no JSON, no keys to copy).** Admin: type the secret word → Admin settings → **Google Drive**:
1. **Connect Google Drive.** A short cloud step (`drive-share.yml`) hands the repository's Drive secret to this browser, encrypted with a one-time key only the browser holds (ECDH P-256 + AES-GCM). The log and relay only ever see ciphertext.
2. Paste the **team folder** link. This is where every output from every dashboard is saved.
3. Type the current access code. It stays the same.
4. Press **Save for the whole team.**

Every computer that unlocks with the code gets Drive and the folder automatically. Runs save into it, one folder per tool:
- **Thumbnails**, **Scripts** (as text), **B-roll**, **Captions** (SRT, VTT, TXT), each in a dated folder per run.
- **Compressed:** cloud and laptop compressions go here when no output folder is typed.

The first time only, if the repository has no Drive secret yet, use *Advanced · paste a Drive key by hand*. Needs runner 1.13.

Admin: type the secret word → Admin settings → **Access code**.
- **Team Drive key:** paste it once. It's the same JSON as the `GDRIVE_OAUTH_JSON` secret.
- **Keep the current code:** type the code everyone already has if you don't want a new one.
- Press **Save the access code**. The GitHub key and the Drive key are AES-encrypted with the code into `config/access.json`.
- A new code turns the old one off. If the key can't write files, the panel shows the file to add to the repo once.

**The code is all anyone needs.** Send someone the dashboard link and the code:
- Every tool opens.
- Their computer's runner gets Google Drive automatically: no key to paste, no admin step. Settings shows "Connecting Google Drive…" for a moment, then "connected".
- Studio laptops connect the same way once their dashboard is unlocked.

**Synced vs private.** Only the **run log** is shared. Every run on every device shows in everyone's Runs page and live dock:
- Live, through the team channel.
- Lasting, through an encrypted log on the repo's separate `runlog` branch. It's written by the dashboard, can't trigger workflows, and is readable only with the team key.

Everything you do inside a tool (forms, uploads, results, caption edits) stays on your own device.

Keep in mind: anyone with the code gets both the team's GitHub key and its Drive access, and 6 characters can be guessed by a determined attacker, since `config/access.json` is public. Make a new code if it leaks, and prefer a fine-grained GitHub key limited to this repo.

## Captions: several videos at once

Press **+ Add another video** in the Transcripts panel at any time, even while one is uploading or transcribing.
- **How to add:** choose files, or paste a Drive link. It starts with the form's settings and the Start button is never
  locked by a running job.
- **Several files at once:** files in one job are sent two at a time.
- **On the runner:** up to two caption jobs transcribe side by side (`STUDIO_CAPTION_PARALLEL`, default 2). While
  captions run, other tools wait their turn. Each job has its own Stop switch, so stopping one never stops the other.
- **Editing:** each finished video opens on its own in the caption editor.
- **Runner version:** needs runner 1.19; older runners do them one after another.

## Stopping a run

Every running job has a Stop control, and it stops the work on the machine doing it, not just in this page.
- **Script Studio and B-roll Lab** (shot list and video edit): **■ Stop** appears under the button while the
  project's run is going. It cancels the laptop or Studio job, or the GitHub run for cloud scripts.
- **Caption exports:** **■ Stop export** (tap twice) in the export card and the dock panel. It stops the upload or
  cancels the GitHub run.
- **Thumbnails, Captions and the Compressor:** these already had Stop / Cancel.
- **Early stops:** stopping before the machine has accepted the job cancels it the moment it does.
- **After a refresh:** Stop still works on runs that are still going.

## Error codes

Every error in the dashboard shows a code like `CAP-NET-01`, the exact message, **why** it happened and the **fix**,
with a Copy button. These places all show it: pop-ups, result panels, Captions and Compressor cards, Thumbnails, the
Runs log, the Drive picker, and red status lines (tap the red code for the reason). The last 40 errors are kept in this
browser under `fsa_errlog`.

**Format:** `AREA-KIND-NN`.
- **AREA** is the section: `SCR` Script, `CAP` Captions, `BRL` B-roll, `THB` Thumbnails, `CMP` Compressor, `RUN` Runs,
  `HOM` Home, `SET` Settings, `APP` the page itself.
- **KIND-NN** says what went wrong:

| Kind | Why it happens | Fix |
| --- | --- | --- |
| `CAN-01` | You (or someone on the team) stopped this run before it finished. | Start it again when you're ready. |
| `AUTH-01` | This tool needs the team's access code and this device is locked (no code yet, or 15 minutes without activity). | Enter the 6-character access code. |
| `GH-401` | GitHub refused the key saved in this dashboard — it is wrong, expired or was revoked. | Admin → set a new GitHub key, then make a new access file. |
| `GH-429` | Too many requests to GitHub in a short time, so GitHub is pausing this key. | Wait a few minutes, then try again. |
| `GH-403` | The service understood the request but this key or account isn't allowed to do it. | Check the key's permissions (Actions + Contents: write) or ask the admin. |
| `GH-422` | GitHub rejected the run's inputs — usually the workflow file and the dashboard are out of step. | Refresh the page (it loads the latest version) and try again. |
| `DRV-02` | Google Drive isn't connected on the machine doing this job. | Settings → connect Google Drive, or upload the file instead of a Drive link. |
| `DRV-03` | The link points to the wrong kind of Drive item — a Doc, Sheet, Slides or single file — but this tool reads a folder. | Open the folder in Drive and copy its link (drive.google.com/drive/folders/…). |
| `DRV-01` | The Drive link can't be opened by the team's Drive account — it's private, deleted, or the wrong kind of link. | Share it with “Anyone with the link” (or the team account) and paste a folder/file link from drive.google.com. |
| `RUN-04` | The runner answered but crashed while doing the job (an error inside the runner, not the connection). | Try again. If it repeats, restart the runner and send the code + message to the admin. |
| `RUN-03` | The runner on that machine is an older version than this feature needs. | Restart the runner once (Settings → This computer) — it updates itself. |
| `RUN-02` | The machine's runner restarted in the middle of the job, so the job was lost. | Run it again. If it keeps happening, check that machine's power and sleep settings. |
| `STU-01` | None of the team's Studio machines answered — they are off, asleep, offline or the runner is closed. | Wake the Studio laptop / office Mac and open the dashboard there, or switch Run on to This computer. |
| `RUN-01` | The runner on this computer isn't answering — it isn't installed, isn't running, or isn't paired with this browser. | Settings → This computer → run the setup command (or restart the runner), then try again. |
| `NET-02` | The job didn't answer in time — the machine or the network was too slow, or it got stuck. | Try again. For very long videos, split them or use a Drive link. |
| `NET-01` | The browser couldn't reach the server — the internet dropped, a firewall/ad-blocker stopped it, or the service is down. | Check the internet connection, turn off blockers for this site, then try again. |
| `AI-01` | The AI service has no room right now — the plan's limit is used up or the service is overloaded. | Wait a bit, switch the AI/model in run settings, or check the plan's credits. |
| `AI-02` | The AI answered, but not in the shape the tool needs (empty, cut off or broken). | Run it again — a second try usually works. Shorter inputs help. |
| `CLD-01` | The cloud machine (GitHub Actions) stopped with a failure. | Open Runs → the run → see the last step. Try again in a minute. |
| `FILE-02` | The file can't be read as a video — wrong type, damaged, or a codec FFmpeg can't open. | Export it again from the phone/editor as MP4 (H.264) and retry. |
| `FILE-01` | The file is bigger than this path allows. | Put it in Google Drive and paste the link instead, or compress it first. |
| `SRV-404` | What was asked for doesn't exist (anymore) at that address. | Check the link or name, then try again. |
| `SRV-5XX` | The service had a problem on its side. | Try again in a minute. |
| `IN-01` | Something the tool needs is missing or isn't in the right format. | Fill in what the message asks for, then press the button again. |
| `JS-01` (APP) | Something inside the dashboard page broke: a bug, not the user's input | Refresh; send the code + message to the admin |
| `UNK-00` | No specific reason is known; the exact machine message is shown | Try again; send the code + message to the admin |

## Script Studio: the hook law

Every script follows a non-negotiable hook rule. Assume the viewer just watched a cute puppy video and their thumb is
already moving; all we're preventing is half a second of disinterest.

- **What the hook must do:** the opening line, the opening visual and the first-frame title must, in the first second:
  - open a **curiosity gap**: a specific question the viewer needs answered, paid off only near the end;
  - cause **one strong emotion**: fear of loss, shock, desire, anger, relief or pride.
- **Sound off:** the first frame has to work on its own, without sound.
- **Keeping them watching:** the script re-hooks every 5–8 s, has no warm-up or filler, and closes the main gap right
  before the CTA.
- **How it's checked:**
  - Every script returns a **Hook check** (the gap, the emotion, the sound-off first frame, where the gap pays off),
    shown under the hook and included when the script is copied.
  - A hook that greets, announces a topic or doesn't name its gap and emotion is rewritten automatically once.
  - Alternative hooks each target a different emotion, tagged like [Fear] or [Shock].

### Clipping Studio: videos from links

Paste one or more links on the start screen and press **Get video**: Google Drive, YouTube, Vimeo, Loom, Dropbox, Dailymotion, TED, direct video links and many other sites. A playlist or a Drive folder shows its videos to choose from. Paste several links (up to 10) and each video gets its own preview, tab and run; repeated links to the same video are skipped. YouTube refuses cloud machines, so its links are fetched on **This computer** or the **Studio device** (runner 1.55), even when the rest of the work runs on Cloud. Use videos you own or are allowed to reuse. Private, members-only and copy-protected videos can't be fetched: download those yourself and drop the file in.
