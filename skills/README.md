# Skills

Instruction folders the Creator Studio AI reads before it works. Managed in the dashboard (Settings → Skills): this file and index.json are rewritten on every change.

Any Claude or GPT can use one: give it the SKILL.md link and say “read this skill and follow it”. To install one for Claude Code (~/.claude/skills) and Codex (~/.agents/skills), with Node.js:

```
curl -fsSL https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/install.js | node - <id>
```

| Skill | id | What it does | Link |
|---|---|---|---|
| SB Ads | `sb-ads` | Turns a raw talking clip plus real assets into a finished 9:16 workshop / demo ad in the style of the two SB reference ads: split-screen hook, speaker in a green circle over a phone demo, word-timed tags and icons, real proof footage, a LIVE WORKSHOP scene, karaoke captions and a REGISTER NOW ending. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/sb-ads/SKILL.md) |
| B-roll pack — editing styles & craft rules | `broll-pack` | Analyses the context, script and captions, picks the style (retention scenes, premium talking-head, square fast cut, podcast clipper, tutorial explainer) and plans B-roll that shows exactly what is said. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/broll-pack/SKILL.md) |
| Video director — B-roll from context (GPT) | `saas-video-director` | Reads the creator’s prompt, script and captions, then plans B-roll, motion graphics and shot prompts from all of it. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/saas-video-director/SKILL.md) |
| Viral video editor | `viral-video-editor` | The editing playbook for video edits (Kallaway, premium talking-head, podcast clips). | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/viral-video-editor/SKILL.md) |
| Presenter ads — BUILDER style | `presenter-ads` | Edits vertical presenter ads in the BUILDER style: dimensional phone demos, lime highlights, feature icon grids, split screens, live-demo and REGISTER NOW endings, caption-free Reel exports. Also studies new visual references for the style. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/presenter-ads/SKILL.md) |
| Clip Ads | `clip-ads` | Edit short-form ads, talking-head reels, podcast clips and product explainers in the clip_ads style. Use for speech-timed motion graphics, cuts, punch-ins, smooth slides, kinetic captions, animated proofs and Kallaway-style breakdowns, or to plan and critique those edits. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/clip-ads/SKILL.md) |
| SB_ADS_GPT IMPROV | `reel-production-team` | Plan, build, or audit animation-heavy talking-head reels and SaaS ads using the BUILDER_2 production roles, Kallaway-style scene choreography, presenter compositing, sound design and technical sanity checks. Use for a coordinated reel production pass, a motion breakdown, or final reel QA. | [SKILL.md](https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/reel-production-team/SKILL.md) |
