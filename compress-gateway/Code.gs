/**
 * Creator Studio — public Compressor gateway (Google Apps Script web app)
 * ---------------------------------------------------------------------
 * Lets ANYONE use the dashboard's Compressor without a team code, while the GitHub token stays here
 * (Script Properties), never in the browser. It can only do compressor things:
 *   ping      → is it connected?
 *   blob      → store one upload piece (≤ 8 MB) for a video from someone's computer
 *   dispatch  → start compress.yml (inputs checked: Drive links / uploaded pieces only, known settings only)
 *   findRun   → find the run for a job key (compress.yml only)
 *   run       → status of one compress.yml run
 *   cancel    → cancel one compress.yml run
 *   setToken  → admin connects a GitHub token (accepted only if it can push to the repo)
 * Thumbnails, B-roll and Script Studio are NOT reachable through here — they still need the team code.
 *
 * Deploy: Deploy → New deployment → Web app · Execute as: Me · Who has access: Anyone.
 */
const REPO = 'Sarthak-B/branding-team-workflow';
const WF = 'compress.yml';
const API = 'https://api.github.com/repos/' + REPO;
const SETTINGS_KEYS = ['mode', 'target', 'unit', 'quality', 'resolution', 'fps', 'codec', 'audio_kbps', 'speed', 'profile', 'browse', 'hw'];

function doGet(e) { return reply_(handle_(e && e.parameter ? e.parameter : {})); }
function doPost(e) {
  let body = {};
  try { body = JSON.parse((e && e.postData && e.postData.contents) || '{}'); } catch (err) { return reply_({ ok: false, error: 'Bad request' }); }
  return reply_(handle_(body));
}
function reply_(obj) { return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON); }

function handle_(b) {
  try {
    switch (String(b.action || 'ping')) {
      case 'ping': return { ok: true, ready: !!token_() };
      case 'dispatch': return dispatch_(b.inputs || {});
      case 'blob': return blob_(String(b.content || ''));
      case 'findRun': return findRun_(String(b.key || ''), Number(b.since) || 0);
      case 'run': return run_(String(b.id || ''));
      case 'cancel': return cancel_(String(b.id || ''));
      case 'setToken': return setToken_(String(b.token || ''));
      default: return { ok: false, error: 'Unknown action' };
    }
  } catch (err) {
    return { ok: false, error: String(err && err.message || err).slice(0, 300) };
  }
}

function token_() { return PropertiesService.getScriptProperties().getProperty('GH_TOKEN') || ''; }

function gh_(path, method, payload) {
  const t = token_();
  if (!t) throw new Error('The public compressor isn’t connected yet — the admin connects it in Admin settings.');
  const opt = { method: method || 'get', muteHttpExceptions: true, headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' } };
  if (payload) { opt.contentType = 'application/json'; opt.payload = JSON.stringify(payload); }
  const r = UrlFetchApp.fetch(API + path, opt);
  const code = r.getResponseCode(), txt = r.getContentText();
  let json = null; try { json = txt ? JSON.parse(txt) : null; } catch (e) {}
  return { code: code, json: json };
}

/* ---- rate limits: protect the team's GitHub minutes ---- */
function limit_(name, max, secs) {
  const c = CacheService.getScriptCache(), k = 'rl:' + name;
  const n = Number(c.get(k) || 0);
  if (n >= max) throw new Error('The compressor is busy right now — try again in a few minutes.');
  c.put(k, String(n + 1), secs);
}

function cleanSource_(s) {
  const lines = String(s || '').split(/[\s,]+/).filter(Boolean);
  if (!lines.length || lines.length > 100) throw new Error('Paste 1–100 Google Drive links.');
  lines.forEach(function (l) {
    if (/^ghup:[A-Za-z0-9_\-]{10,40000}$/.test(l)) return;   // a video uploaded through blob_ (name, size, piece ids)
    if (!/^https:\/\/(drive|docs)\.google\.com\/[A-Za-z0-9_\-\/?=&.%#:]+$/.test(l) || l.length > 400) throw new Error('Only Google Drive links or uploaded videos can be compressed.');
  });
  return lines.join('\n');
}

function dispatch_(inp) {
  const source = cleanSource_(inp.source);
  const output = String(inp.output || '');
  if (output && !/^https:\/\/drive\.google\.com\/[A-Za-z0-9_\-\/?=&.%#:]+$/.test(output)) throw new Error('The output must be a Google Drive folder link.');
  let st = {};
  try { st = JSON.parse(String(inp.settings || '{}')); } catch (e) { throw new Error('Bad settings'); }
  const clean = {};
  SETTINGS_KEYS.forEach(function (k) { if (st[k] !== undefined && (typeof st[k] === 'string' || typeof st[k] === 'number' || typeof st[k] === 'boolean')) clean[k] = typeof st[k] === 'string' ? st[k].slice(0, 20) : st[k]; });
  if (!clean.browse) clean.public = true;   // results get an 'anyone with the link' share so the person can open them
  const ch = String(inp.progress_channel || ''), key = String(inp.job_key || '');
  if (!/^ff[a-z0-9]{6,40}$/.test(ch)) throw new Error('Bad progress channel');
  if (!/^[a-z0-9]{4,40}$/.test(key)) throw new Error('Bad job key');
  limit_('min', clean.browse ? 12 : 6, 60);
  limit_('hour', 60, 3600);
  const r = gh_('/actions/workflows/' + WF + '/dispatches', 'post', { ref: 'main', inputs: { source: source, output: output, settings: JSON.stringify(clean), progress_channel: ch, job_key: key } });
  if (r.code !== 204) throw new Error('GitHub refused the run (' + r.code + ').');
  return { ok: true, status: 204 };
}

/* one upload piece (base64, at most 8 MB) → a git blob the cloud machine joins back into the video */
function blob_(b64) {
  if (!b64 || b64.length > 11200000 || !/^[A-Za-z0-9+\/=\s]+$/.test(b64.slice(0, 2000))) throw new Error('Upload pieces must be under 8 MB.');
  limit_('blobmin', 90, 60);
  limit_('blobhour', 1500, 3600);
  const r = gh_('/git/blobs', 'post', { content: b64, encoding: 'base64' });
  if (r.code !== 201 || !r.json || !/^[0-9a-f]{40}$/.test(r.json.sha || '')) throw new Error('GitHub refused the upload (' + r.code + ').');
  return { ok: true, sha: r.json.sha };
}

function slimRun_(x) { return { id: x.id, status: x.status, conclusion: x.conclusion, name: x.name || x.display_title, html_url: x.html_url, created_at: x.created_at }; }

function findRun_(key, since) {
  if (!/^[a-z0-9]{4,40}$/.test(key)) throw new Error('Bad job key');
  const after = new Date((since || Date.now()) - 120000).toISOString();
  const r = gh_('/actions/workflows/' + WF + '/runs?event=workflow_dispatch&per_page=15&created=%3E%3D' + encodeURIComponent(after));
  const runs = (r.json && r.json.workflow_runs) || [];
  const hit = runs.filter(function (x) { return String(x.name || x.display_title || '').indexOf(key) >= 0; })[0];
  return { ok: true, run: hit ? slimRun_(hit) : null };
}

function compressRun_(id) {
  if (!/^\d{5,20}$/.test(id)) throw new Error('Bad run id');
  const r = gh_('/actions/runs/' + id);
  if (r.code !== 200 || !r.json) throw new Error('Run not found');
  if (String(r.json.path || '').indexOf(WF) < 0) throw new Error('Not a compressor run');
  return r.json;
}
function run_(id) { return { ok: true, run: slimRun_(compressRun_(id)) }; }
function cancel_(id) {
  compressRun_(id);
  limit_('cancel', 30, 60);
  const r = gh_('/actions/runs/' + id + '/cancel', 'post');
  return { ok: r.code === 202 || r.code === 409, status: r.code };
}

function setToken_(t) {
  if (!/^(github_pat_|ghp_|gho_)[A-Za-z0-9_]{20,255}$/.test(t)) throw new Error('That isn’t a GitHub token.');
  limit_('settoken', 5, 600);
  const r = UrlFetchApp.fetch(API, { muteHttpExceptions: true, headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json' } });
  const j = JSON.parse(r.getContentText() || '{}');
  if (r.getResponseCode() !== 200 || !(j.permissions && (j.permissions.push || j.permissions.admin))) throw new Error('That token can’t run workflows in ' + REPO + '.');
  PropertiesService.getScriptProperties().setProperty('GH_TOKEN', t);
  return { ok: true, ready: true };
}
