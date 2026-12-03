# branding-team-workflow

Flexi Studio Agent — the FlexiFunnels branding team's content automation dashboard, powered by GitHub Actions.

| Generator | Workflow | What it does |
|---|---|---|
| Thumbnail | `.github/workflows/thumbnail.yml` | Pinterest references + SB reference (from one Drive project) → on-brand YouTube thumbnails |
| B-roll | `.github/workflows/broll.yml` | Script → timed shot list with AI prompts / stock search terms |
| Script | `.github/workflows/script.yml` | Topic → hook-first script in FlexiFunnels tone |

## Dashboard

Open `index.html` in a desktop browser. It starts in **Demo mode** (runs are simulated in the browser).

To trigger the real workflows, click **Connections & settings**, turn on **Live mode** and enter:

- Owner: `Sarthak-B`
- Repository: `branding-team-workflow`
- Branch: `main`
- A fine-grained personal access token scoped to **only this repo** with **Actions: Read and write**. It is stored only in your browser. Never commit it or share it.

## Hosting on FlexiFunnels (auto-updates from GitHub)

Paste the full contents of `embed.html` into a FlexiFunnels custom HTML/code element **once**.
On every page load it fetches the latest `index.html` from `main` and runs it in an isolated frame, so:

- Push to GitHub → the FlexiFunnels page shows the new version on the next refresh. No re-pasting.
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

| Name | Used for |
|---|---|
| `GROQ_API_KEY` | Vision and text generation |
| `GDRIVE_SA_JSON` | Google Drive service-account key (full JSON) |

## Status

- [x] Dashboard (demo + live dispatch)
- [x] Workflow scaffolds that accept the dashboard inputs
- [ ] Thumbnail pipeline (Drive → Groq vision → rembg → HTML compose → Playwright → Drive)
- [ ] B-roll pipeline (Groq)
- [ ] Script pipeline (Groq)

## Security notes

This repo can be public. Keys live only in Actions secrets. Workflows never print Drive links or file contents to the logs, and outputs go to Drive, not to public run artifacts.
