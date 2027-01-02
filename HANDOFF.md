# Creator Studio — handoff for the next Claude

Last updated: 31 Dec 2026 (Clipping Studio added, see the last entry). Read this first, then `README.md` (the top section "Simplified" is current; the older
sections below it describe features that are now off the dashboard).
- **Runs outlive the page.** `clpRuns()` lists the last day's "Find moments" runs from `STUDIO.jobs` for the cards at the top of the start screen. Nothing reads a run's channel after a refresh until someone asks for `/jobs/<id>`, so `clpRuns()` asks for every unfinished one (also once on page load). `store.ts` keeps a small draft per run (file handle + sound peaks, 2 days) so finished clips open in one click; without it the person chooses the video again. Opened or hidden runs are remembered in `clipping-studio:taken`.
- **Live listening counter (1 Jan 2027).** The machine's "listened to X of Y" lines (now every 20 to 60 s of sound, `agent/transcribe.py`) drive it everywhere: `heardOf()` turns a run's newest line into position, share and time left (from its own pace); shown on the studio's working screen (with the run's own lines, `clpLive`), the start cards, the Runs cards and the running pill. Captions runs get it on Runs too. After a refresh `clpAdopt()` keeps writing the run's lines into its row on Runs.
- **1 Jan 2027, "Picked up by Cloud" and then nothing (every remote run):** the page read a run's channel from the beginning with `startAt=""`. Firebase answers **400** to an empty key ("Provided query bound is not a valid key"), so no progress and no answer ever arrived; the team channel worked because it starts from a time. Leave `startAt` out instead (`RelaySource`, `agent/relay.py`). The fake Firebase in tests accepted it: a fake must answer 400 to an empty `startAt`. The worker now says so when the answer could not be sent back.
- **2 Jan 2027, several videos at once in Clipping Studio:** `App.tsx` holds the start screen plus one `<Studio begin=…>` per video (a "desk"); all stay
  mounted, only the open one is `on` (shortcuts, dialogs, face work). Two or more links → each gets a tile with a preview ("Your videos"), a tab, and
  starts finding moments by itself with the current settings. One link alone still opens as before. Same link, or another address of the same video:
  `linkKey()` in `logic.mjs` before fetching, then equal file size after. `turns.ts`: reading sound, browser listening and exports take turns, the AI
  runs go side by side (one cloud machine each). `clipping-studio:batch` remembers links sent together, so a refresh while fetching still opens
  and starts each one. Link runs that failed unseen stay on the start screen.
- **2 Jan 2027, Clipping Studio takes links (runner 1.55):** `agent/fetch_video.py`, action `get` of `/run/clips` (no AI). Order: Google Drive
  (team account, then public) → plain file link → yt-dlp (`yt-dlp[default]` in requirements.txt, run as its own process; refreshes itself once
  when a site changed). Playlists and Drive folders come back as `choices`. Files browsers can't play are repacked or converted. Only public
  addresses, every redirect checked. **The cloud's log is public: never log links or titles.**
  - **YouTube refuses cloud machines** ("sign in to confirm you're not a bot", checked on a real one). `clpLinkPlace()` sends YouTube links to
    This computer, else the Studio device, even when Settings say Cloud. Don't add cookies or other ways around it.
  - The video goes back as git blobs in 32 MB pieces, each locked with AES-GCM (one key per video, sent only in the answer on the run's channel),
    because the repo is public. On This computer the browser reads `/file`. `links.ts` keeps it in the browser's private file space (14 days),
    so the project reopens in one click.

## 1. What this is

A content dashboard for a small branding team (reel covers, B-roll shot lists, scripts, captions, video compression).

- **Repo:** `Sarthak-B/branding-team-workflow` (public, and the user wants it to stay public).
- **Dashboard:** one file, `index.html` (~11.3k lines: CSS + HTML + JS). No build step.
- **Live at:** sb.flexifunnels.com/branding. That page holds `embed.html`, which fetches `index.html` from GitHub
  `main` on every load and runs it in an iframe. **Pushing to `main` deploys.**
- **Runner:** `agent/` (Python, `agent/local_server.py`, now **version 1.31**) runs on each teammate's computer at
  `http://127.0.0.1:8787`. It drives Claude Code / Codex / Antigravity CLIs on the person's own plans.
  It is installed and updated by the scripts in `local-runner/`. State lives in `~/.creator-studio`.
- **Cloud:** GitHub Actions in `.github/workflows/`. Since the latest changes only these are still used:
  `compress.yml` (Compressor), `caption-export.yml` (burning captions into video), `drive-share.yml`.
  `thumbnail.yml`, `broll.yml` and `script.yml` are **unused** (Cloud run mode was removed); deleting them was offered
  but not yet approved.

## 2. Hard rules from the user (follow them)

- **Commit and push straight to `main`.** No side branches, no PRs. Before pushing, `git fetch origin main && git merge
  --no-edit FETCH_HEAD`: the dashboard itself commits files to `main` (e.g. `config/caption-templates.json`, `config/ai.json`).
- **Test before pushing**: phone, tablet and desktop, dark and light. Dark is the default theme.
- **Security:** keep the GitHub token scoped to this repo; never paste tokens or secrets into chats or screenshots.
- **No third-party GitHub Actions** without an explicit yes.
- **Google OAuth approval clicks need Arman's explicit yes.**
- **No "flexi" / "FlexiFunnels" anywhere** in the dashboard, backend or frontend. The only remaining one is the salt
  in `ADM_DEFAULT` (`index.html`, search `flexi-studio-admin-v1`). It is a password-hash default and must stay until
  the admin sets a new secret word (Admin → Security). After that, delete the default.
- The user writes short, casual messages, often with screenshots or videos. Read the attachment carefully (extract video
  frames with `ffmpeg`), work out the intent, and ask with `AskUserQuestion` when the scope is genuinely ambiguous or
  destructive (they appreciated being asked before the big reset and before removing cloud helpers).
- Explain results in plain language for a non-developer, and say clearly what was and wasn't tested.
- **No AI brand names for creators.** Nothing a content creator sees may say Claude, Codex, GPT/ChatGPT, Antigravity,
  Opus/Sonnet/Haiku. Say "the AI", "Main / Second AI", model tiers "Max / Pro / Standard / Lite". Only the admin panel
  may name them. Runner messages are reworded on the way in by `deBrand()` / `deBrandJob()` (wrapped `runnerRaw`).
- **Settings only says where work runs**: Cloud, Studio device, This computer — never "GitHub". Phones and tablets
  (`isMobileOS()`) get only Cloud and Studio device. Everything else lives in the admin panel.
- **Passcode = 6 digits** (numeric keypad on phones). Guest / request-access is gone for good.

## 3. How the dashboard is organised (`index.html`)

**CSS comes in layers. Later layers override earlier ones, mostly with `!important`.** In order:

1. old neon theme → `APPLE-STYLE GLASS` (~line 1588) → several refinements.
2. `SLATE` (~2750): reference-video toggles, metal buttons.
3. `MOTION` (~2905): the one motion system (tokens `--m-out/--m-in/--m-spring`, page enter/leave, nav glider,
   drawer, admin, popups, staggered lists, unified toggles, theme-colour fade, reduced-motion off-switch).
4. `FINAL LOOK` (~3063): the current palette. Deep indigo-black, a lavender light leak from the top-left corner,
   near-black panels with thin dim edges, indigo accents (`--indigo`, `--indigo-t`), headings fading white→grey,
   sentence-case labels.
5. AI ball CSS (`/* ---- AI ball (in place of the logo) ---- */`).
6. `SECTION PALETTES` (just before the final reduced-motion block): each section has its own colours —
   Home indigo, Thumbnails coral→gold, B-roll teal→mint, Clipping Studio lime, Script orchid, Compressor blue→ice, Captions rose,
   Runs emerald (the reel's Shoot step is gold). Variables `--s1/--s2/--s3` (deep→light) and `--sg` (glow r,g,b)
   are set on `#page-<name>`, on its sidebar button, Home card and reel step, and on `body[data-sec]` (the open
   section, set by the last `go` wrapper at the end of the script) for things outside pages. Used by page titles
   (`.title em`), kickers, card dots and status tags, sidebar icons + highlight, Home cards, reel steps, a
   background tint (`.sec-tint`, cross-fades via `@property`), and every progress bar.

**When restyling, add to the end** (before the final `@media (prefers-reduced-motion...)` block) rather than editing
old layers. The old layers are messy; consolidating them is a worthwhile future clean-up, but do it carefully.

**JS sections** start with `/* ===== NAME` comments (grep `^   [A-Z0-9]` to list them):
Helpers, ERRORS (every error gets a code like `BRL-STU-01`), Navigation (`go(page)`; wrapped several times — the
MOTION wrapper adds the page-leave animation and the nav glider), Settings, THUMBNAIL FORGE + LIVE RUN ENGINE,
IMAGE BOARD, CREDIT METERS, RUN LOG, B-ROLL LAB, SCRIPT STUDIO, VIDEO COMPRESSOR, CAPTIONS, CAPTION EDITOR, ADMIN,
ACCESS CODE, TEAM LIVE FEED, STUDIO LAPTOPS, TOUR, PROJECTS, VOICE TYPING, CAPTION EXPORT, NOTHING IS LOST ON REFRESH,
STOP, AI ACCOUNTS, REQUEST ACCESS, START THE RUNNER, SKILLS (+ AI CLIs + the B-roll skill mode), AI BALL.

Useful helpers: `$`, `$$`, `morph(el, html)` (diffing update — use it for anything that re-renders often, so animations
don't replay), `store.get/set` (localStorage JSON), `gh(path, opts)` (GitHub API with the team token), `runner(path)` /
`runnerRaw` (talks to this computer's runner or, in Studio mode, `studioFetch` over the team channel), `toast(msg, 'ok'|'err')`,
`setSeg/placeSeg/segVal` (segmented controls), `jStart/jEvent/jEnd` (run journal), `allActive()` (everything running).

Run modes now: **This computer** or **Studio device** (`cfg.mode` is always `'local'`; `cfg.via` is `'this'` or
`'studio'`). Browsers that were on Cloud are migrated on load.

## 4. Current state of each area

- **B-roll Lab** (reset on purpose, "start from scratch, add back one by one"): a mode switch **Shot list | SB Ads**
  (one button per skill marked as a B-roll option). *Shot list*: context, script, style and pace → **Build shot list**;
  cards with time, type, line, prompt, copy; Copy all + CSV. *SB Ads*: talking clip (required), assets (many), an
  optional link (web page, Drive folder/file or media file: read for context, its images become assets, all of them
  when no assets were added), what the ad is for, spoken language, captions, banner, button + sub line, music →
  **Make the ad** (20–40 min). Files go to this computer's runner (`/local/upload`) or, for the Studio device, as git
  blob pieces (`ghUpload`). Result: preview video, full-quality download, "Check before posting" notes from Claude,
  contact sheet of every scene, scene list; resumes after a refresh (`_rz` kind `ad`, `P.ad`). State object `BRA`
  (not `BR`: that's the compressor's Drive picker). Removed earlier and still only in the runner: Edit a video
  (`agent/edit.py`), Pixabay, stock library. Google Flow is deleted (agent/flow.py removed); HeyGen replaces it, see below.
- **Dec 17 split:** B-roll Lab (`#page-broll`) is only for B-roll now: *Fetch from* lists every script (projects) and
  caption transcript (`trJobs` results) made in this browser; the newest unseen one is fetched by itself (`baAuto`,
  `fsa_ba_seen`), Script Studio's and Captions' **Send to B-roll** pick one (`baUse`). Keywords are extracted locally
  from the script + context (English + Hinglish stop words, editable chips). The asset finder (`BA`, panel `#bAssets`
  under the split) reads a folder on this computer in the browser (`showDirectoryPicker`, handle kept in IndexedDB
  `fsa_ba`; `webkitdirectory` fallback; phones pick files) and a Google Drive folder via the runner's new
  `/drive/assets` (recursive, images + videos; thumbs `/drive/thumb`, playback `/drive/stream`), matches keywords
  against file + folder names, and shows hits at the bottom; videos play on hover, click opens a viewer.
  **Editing Studio** (`#page-edit`, nav 04, amber palette, slug `editing-studio`) holds the editing modes: **Reels**
  (`engine: 'edit'`, agent/edit.py; it now accepts `video.local_id` and transcribes with faster-whisper when no
  words come) and every skill marked as an edit option (SB Ads…). It reuses the old `#bAd*` / `#bModeSeg` ids; output
  `#eOut` / `#ePipe` / `#eStatus`; results `P.reel` / `P.ad`, run flag `P.run.edit`, resume kinds `reel` / `ad`.
- **Settings** (reset, then two blocks back): Start the runner, passcode, Studio device / This computer, set up this
  computer, Share this laptop / Team Studio device, then **AI CLIs · Claude & GPT** (`#blkCLI`: copy-paste install /
  sign-in / `claude setup-token` commands for Mac and Windows, a prompt for an AI with terminal access, SB Ads extras,
  and this computer's runner status from `/health`), **AI accounts** (`#blkAI`, team only, the old connect flows) and
  **Skills** (`#blkSkills`). Still removed: AI/model/effort fields, connect manually, tour replay,
  cursor-trail switch.
- **Skills** are public folders in the repo: `skills/<id>/SKILL.md` + files, listed in `skills/index.json` (name, desc,
  on, tools = which tools' AI runs read it first, clis = claude/gpt, `broll` = B-roll option label, `engine` = `sbads`
  for SB Ads / `skill` for any other, files, kb). `skills/README.md` is rewritten with the index. Settings: import a
  .zip / .skill / folder / loose files (zips unpacked in the browser with `DecompressionStream`; several skills per zip;
  a nested SKILL.md stays inside its skill), paste a SKILL.md, remove, on/off and the chips, copy link, copy a prompt
  for any AI, install commands. Every change is ONE commit through the Git Data API (`skCommit`: blobs → tree with
  `base_tree` → commit → PATCH ref, rebuilt on top when main moved; unchanged files skipped by comparing git blob
  SHA-1s). Built-in skills can't be removed. `skills/install.js` installs a skill for Claude Code (`~/.claude/skills`)
  and Codex (`~/.agents/skills`): `curl -fsSL <raw>/skills/install.js | node - <id>`.
- **SB Ads skill** (`skills/sb-ads`, from the user's sb-ads.zip, public by the user's choice even though its text and
  reference frames mention the brand): patched to run on Mac/Linux/Windows: HyperFrames via the plugin's
  `plugin-cli.mjs` wherever it is installed, else `HYPERFRAMES_BIN` / PATH / `npx hyperframes@0.10.33`; Whisper via
  whisper.cpp if found, else faster-whisper `large-v3-turbo`; sound effects from the media-use skill when installed;
  new `check` and `doctor` commands. **Re-importing the original zip would undo these patches**: update the zip from
  the repo copy first.
- **Admin** (secret word typed anywhere, or 5 taps on the path label on phones): GitHub connection, dashboard passcode,
  secret word. Removed from the UI: public compressor gateway, Pixabay, HeyGen, Google Drive, access requests, AI limits.
  "Request access" on tool pages is off (`reqHTML` returns `''`).
- **Still working underneath** (saved config is still used, just not editable): connected AI accounts
  (`config/ai.json`, encrypted), built-in skills, any AI limits that were set, the team Drive, the public compressor gateway.
- **Captions, Compressor, Script Studio, Thumbnails, Runs:** unchanged in function. They were restyled only.
- **Caption templates** are shared by the team in `config/caption-templates.json` (plain JSON; synced on load, when the
  editor opens and every minute while it's open; `fsa_tpl_seen` tracks what this browser has seen, so deletions spread).
- **Projects:** "Reel N" names take the lowest free number; auto-named projects are renumbered on load.

**Runner (1.34):** `agent/sbads.py` runs `/run/broll` with `engine: 'sbads'` (7 steps: clip, assets + link, the skill's
prep, Claude Code plans with the skill and runs build, build + HyperFrames check with one fix round, render + Claude's
look at the final contact sheet (one more render if it fixes something), deliver preview / sheet / full file to
`~/Movies/Creator Studio Ads/<date>-<title>/`) and `engine: 'skill'` (any other skill: Claude Code follows it end to
end, the newest .mp4 in out/ is delivered). `/health` has `sbads: {ok, why, sfx, skill}`; the worker takes SB Ads jobs
only when `sbads.ok`. `skills.ensure(ids)` fetches a skill folder fresh from GitHub when a job needs it (newest commit,
2-minute memo, uses `~/.creator-studio/github.key` when present, raw files checked against their blob SHA) into
`~/.creator-studio/skills-repo/<id>`, so a skill imported a minute ago works without a runner restart.
Tested end to end in a Linux sandbox with a stand-in Claude and speech model (real prep, build, check, render).

**Look fixes (Dec 17):** filled accent buttons (Edit captions, Transcript tab, tour Next, picked chips…) use the
section gradient (`READABLE ACCENT BUTTONS` CSS layer) because the final theme's `--neon` is near-white. The caption
editor's word menu is a floating dialog (`#cedPop`, `cedPopRender/cedPopPlace`) opened by right-click or long press,
placed above the caption block when it fits; a plain click only selects. It has a grip bar: drag it anywhere and it opens there from then on
(localStorage `fsa_ced_pop` = {x,y}, clamped to the window); "↺ Auto" on the grip goes back to opening by the caption. The AI ball cycles through 12 shapes by
itself every ~3 s (`st.cyc`); shape 12, the thinking core, is only used while something runs.

**Editing Studio "Your check" (Dec 17, runner 1.35):** with the checkbox `#eReviewOn` (on by default), Reels and SB Ads
jobs stop after the plan is built and checked, at step "Your check". `agent/review.py` makes small previews (speaker
360 px, assets 480 px / 360 px) and puts `job.review = {state:'waiting', seq, duration, speaker, assets, scenes,
captions}` on the job. The dashboard (`rvSeen` → `#eReview`) plays a rough cut from those previews: speaker underneath,
the scene's asset on top at its time (split/hook = top half), the caption line; tabs for B-roll (times, asset, clip
start), Captions (times, text) and Assets (tap to put one on the picked scene); a two-lane timeline. Render sends
`{action:'render', scenes:[changed only], captions:[all, if edited]}` to `POST /jobs/<id>/review` (Studio jobs: a
`{t:'review'}` message on the team channel, relayed by `worker.py`). The runner applies it (`sbads_apply` /
`reel_apply`), rebuilds/checks, then renders. Waits up to 24 h; Cancel still works. `/file` now serves byte ranges so
the player can seek.
**Timeline editor (Dec 17, runner 1.36):** the check panel is a small editor (`index.html`, search `EDITING STUDIO → YOUR CHECK`,
state `RV`). Track = segments back to back 0 → end (`rvNorm`); every edit overwrites what it covers (`rvCarve`/`rvPlace`) and a
gap shows the speaker. Drag assets in (mouse drag; touch = hold 0.28 s then drag, window auto-scrolls at the edges), move
clips, trim/stretch edges (a video longer than its footage plays slower: `rvEff`), split (S), duplicate (D), remove
(Delete), transitions / movement / layout / speed in the inspector (`#ervIns`), snap, zoom (Ctrl+wheel), undo/redo
(Ctrl+Z / Ctrl+Shift+Z), add files from the device, ✕ remove assets, B-roll Lab cards/preview have "Send to Editing Studio"
(`baSend` → `edTake`: into the open check, else the next edit's assets). "Edit captions in the caption editor" opens the
caption editor on the speaker preview (`rvToCed`; job `{rv:true}`), whose "Finalize · back to the edit" (`rvFromCed`)
returns text + timing. Render sends answer **v2** `{v:2, timeline:[{orig,start,end,asset,in,speed,trans,motion,layout}],
captions?, add:[{key:'new:n', file: upload spec}]}`; added files upload only if used. Runner: `review.sbads_apply2` /
`reel_apply2` rebuild the plan (cut pieces of a graphic become speaker; B-roll on a graphic replaces it), engines gained
asset `motion` (SB builder `mo()`, Reels pbroll), SB transitions `fade` (dip), `whip`, `zoom`, Reels pbroll `from`/`speed`
(`data-media-start`/`data-playback-rate`). Payloads now carry `v:2`, `transitions`, `layouts`, per-scene trans/motion/speed.
Tests: `/home/claude/sbtest/ui4.py` (full flow, 5 devices), `ui5.py` (slow-mo, caption drag, scrub, touch drag).

**Claude's graphics in the check (runner 1.37):** while the check waits, `review.start_draft` renders the plan as it stands
(`hyperframes render --quality draft --fps 15` in the job's `project/`, background thread, killed if the team answers first)
and adds `draft` (360 px proxy id) + `draft_state` (rendering/ready/failed) to the payload. The dashboard picks it up on the
next poll (`rvSeen`), shows the real graphic over each planned-graphic clip (from its planned time, even if moved), uses
stills of it on the timeline (`rvDraftThumbs`), and the "My edit | Claude's plan" switch under the player plays the whole
planned video. Takes ~25 s for a 12 s ad on a slow box.

**Cancel on the Runs page (runner 1.38):** every live run of this device has "■ Cancel" (tap twice), and the page header has
"■ Cancel all runs" (tap twice). `jrCancel(r)` stops the work where it runs: thumbnails `cancelRun()` (was missing before —
the Thumbnails Cancel button threw), Compressor `cmpCancel`, Captions `trCancel` / exports `expCancel`, everything started via
`runLocalJob` through `jr.rjob`/`jr.via` (Script, B-roll, Editing Studio — local or Studio device), then marks the run.
`jrCancelAll` also calls the runner's new `POST /jobs/cancel-all` (every queued/running job on this computer, team jobs
included). Teammates' runs on their own devices are not touched. A stopped run shows "STOPPED" / cancelled, not failed
(`isStopped`, `jEnd` turns "Stopped by you" errors into cancelled). The "Your check" panel closes whenever its job ends — done, failed, stopped from any device or lost (`runLocalJobInner` finally, `rzFail`, `jrCancel`).

**Layout (Dec 17):** "Your check" (`#eReview`, class `erv`, no longer its own panel) lives inside the "Your edit" panel, so
the page stays split: form left, check right. While it's open `.split.erv-open` narrows the form to 300–340 px (only
≥1181 px wide; below that the page is one column) and hides `#eOut`. The editor uses container queries (`.erv`
container-type) to stack its player and tabs when its column is narrow.

**Remove project (Dec 17):** "Remove project" in the project bar (now also on Editing Studio) and a trash button on each
Home card (two taps). `pjRemove(p)` stops everything the project has running in any section (`pjLive`: Runs records tagged
`r.proj` (jStart now stores the active project), resumable runner/Studio/cloud jobs with `m.pid`, its thumbnail run, its
caption jobs), sets STOP_WANT so anything still being accepted is cancelled on arrival, then deletes its caption jobs
(and their local transcripts / caption-editor copies), its Script / B-roll / Editing Studio outputs and the project.
Drive files stay. **The check never gets stuck:** "■ Cancel edit" on the check, Cancel all closes it, and `rvWatch` polls the
job every 6 s and closes the check when the job is gone, stopped or past the check. `.erv-tls{min-width:0}` stops the
timeline from widening the page.

**Tools are independent:** the B-roll shot list accepts a script, captions (no full stops needed — split at commas / ~12
words, client `brLines` and runner `broll_fn`), the context line, or keywords. Editing Studio needs only a video;
"Context from" chips (`#eSrc`, `edSrcRender`) optionally pull a script or captions into the context box.
Editing Studio runs are recorded under tool `broll` (guest grants use that) with `toolName: 'Editing Studio'` for labels.

## 5. Team / Studio device jobs (where most debugging went)

A teammate's browser posts a job to the team's ntfy.sh channel (`ffst` + hash of the token). The Studio Mac's runner
worker (`agent/worker.py`) claims it, runs it, and streams results back on a private job channel. Jobs carry
`auth` = HMAC(team key, "job:"+id); the runner checks it with `~/.creator-studio/github.key`.

Fixes shipped in runner 1.28–1.31 (the office connection often gets ntfy 429s):

- Long job messages (uploads) are attachments; the worker now retries fetching them for ~20 min (`_big_later`).
- The sender re-sends a job that sits unclaimed for 2 min while the target is free (`studioResend`).
- Jobs carry `toName`; the worker accepts jobs sent to its name under an older id.
- Backup path: the Studio device's own open dashboard hands jobs and claims it sees on the channel to its runner over
  localhost (`POST /worker/job` → `worker.inject`).
- The worker records what happened to every job it saw (`STATE["seen"]`). The "Working for the team" card (bottom-right
  pill, `renderTeamDock`) shows it, with **Open here** for finished caption jobs.
- Shared computers update their runner by themselves when older than `WORKER_MIN` (1.31).
- Browser storage full → saves failed silently → settings and lists reverted after reload. Fixed with a guarded
  `Storage.prototype.setItem` that frees bulky caches (`lsFree`).

**Status:** after 1.30 the office Mac ran the PC's caption jobs. The remaining report was that results didn't show on
the PC; the storage fix (1.31) is the likely cure, **not yet confirmed by the user**. If it comes up again, ask for
screenshots of the Mac's team card (job list) and of the PC's Captions page / Settings.

## 6. Look and feel (latest requests)

- Progress bars (`.cf-bar`, `.cj-bar`, `.xp-bar`, `.td-bar`, `.boot-bar`, `.step .bar`, meters): the fill shows one
  gradient that spans the whole track (container units, `100cqw`), so the colour shifts as it heads for the finish,
  with a bright leading edge; finished = green, failed = red. (FINAL LOOK had made `--accent-grad` near-black, which
  is why bars were invisible on dark.)
- Palette and background: see FINAL LOOK and SECTION PALETTES. The background is a WebGL "liquid" wallpaper (search `const WALL = {`):
  a light-leak wallpaper texture warped by cursor motion; in dark mode motion adds a lavender glow
  (`shade < 0` branch in the `show` shader), in light mode a soft shadow. A CSS `.sky` gradient is the fallback.
- Motion: everything enters with fade + short slide, leaves faster; nav pill glides; segmented pills glide;
  every toggle is the same frosted toggle with a spring knob and glowing rim (style from a reference video).
- **AI ball** (`makeBall`, `AIB`, shaders `AIB_VS` / `AIB_FS`): replaces the logo in the sidebar brand spot, as the big
  Home emblem, on the start screen, and floating bottom-right on screens ≤860px. Since 16 Dec it is a **particle AI
  structure** (modelled on the user's reference: an organic cluster of thousands of small spheres), not a rock.
  - Every particle's position, colour and glow is computed in the vertex shader each frame from its index (no
    simulation state), so it is cheap: `AIB_COUNT` (hero 9000, boot 4200, float 2400, brand 1500), sizes `AIB_SIZE`.
  - Colours, coherent patches: pearl clumps, indigo-violet swathes, graphite particles in the cavities. Lit by one
    key light + rim, each particle shaded as a little sphere.
  - Playable: pointer dents the front and leaves a wake (6-point trail `PT`, stronger with speed), drag spins,
    tap = burst (+ the run list while something runs; the list opens 280 ms later so a double-tap can cancel it),
    hold ≥260 ms = charge (squeeze + tremble), release = big burst, double-tap = reshape
    (`FA`/`FM`: 0 cluster → 1 neural lattice → 2 double helix → 3 torus). Bursts are capped at the canvas edge.
  - Processing (`B` from `aibRunning()`): start shockwave (`K`), scan shells from a glowing core, 7 signals
    racing over the structure, "attention" patches, links between Fibonacci-lattice neighbours flash (each line
    vertex knows its partner `pid`; stretched links fade), ~10% of particles leave to orbit as 3 data rings,
    ~8% stream into the core as tokens. Settles back when runs end. Light theme blends the glow instead of adding.
  - Draw order: spheres (depth) → links + glow sprites (additive in dark) → core (no depth test).
  Without WebGL a dotted CSS orb stands in (`.ai-ball.nogl::before`). `.ab-glow` is the soft halo behind.
- **Logo:** only the favicon now (a charcoal orb mark, `<link rel="icon" href=... type="image/png">`; keep `href`
  first — `embed.html` matches that exact order). It pulses while runs are going (`favPulse`). The user linked a
  claude.ai plugin (`plugin_014waQrxHUJk2ha7LezjD7qy`) to redesign the logo with; it wasn't reachable from the
  session, so the mark was hand-made. If that plugin becomes available, redo the logo with it.

## 7. How to test (nothing is committed for tests; recreate as needed)

- Serve the repo: `python3 -m http.server 8000` in the repo root, then open `http://127.0.0.1:8000/index.html?notour&nogate`.
- Use Playwright (pre-installed: `require('playwright')`). Seed localStorage in `addInitScript`:
  `fsa_tour_done='1'`, `fsa_cfg={mode:'local',via:'this'|'studio',token:'ghp_x…',owner:'o',repo:'r',managed:true,picked:true,runnerToken:'pairtok…'}`,
  `fsa_unlock={at:Date.now(),last:Date.now()}`, and `sessionStorage.fsa_booted='1'` to skip the start screen.
- Mock the runner with `ctx.route('**/*', …)`: answer `127.0.0.1:8787/health` with
  `{ok:true,paired:true,version:'1.31',providers:{claude:true},worker:{…}}`, `/run/<tool>` with `{job:'abcdef123456'}`,
  `/jobs/<id>` with a finished job view. Block everything else except `127.0.0.1:8000` and fonts.
- For WebGL (background, AI ball) launch Chromium with `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader`.
- Always check `pageerror` is empty, visit every page with `go(page)`, open Settings (`openDrawer()`) and Admin
  (`admOpen(true)`), and take screenshots at desktop 1440×960, `devices['iPad (gen 7)']`, `devices['iPhone 13']`, dark and light.
- Python: `python3 -c "import ast; ast.parse(open('agent/worker.py').read())"`; worker logic can be unit-tested by
  importing `agent.worker` and stubbing `_post`, `requests.get`, `API["health"]`.
- Syntax check the page's JS: extract each `<script>` and run `new Function(src)` in Node.

## 7b. Three run places (Dec 18)

- `cfg.via` is `cloud` | `studio` | `this`; `runOn()` → `cloud|studio|local`; `runPlaces()` lists what this device may use.
- **Cloud** = the Studio-device protocol on a one-job GitHub Actions machine. The dashboard posts the job on the team
  relay addressed to `cloud-<job id>` and dispatches `.github/workflows/cloud-run.yml` (input `job`). `agent/cloud.py`
  signs the CLIs in from repo secrets (`STUDIO_CHANNEL`, `STUDIO_GH_KEY`, `STUDIO_AI`, `STUDIO_HOME`, `GDRIVE_*`), runs
  that one job with the normal runner code, and sends results back on the relay (big files as git blobs).
- `config/cloud.json {on}` switches the Cloud on for everyone (`cloudLoad()`); missing/off → everyone falls back to Studio.
- Admin → Run places → Cloud: "Set up / update the cloud" seals the secrets in the browser (libsodium from jsdelivr,
  `cloudSecrets()`) and writes `config/cloud.json`; the access key needs Contents + Actions + Secrets read/write.
  Saving AI accounts later re-pushes `STUDIO_AI` automatically (`cloudAiSync`).
- Tests: `/home/claude/sbtest/cloudui.py cloud|studio [device]` (fake relay `fakerelay.py`, fake GitHub `fakegh.py`,
  `cloudlaunch.py`, `studiolaunch.py`) run SB Ads with the check → Render → video. `settings_ui.py` checks Settings,
  admin, passcode, brand names and themes on desktop / iPad / iPhone. Runner-mock UI tests use a desktop user agent at
  phone sizes, because a real phone can't pick "This computer".
- Security trade-off the user chose: a 6-digit passcode protects `config/access.json` and `config/ai.json` in a
  PUBLIC repo — it can be brute-forced offline. Cloud AI logins live in repo secrets, not in public files.

- **This computer setup (Settings, everyone on a computer):** the setup card is always shown on desktop. The first paste
  installs everything and writes `~/.creator-studio/installed`; any later paste (another browser, re-pair) only saves the
  new pairing token and starts the runner if it's off — seconds, nothing reinstalled (`STUDIO_FULL=1` forces a full run).
  Every browser keeps its own token: `runner-tokens` (one per line, 12 kept) is accepted by `_authed` (runner 1.39).

- **Tool links + new tabs:** each tool has its own link on the site page: `…/branding#thumbnails`, `#b-roll`,
  `#editing-studio`, `#script`, `#compressor`, `#captions`, `#runs`. The dashboard sits in a same-origin srcdoc frame, so
  it reads/writes the site page's address (`HOSTWIN`, `hostMark`). Sidebar items and Home cards open the tool in a new
  browser tab (`openTool`; falls back to the same tab if pop-ups are blocked). Buttons inside tools (e.g. "send to
  Editing Studio") stay in the same tab because they carry in-memory state.
- **Live status line** under every tool heading (`runLiveHTML`, every 3 s): where work runs and whether it's live and
  taking requests (busy / in line / offline / not set up, with Start the runner / Set up / Change).

- **Plan usage ("Left" in the credits card):** read from the plan's live usage meter
  (`GET https://api.anthropic.com/api/oauth/usage`, header `anthropic-beta: oauth-2025-04-20`, the same numbers as the
  app's usage panel) with the selected AI account's token, else this computer's own login (credentials file / macOS
  Keychain). `claude -p /usage` is no longer used: in print mode the AI answered it with made-up numbers.
  Old guessed values (`source` ≠ `plan`) are ignored by the dashboard. Refreshed at most once a minute (runner 1.40).

## 8. Known loose ends

1. Replace the `ADM_DEFAULT` salt containing "flexi" once the admin sets a new secret word.
2. Offer to delete the unused workflows (`thumbnail.yml`, `broll.yml`, `script.yml`) and the dead cloud branches left
   in JS (e.g. `providerData` cloud branch, `loadRuns` cloud path).
3. Confirm with the user that team caption results now reach the sender's dashboard (section 5).
4. The B-roll Lab is meant to be rebuilt feature by feature with the user. The last open question was
   "which feature should come back first?". Removed code is in git history (commit `19ff4c4` and before).
5. The CSS layering is heavy. A consolidation pass (one theme file's worth of rules) would make future changes safer.
6. The old caption-editor test pattern stopped matching the current UI. The editor itself works, but it wasn't screenshot-tested after the restyle.
7. Removed UI (limits, Drive, gateway, access requests) may be asked for again; restore from history.
8. The Cloud hasn't run on real GitHub machines yet: the admin must press Set up once, then run one real job.
9. SB Ads hasn't run on a real Mac with the real Claude Code yet: the first real ad is the real test. Watch the plan
   step's length (timeout 90 min, 160 turns) and whether Claude follows the "no stops" instruction.

## 9. localStorage keys (browser state)

`fsa_cfg` (mode, via, token, runner pairing, team Drive…), `fsa_unlock` (passcode session), `fsa_theme`, `fsa_proj`
(projects), `fsa_tr2` + `fsa_trr2_*` (captions jobs + results), `fsa_sjobs` (Studio jobs), `fsa_team` (team feed),
`fsa_ced_tpls` + `fsa_tpl_seen` (caption templates), `fsa_live` (thumbnail run), `fsa_br_mode` (B-roll mode), `fsa_out_*`, `fsa_grant`/`fsa_req`
(guest access), `fsa_admcfg`/`fsa_admin` (admin), `fsa_dev`/`fsa_who` (device id/name), `fsa_errlog`, `fsa_fx`, `fsa_booted`.

## Dec 19: HeyGen replaces Google Flow (runner 1.41)
- Admin **Test key** calls HeyGen straight from the browser (`GET api.heygen.com/v3/users/me`, CORS allowed for the site; `hgCredits()` picks the credit number), the runner's `/heygen/check` is only a fallback.
- `agent/heygen_gen.py`: `generate(kind, prompt, out_dir, refs, aspect, seconds)` runs `npx hyperframes@0.10.49 media-use
  generate` with `HEYGEN_API_KEY` (+ `NODE_USE_ENV_PROXY=1`); `status()`, `check_key()` (GET api.heygen.com
  `/v2/user/remaining_quota`). Errors mapped: 401 key, 402 credits, 429 busy. Key from env or `~/.creator-studio/heygen.key`.
- Thumbnails engine `heygen` (old `flow` value migrates); B-roll body `engine:'heygen', clips:N` → `shots[i].clip`.
  Runner endpoints `/heygen/key`, `/heygen/check`; `/flow/*` removed; `/health` + worker hello carry `heygen:{ok,why}`;
  the studio worker refuses HeyGen jobs when its key is missing. Cloud: `HEYGEN_API_KEY` secret in cloud-run.yml.
- Dashboard: Admin → AI accounts → HeyGen card (`#admHg*`, saves into access.json `hg`), `hgToRunner()`, `hgWhy()`.
  All Flow credit chips/cards and Settings Flow block are gone. Not yet tried against a real HeyGen account.
- **Dec 19, WebGL fix:** each tool opening in its own tab meant ~5 WebGL contexts per tab; Chrome keeps ~16 in all and
  kills the oldest, which left a white wallpaper (`fx-gl` still on over a dead canvas) and a broken-canvas icon for the
  logo ball. Now the wallpaper (`glUp`/`glDown`) and every AI ball (`ball.up`/`ball.down`) give their contexts back
  when the tab is hidden (and a ball after 8 s off screen), rebuild on a fresh canvas when shown, and fall back to the
  CSS wallpaper / `.nogl` ball when lost. Ball pointer handlers sit on the wrapper so the canvas can be swapped.
- **Dec 19, one tab per tool:** each tab names its (top) window `cs-tool-<slug>` (`nameTab`, kept in step by `go()`);
  `openTool` calls `window.open('', name)` first, so a tool that already has a tab is brought forward without a
  reload, and only a fresh `about:blank` gets navigated. Works for tabs opened from the dashboard (same browsing
  group); a tab the user opened by hand from the address bar can't be found that way.
- **Dec 20, skills per feature:** `SK_TOOLS` now has `edit` (Editing Studio). `aiStamp` sends `skFor('edit')` for every
  Editing Studio run (Reels, SB Ads, skill options; the option's own skill is left out of the list), and the runner
  passes them to SB Ads / skill edits too. With 2+ skills `cli_ai.with_skills` tells the AI to read all and combine them.
  Each tool's run settings list the skills it reads. New skill `skills/presenter-ads` (BUILDER-style presenter ads,
  Editing Studio option "Presenter ads"; brand name taken out of its title/description, the folder path in it kept).
- **Dec 20, full GitHub access for admins:** Admin → Security → *Full GitHub access for every admin*. The admin's
  full fine-grained key is AES-GCM encrypted with the secret word (PBKDF2-SHA256 600k, own salt) in
  `config/admin-key.json`; `admUnlock(word)` → `admKeyOpen` puts it in `ADMK.tok` (sessionStorage, dropped on Lock /
  15 min idle). `ghTok()` = admin key during an admin session, else the team key; every GitHub call uses it. The team
  access file and runners still only get the run-only `cfg.token`. Needs a secret word of 12+ characters (the repo is
  public, the word is the only lock); changing the word re-encrypts the key.
- **Dec 20, tabs in sync + run popup:** the AI ball's run list (`.ab-pop`) now lives on `<body>`, `position:fixed`,
  placed by `placePop()` next to its ball and kept inside the window (cards and the sidebar used to cut it off).
  All tabs share runs: `jMerge()` folds the stored journal into memory in place on every `storage` event and before
  every `jSave()`; a tab keeps its own running records (`JMINE`), deletions are remembered (`JGONE`). Projects sync
  the same way (each tab keeps its own `run` flags and active project). So a run started in one tab shows in every
  tab's ball, running list, live dock and Runs page within a second.
- **Dec 20, SB Ads "Invalid HyperFrames plugin release":** `sb_ads.py` picked the newest `plugin-cli.mjs` under
  ~/.claude/plugins, which on the Mac was Claude Code's *synced* copy whose manifest HyperFrames' launcher rejects.
  Now each copy's manifest is checked like the launcher does (`_hf_launcher_ok`); a launcher that still refuses is
  remembered (`BAD_HF`) and the call is retried once with the regular HyperFrames (HYPERFRAMES_BIN / npx).
  Worker relay errors are explained in plain words (`worker.relay_why`: certificate / DNS / timeout / refused / proxy).
- **Dec 20, AI debugger:** every error (errHTML blocks, error toasts, and so every coded red line via its chip) has
  **Analyze** and **Debug & fix** (`dbgButtons`, `DBG.errs`). Admin → Security → *AI debugger* picks one Claude account
  (`AI.debug`, saved in the encrypted `config/ai.json`). `dbgOpen` sends `/run/debug` {mode, error, context (page, run
  place, versions, recent errors, the matching Runs record's last steps), debug_account, job} through `runLocalJob`.
  Runner: `agent/debug.py` (analyze = Read/Grep/Glob only; fix = + Edit/Write/Bash, never secrets/push/media),
  `start_debug` in local_server (skips RUN_LOCK, Claude models only, falls back to the computer's own login with a
  note). Fix runs only on this computer's runner; a Studio device only analyzes teammates' errors; guests can't use it.
- **Dec 20, Your check editor size + caption look:** the review header has Normal / Wide (the clip column folds away)
  / Full screen (`.erv-full` fixed over the window, real fullscreen where the browser allows; Esc leaves) and a
  Preview width slider (`--erv-pw`), remembered in `fsa_erv_size` / `fsa_erv_pw`. "Finalize · back to the edit" in
  the caption editor now keeps the style and word times (`RV.capStyle`, `RV.capCues`); the review preview paints them
  with `capPaint`, and Render sends `caption_pack` (= `cedPack`, the Export pack). Runner: `review.take_caption_pack`
  turns the builder's own captions off (SB Ads `options.captions`, Reels `caption:false` / paroll text) and
  `review.burn_caption_pack` burns the pack onto the final video with `caption_export` (Playwright + FFmpeg).
- **Dec 20, runs side by side (runner 1.42):** `RUN_LOCK` is gone. `RUN_SLOTS` (STUDIO_PARALLEL, default 3) lets
  several runs work at once; more wait as "queued" instead of a 409. Captions keep CAP_SLOTS, the debugger never
  waits. A job's AI provider / model / effort now live on its thread (`cli_ai.set_job_ai`, `job_provider/model/effort`),
  not in os.environ; `cli_ai.carry(fn)` hands them (plus account, stop switch, skills, call log) to helper threads
  (designer's ThreadPoolExecutor). `busy` = every slot taken (`runner_busy()`). The Studio worker runs up to PARALLEL
  team jobs (`worker.RUNS`), routes review/cancel by request id, and claims the next job when a slot frees.
  `/jobs/active?kind=` picks the right live job when several run.
- **Dec 20, Share project:** a "Share project" button (project bar + next to an edit's result) makes a read-only link:
  the script, shot list, covers and edits (preview video, "Check before posting", scene list, contact sheet), encrypted
  in the browser with a fresh AES-GCM key and stored as git blobs (`ghUpload`: team key or gateway); anchored on the
  `shares` branch when the key may write. Link `<site>#share=<manifest sha>.<key>` — the key never leaves the link.
  `SHARE0` is read at load; `shareView()` hides the app and renders the view (no passcode).
- **Dec 21, only the picked AI (runner 1.43):** HARD RULE — a run uses only the AI picked in Build with. `picked_ai()`
  (account's AI, else the sent provider) and `need_ai()` in local_server; Captions, SB Ads, skill edits and Reels now run
  on that provider/account (they were hard-wired to Claude on the computer's own login). `cli_ai.claude_tools` follows
  the job's provider: Claude on the bound account, or `_cli_tools` (Codex `exec --sandbox danger-full-access` /
  Antigravity); (Captik was removed in 1.47.) Ready checks accept Claude Code
  or Codex; the Studio worker skips jobs whose picked AI it lacks. No fallback to any other AI anywhere.
- **Dec 21, no silent own-login fallback (runner 1.44):** a run (or the debugger) whose picked account isn't on the
  runner now gets 409 `need_accounts` instead of quietly using that computer's own Claude login; `runLocalJob` then
  runs `aiPush(true)` and retries once. `aiPush` sends the accounts to this computer's runner whatever the run place
  (it skipped Studio mode before, so the debugger fell back to the own login at its limit). Page errors now carry
  their function and line (`errWhere`).
- **Dec 21, team relay + phones (runner 1.45):** "can't reach" ≠ "busy": `teamPost` now says the relay is unreachable
  from this device (network / provider / Brave Shields) after ~30 s instead of blaming "too many messages". Admin →
  Run places → **Team relay** (ntfy.sh, ntfy.envs.net, or your own ntfy) with a send-and-read-back test; saved as
  `config/relay.json`; every dashboard reads it (`NTFY`, reloads once on change) and passes `relay` to its worker
  (`worker._use_relay`, also sets STUDIO_RELAY). Cloud workflows still use ntfy.sh. Phones (`AIB_LITE`): ~38%
  particles, dpr ≤1.5, ≤30 fps (≈12 when calm). Debug & fix is hidden where there's no runner (phones).
- **Dec 21, Firebase relay replaces ntfy (runner 1.46):** the team relay can now be the team's own Firebase Realtime
  Database (Admin → Run places → Team relay: setup steps, rules to paste, Test, Save → `config/relay.json`).
  Messages are children of `/r/<topic>` (server-timestamp push ids, time-ordered); files and messages over 60 KB are base64
  chunks under `/a/<topic>/<id>/<n>`. Dashboard: `relaySource()` (an EventSource stand-in that hands out the old ntfy-shaped
  `{id,time,event,message,attachment}`, attachments as blob: links), `relayPost`, `relayPut`, `relayTag` (cloud channels
  carry the relay as `fb~<host>~<topic>`: workflow `progress_channel` inputs and the `STUDIO_CHANNEL` secret). Runner:
  `agent/relay.py` (`post`/`put`/`fetch`/`listen`, `fbatt:` attachment links), used by worker, progress, script_style,
  drive_share, cloud; cloud-run.yml's failure step posts to Firebase too. The AI-connect commands post `{"m": …}` JSON.
  Old ntfy addresses still work until the admin saves a Firebase URL.
  Tests: fake Firebase REST + streaming server (TLS, chunked SSE) for Python and Playwright (Chromium with
  `--host-resolver-rules`, proxy env removed).
- **Dec 21, Captik removed (runner 1.47):** the user said Captik is dead for the team — removed from everywhere. Captions are
  transcribed only by the on-device speech model (faster-whisper), then the picked AI checks and verifies. Gone: the
  "Transcribe with" switch, `/mcp/refresh`, the runner's connector watch (`captic_check`, `cli_ai.mcp_servers` /
  `captic_server` / `captic_remote`), `claude_tools(own_login=)`, `ai_accounts.own_login`, `captic`/`mcp` health fields,
  and the Captik paths in `agent/transcribe.py`. Settings always send `engine: "claude"` (= speech model) so older runners
  still do the right thing. Don't bring Captik back.
- **Dec 21, copy buttons + Studio routing:** `copyFlash` keeps the button's size (icon/short buttons show a tick, longer
  ones "Copied ✓"); every copy button uses it. `.small-btn` never wraps, `.mini-btns` / `.panel-h` wrap, project steps
  size to their text on tablets. Layout scan (every page, Settings, Admin tabs, copied states, 4 devices × 2 themes):
  0 overflow/wrap issues. Studio routing: `primaryWorker` prefers an online Studio device; `studioTarget(tool, body)` skips
  a device without the picked AI (`wCanRun`) or offline, for an online one that can (`wAlternative`); `studioResend`
  hands a job that was sent twice and never taken to another capable device (note: "X didn't take it — sent it to Y").
  Seen live: a "Linux Studio" device held the Studio role and never took jobs, so the Mac Studio got nothing.
- **Dec 21, debugger Claude is debug-only (runner 1.48):** the account picked in Admin → Security as the AI debugger (or
  added there as `debugOnly`) is never a run's AI: `aiIsDebug` / `aiRunAccts`; `aiList()` (every picker, the current
  account, labels) leaves it out, so do `cloudAccts`, guest grants and requests. It shows only in Admin → AI accounts,
  tagged "AI debugger only". `aiPush` sends it to the runner with `debug: true`; `start_tool` refuses it for any feature
  (only `/run/debug` uses it). Admin → AI accounts buttons: the click handler now listens in `#adm` too.
- **Dec 21, runner never took Studio jobs on Firebase (runner 1.49):** `relay.listen` read the stream with requests'
  `iter_lines`, which waits for a whole chunk — against a stream that isn't chunked it never yields, so the worker said
  hello (POST works), looked online, and never saw a job ("X hadn't picked it up — sent it again"). Reproduced with a
  non-chunked fake (`fakefb_nc`): old code saw nothing, new `_lines()` (urllib3 `read1`, `Accept-Encoding: identity`)
  takes them. Runs synced to other devices keep their `toolName` (Editing Studio runs no longer show as "B-roll Lab").
- **Dec 21, "MAC STUDIO went offline" on Studio runs:** the browser held one EventSource per relay channel; on Firebase
  (HTTP/1.1) Chrome allows ~6 connections per host across all tabs, so with a few dashboard tabs a job's progress
  channel never connected and the run was declared offline after 90 s. `RelaySource` now polls
  (`/r/<topic>.json?orderBy="$key"&startAt=<last>&limitToFirst=200`, 1.5 s visible / 6 s hidden) instead of streaming.
  A run isn't declared offline while its device's hello still says it's running. End-to-end test (dashboard with 4 tabs
  → fake Firebase → real worker → progress back → done) passes.
- **Dec 21, Editing Studio: several skills at once (runner 1.50):** the mode row is now chips (`.ed-picks`): Reels on
  its own, or any number of skills. `BRA.picks` holds them; the lead (`BRA.mode = 'sk:<id>'`) is SB Ads when picked (its
  own pipeline), else the first. The others go as `also_skills`; `aiStamp` merges them into `skills` with the ones ticked
  in Admin → Skills (max 8), and the runner also reads `also_skills`. `with_skills` makes the AI read every SKILL.md
  and combine them. Run settings list the picked skills for the AI that's actually picked (not always Claude).
- **Dec 21, API keys in Admin → AI accounts:** "+ Claude API key" and "+ OpenAI API key" open a paste-only form
  (`AIC.on.apiOnly`, `aiApiHTML`): only sk-ant-api… / sk-… are accepted. They are ordinary AI accounts (runner already
  maps them to ANTHROPIC_API_KEY / OPENAI_API_KEY + CODEX_API_KEY), listed in every picker, and go to the cloud with
  `cloudAccts` — so with Cloud as the run place no computer has to stay awake.
- **Dec 21, "Your check" for every skill (runner 1.52):** the check panel is only for the person who started the edit
  (the run-sharing "Open the check" from 1.51 was reverted: the user's rule is each person sees their own run's panel,
  nobody else's). The real bug: general skills (Clip Ads, Presenter ads, …) never stopped for the check — only Reels and
  SB Ads did. Now with "Let me check the timeline first", `sbads.run_skill` runs in two AI phases: plan with the skill
  (writes review.json + RENDER.md, no final render) → `review.skill_payload` / `review.wait` → `review.skill_apply`
  writes review_answer.json (the person's timeline + captions, FINAL) → the AI applies it and renders. Steps:
  `SKILL_RV_STEPS`; the dashboard's `skSteps()` follows the check box. Caption-editor captions are burnt on after.
- **Dec 21, runs stuck "running" all day:** a dashboard reads 12 h of team messages on every load and `teamApply` marked
  each replayed run as seen *now*, so a run whose last message said "running" (phone tab closed / frozen before its
  last update) came back to life on every load. Now `seen` = the message's relay time; `remoteLive` also needs news
  in the last 2 h (`RUN_QUIET`), else Runs shows "No updates". `jSweep` (every minute) closes this device's own runs
  whose Studio/cloud job is over (after a minute's grace if a tab follows it) or, untracked, quiet for 6 h.
- **Dec 22, passcode off (user's explicit choice, warned twice: anyone with the link gets the team's GitHub key, AI
  accounts, and can push code the runners auto-update to):** Admin → Passcode → "Remove the passcode for everyone"
  (checks the typed code against config/access.json) writes `config/open.json` {code}; every dashboard's `openAuto`
  reads it and unlocks itself once a session (`fsa_open`), and `isUnlocked()` no longer expires while it's on. The key
  stays encrypted in access.json (no plaintext token in the repo). "Ask for a passcode again" deletes open.json.
- **Dec 22, Editing Studio blank after reopening + duplicate tabs:** `rzResume` runs before Editing Studio exists, so a
  running edit drew nothing and `brApplyMode` then skipped drawing (run.edit set). Now Editing Studio shows it when it
  loads, and `rzLaptop` → `rzEditUI` redraws the job's own steps, live log, status (and its check, as before) on the
  active project. Tabs: `window.open('', name)` only reaches related tabs; every tab now announces its tool on
  BroadcastChannel `cs-tabs` (`TABS`, `tabSay`); when the tool is open in a tab this one can't reach, `openTool` opens
  no new tab — that tab's title flashes "● Here" and this one offers "Open it here instead".
- **Dec 31, Clipping Studio (runner 1.54):** a new tool, page `clips` (`#clipping-studio`, sidebar 05, lime palette). One long
  video → choose how many best moments → edit each with a live preview → save as 1080×1920 MP4 Reels + `posts.csv`.
  - **Code:** `clipping-studio/src` (React + TypeScript), built with `cd clipping-studio && npm install && npm run build` into
    `clipping-studio/app.js` (about 1.2 MB, committed; never edit it by hand). `index.html` stays without a build step: it fetches
    `app.js` only when the page is first opened (`clpCode`: relative path, then the GitHub API, then the raw file) and mounts it
    in a **shadow root** on `#clpHost`, so the dashboard's `!important` CSS can't reach it. Colours come in through the
    dashboard's CSS variables; sizes use container queries. `npm test` checks the moment rules, `npm run check` the types.
  - **Bridge:** `CLP_BRIDGE` in `index.html` ↔ `src/bridge.ts`. The studio knows nothing else about the dashboard.
  - **In the browser:** reading the video, cutting, face framing, preview, export (mediabunny / WebCodecs; one `draw()` for the
    preview and the file, so they match). The video never leaves the device. Projects are saved in IndexedDB
    `creator-clipping-studio` (transcript, picks and edits, never the video).
  - **The AI:** `/run/clips` (`agent/clips.py`), actions `find` (sound → words + moments), `moments`, `post`, `spell`. Uses the
    same places and checks as Captions (`trTarget`) and only the AI picked in Build with. `find` sends the sound the same way
    Captions sends uploads (git blobs). Needs runner 1.54; `WORKER_MIN` is 1.54 so the Studio device updates itself.
    "This browser" is the other choice: speech model in the browser + simple rules, nothing sent, not an AI account.
  - Work done in the browser is on Runs too (`clpLog`, `noai`: not counted as an AI build). `CLP.stops` lets Runs stop it.
  - "Run it on" (Cloud / Studio device / This computer) under "The AI" is the same setting as Settings (`setRunOn`). `find` first asks
    the AI one tiny question (`clips.check_ai`), so a signed-out account fails in seconds. A closed or sleeping tab loses
    nothing: choosing the same video offers the run again (`clpEarlier` / `clpFollow`, from the job's channel, kept a day).
  - **Main speaker (user's rule: Saurabh Bhatnagar, CEO, is always the one highlighted):** `src/people.ts` asks once which faces are his and
    keeps the face prints in that browser only (`clipping-studio:speaker`, never sent). `framing.ts` frames every camera shot on him when he
    is in it; if only a guest is on screen it frames the guest. The name tag shows only on shots marked `main`. Matching is strict on
    purpose (`SAME`, `SURE`, `others`): no tag is better than a tag on the wrong person. The AI is told who he is and prefers his moments.
  - **Automatic edit, on by default:** `autoCuts` (um/uh, stumbles, repeated phrases; Hindi and "very very" doubling is kept), the AI's trim
    (`clips.tidy`, never numbers, negatives or conditions), pauses over 0.42 s, a small zoom at cuts (`punch`), even loudness on export.
    All cut words stay visible in Words and can be put back. Needs runner 1.54.
  - Saving needs Chrome or Edge on a computer. Posting to Instagram is not built.
- **Dec 31, "Cloud went offline" while it was still working (all remote tools):** the 90 s silence check compared with the clock, so a tab that
  slept or sat in the background called a healthy machine dead on waking. Now silence counts only up to what the page has actually read
  (`RelaySource.checkedAt`), and a quiet cloud job is checked with GitHub (`cloudAlive`) before it is given up.
