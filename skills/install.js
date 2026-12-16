#!/usr/bin/env node
/* Install the team's skills for Claude Code and Codex (or any agent that reads SKILL.md folders). Needs Node 18+.
     Mac / Linux:  curl -fsSL https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/install.js | node - sb-ads
     Windows:      irm https://raw.githubusercontent.com/Sarthak-B/branding-team-workflow/main/skills/install.js | node - sb-ads
   By default a skill goes to ~/.claude/skills/<id> (Claude Code) and ~/.agents/skills/<id> (Codex).
   Options: --claude  only Claude Code · --codex  only Codex · --dir <folder>  somewhere else · --list  show the skills */
'use strict';
const REPO = 'Sarthak-B/branding-team-workflow';
const fs = require('fs'), path = require('path'), os = require('os'), crypto = require('crypto');

async function get(url, as){
  for (let k = 0; ; k++){
    try{
      const r = await fetch(url, {headers: {'User-Agent': 'creator-studio-skills'}});
      if (!r.ok) throw new Error(`${r.status} for ${url}`);
      return as === 'json' ? await r.json() : as === 'text' ? await r.text() : Buffer.from(await r.arrayBuffer());
    }catch(e){ if (k >= 2) throw e; await new Promise(f => setTimeout(f, 800 * (k + 1))); }
  }
}

(async () => {
  if (typeof fetch !== 'function') throw new Error('Node 18 or newer is needed (node --version).');
  const args = process.argv.slice(2), ids = [], dirs = [];
  let claude = true, codex = true, list = false;
  for (let i = 0; i < args.length; i++){
    const a = args[i];
    if (a === '--claude') codex = false;
    else if (a === '--codex') claude = false;
    else if (a === '--list') list = true;
    else if (a === '--dir') dirs.push(path.resolve(args[++i] || '.'));
    else if (/^[a-z0-9][a-z0-9-]{1,59}$/.test(a)) ids.push(a);
    else throw new Error(`Unknown option: ${a}`);
  }
  let ref = 'main';
  try{ const s = (await get(`https://api.github.com/repos/${REPO}/commits/main`, 'text')).trim(); const m = s.match(/"sha"\s*:\s*"([0-9a-f]{40})"/); if (m) ref = m[1]; }catch(_){}
  const raw = `https://raw.githubusercontent.com/${REPO}/${ref}/skills/`;
  const idx = await get(raw + 'index.json', 'json');
  if (list || !ids.length){
    console.log('Skills in ' + REPO + ':');
    for (const s of idx.skills) console.log(`  ${s.id.padEnd(22)} ${s.name}${s.on === false ? '  (off)' : ''}`);
    if (!ids.length) console.log('\nInstall one:  node install.js <id>   (add --claude or --codex for just one of them)');
    return;
  }
  if (!dirs.length){
    if (claude) dirs.push(path.join(os.homedir(), '.claude', 'skills'));
    if (codex) dirs.push(path.join(os.homedir(), '.agents', 'skills'));
  }
  for (const id of ids){
    const s = idx.skills.find(x => x.id === id);
    if (!s) throw new Error(`No skill called "${id}". Run with --list to see them.`);
    const files = (s.files || []).filter(f => !f.split('/').includes('..'));
    if (!files.includes('SKILL.md')) throw new Error(`${id} has no SKILL.md in the index.`);
    const got = [];
    for (const f of files){ got.push([f, await get(raw + id + '/' + f.split('/').map(encodeURIComponent).join('/'))]); process.stdout.write('.'); }
    process.stdout.write('\n');
    for (const base of dirs){
      const dst = path.join(base, id), tmp = dst + '.new-' + crypto.randomBytes(3).toString('hex');
      for (const [f, buf] of got){ const p = path.join(tmp, ...f.split('/')); fs.mkdirSync(path.dirname(p), {recursive: true}); fs.writeFileSync(p, buf); }
      fs.rmSync(dst, {recursive: true, force: true});
      fs.renameSync(tmp, dst);
      console.log(`✓ ${s.name} → ${dst}`);
    }
  }
  console.log('Done. Restart Claude Code / Codex if it was open, then ask for the skill by name.');
})().catch(e => { console.error('✗ ' + e.message); process.exit(1); });
