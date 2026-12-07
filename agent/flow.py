"""Google Flow (labs.google/flow) through the user's own Chrome — local runner only.

Flow has no public API. The runner starts Google Chrome with a separate profile (~/.flexi-studio/flow-chrome) and a
local debugging port; the user signs in to Google once in that window by hand. Afterwards the runner attaches to that
Chrome with Playwright to read the AI-credit balance, generate images (Nano Banana) and video clips (Veo), and
download the results. Every failure saves a screenshot + page HTML to ~/.flexi-studio/flow-debug so the selectors can
be tuned against the real page.
"""
from __future__ import annotations

import base64
import platform
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

from . import cli_ai, usage

FLOW_URL = "https://labs.google/fx/tools/flow"
PORT = 9333
HOME = Path.home() / ".flexi-studio"
PROFILE = HOME / "flow-chrome"
DEBUG = HOME / "flow-debug"
STATE = {"credits": None, "signed_in": None, "t": 0, "error": ""}


class FlowError(RuntimeError):
    pass


def chrome_path() -> str | None:
    if platform.system() == "Darwin":
        for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome")):
            if Path(p).exists():
                return p
    if platform.system() == "Windows":
        for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
            if Path(p).exists():
                return p
    return shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium")


def _port_open() -> bool:
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def launch(visible: bool = True):
    """Start the Flow Chrome window (once). Visible for sign-in; hidden for background work."""
    if _port_open():
        return
    exe = chrome_path()
    if not exe:
        raise FlowError("Google Chrome isn't installed on this computer — Flow needs it.")
    PROFILE.mkdir(parents=True, exist_ok=True)
    args = [exe, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
            "--no-first-run", "--no-default-browser-check", "--window-size=1400,950"]
    if not visible:
        args.append("--headless=new")
    subprocess.Popen(args + [FLOW_URL], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        if _port_open():
            return
        time.sleep(0.25)
    raise FlowError("Chrome didn't start for Flow.")


class _Session:
    """Attach Playwright to the Flow Chrome; one page per task."""
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        if not _port_open():
            launch(visible=False)
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        self.ctx = self.browser.contexts[0] if self.browser.contexts else self.browser.new_context()
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(20000)
        return self

    def __exit__(self, *a):
        try:
            self.page.close()
        except Exception:
            pass
        try:
            self.pw.stop()      # detaches; the Chrome window stays open
        except Exception:
            pass


def _debug(page, tag: str) -> str:
    DEBUG.mkdir(parents=True, exist_ok=True)
    stem = DEBUG / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}"
    try:
        page.screenshot(path=str(stem) + ".png", full_page=True)
        Path(str(stem) + ".html").write_text(page.content())
    except Exception:
        pass
    return str(stem) + ".png"


CREDIT_RE = [re.compile(r"([\d][\d,\.]*)\s*(?:AI\s*)?credits?\b", re.I), re.compile(r"credits?\s*[:·]?\s*([\d][\d,\.]*)", re.I)]


def _signed_out(text: str) -> bool:
    return bool(re.search(r"\bSign in\b|Create with Flow|Get started", text)) and not re.search(r"credit", text, re.I)


def _parse_credits(text: str):
    for rx in CREDIT_RE:
        m = rx.search(text)
        if m:
            try:
                return float(m.group(1).replace(",", ""))
            except ValueError:
                pass
    return None


def read_credits(page=None) -> dict:
    """Open Flow and read the AI-credit balance shown in the page (and its account menu if needed)."""
    def work(pg):
        pg.goto(FLOW_URL, wait_until="domcontentloaded")
        pg.wait_for_timeout(3500)
        text = pg.inner_text("body")
        credits = _parse_credits(text)
        if credits is None:
            for sel in ['[aria-label*="credit" i]', 'button:has-text("credits")', '[aria-label*="account" i]', 'img[alt*="profile" i]']:
                try:
                    pg.locator(sel).first.click(timeout=2500)
                    pg.wait_for_timeout(1200)
                    credits = _parse_credits(pg.inner_text("body"))
                    pg.keyboard.press("Escape")
                    if credits is not None:
                        break
                except Exception:
                    continue
        if "accounts.google.com" in pg.url:
            signed = False
        elif len(text.strip()) < 80:
            STATE.update(signed_in=None, credits=None, t=time.time(), error="Couldn't load Google Flow — check the internet connection")
            return dict(STATE)
        else:
            signed = not _signed_out(text)
        STATE.update(credits=credits, signed_in=signed, t=time.time(), error="" if signed else "Not signed in to Flow")
        if credits is not None:
            usage.set_quota("flow", balance=credits)
        elif signed:
            STATE["error"] = "Signed in, but the credit balance wasn't visible: " + _debug(pg, "credits")
        return dict(STATE)
    if page is not None:
        return work(page)
    with _Session() as s:
        return work(s.page)


def _click_text(page, patterns, timeout=2500) -> bool:
    for pat in patterns:
        for role in ("button", "menuitem", "option", "tab"):
            try:
                page.get_by_role(role, name=re.compile(pat, re.I)).first.click(timeout=timeout)
                return True
            except Exception:
                continue
        try:
            page.get_by_text(re.compile(pat, re.I)).first.click(timeout=timeout)
            return True
        except Exception:
            continue
    return False


MEDIA_JS = """(kind) => [...document.querySelectorAll(kind === 'video' ? 'video, video source' : 'img')]
  .map(e => ({src: e.currentSrc || e.src || '', w: e.naturalWidth || e.videoWidth || e.clientWidth || 0}))
  .filter(m => m.src && !m.src.startsWith('data:') && (kind === 'video' || m.w >= 300))
  .map(m => m.src)"""


def _download(page, src: str, dest: Path):
    if src.startswith("blob:"):
        b64 = page.evaluate("""async (u) => { const b = await (await fetch(u)).blob();
            return await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(b); }); }""", src)
        dest.write_bytes(base64.b64decode(b64))
    else:
        r = page.context.request.get(src, timeout=120000)
        if not r.ok:
            raise FlowError(f"Download failed ({r.status})")
        dest.write_bytes(r.body())


def generate(kind: str, prompt: str, out_dir: Path, refs: list[Path] | None = None, aspect: str = "9:16",
             name: str = "flow", log=print, wait_s: int = 420) -> Path:
    """Make one image ('image') or video clip ('video') in Flow and download it. Returns the file path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    with _Session() as s:
        pg = s.page
        before = read_credits(pg).get("credits")
        if STATE.get("signed_in") is False:
            raise FlowError("Flow isn't signed in. Dashboard → Settings → Google Flow → Connect, then sign in to Google.")
        cli_ai.check_cancel()
        try:
            _click_text(pg, [r"^new project$", r"new project"], timeout=4000)
            pg.wait_for_timeout(2500)
            # choose the mode
            want = [r"create image", r"text to image", r"^image$"] if kind == "image" else \
                   ([r"ingredients to video", r"frames to video"] if refs else [r"text to video"])
            if _click_text(pg, [r"text to video", r"create image", r"ingredients", r"frames to video", r"mode"], timeout=2500):
                pg.wait_for_timeout(600)
                _click_text(pg, want, timeout=2500)
            # aspect ratio (best effort; Flow keeps the last choice anyway)
            if _click_text(pg, [r"settings", r"tune"], timeout=1500):
                _click_text(pg, [re.escape(aspect), "portrait" if aspect == "9:16" else "landscape"], timeout=1500)
                pg.keyboard.press("Escape")
            # reference images
            if refs:
                inputs = pg.locator('input[type="file"]')
                if inputs.count() == 0:
                    _click_text(pg, [r"add", r"upload", r"ingredient", r"\+"], timeout=2000)
                    pg.wait_for_timeout(800)
                if inputs.count():
                    inputs.first.set_input_files([str(p) for p in refs[:3]])
                    pg.wait_for_timeout(4000)
            # prompt
            box = pg.locator('textarea, [contenteditable="true"]').last
            box.click()
            box.fill(prompt)
            seen = set(pg.evaluate(MEDIA_JS, kind))
            if not _click_text(pg, [r"^create$", r"generate", r"send", r"submit"], timeout=2000):
                box.press("Enter")
            log(f"Flow: {kind} requested — waiting for it to render…")
            t0 = time.time()
            new = []
            while time.time() - t0 < wait_s:
                cli_ai.check_cancel()
                pg.wait_for_timeout(4000)
                new = [m for m in pg.evaluate(MEDIA_JS, kind) if m not in seen]
                if new:
                    pg.wait_for_timeout(2500)
                    new = [m for m in pg.evaluate(MEDIA_JS, kind) if m not in seen] or new
                    break
                body = pg.inner_text("body")
                if re.search(r"not enough credits|out of credits|couldn.t generate|policy|try again later", body, re.I):
                    raise FlowError("Flow refused: " + re.search(r"[^\n]*(credits|generate|policy|try again)[^\n]*", body, re.I).group(0)[:160])
            if not new:
                raise FlowError(f"Flow didn't return a {kind} within {wait_s // 60} minutes")
            dest = out_dir / f"{name}.{'mp4' if kind == 'video' else 'png'}"
            _download(pg, new[0], dest)
        except cli_ai.Cancelled:
            raise
        except Exception as e:
            shot = _debug(pg, f"{kind}-fail")
            raise FlowError(f"{e} (screenshot: {shot})") from None
        after = read_credits(pg).get("credits")
        spent = (before - after) if (before is not None and after is not None) else 0
        usage.record("flow", credits=max(spent, 0), model="veo" if kind == "video" else "nano-banana", note=kind)
        log(f"Flow: {kind} saved as {dest.name}" + (f" · {spent:g} credits" if spent else ""))
        return dest
