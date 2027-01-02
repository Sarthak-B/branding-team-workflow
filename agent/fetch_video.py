"""Clipping Studio → "Paste a link": one video from YouTube, Google Drive, Vimeo, Loom, Dropbox, a direct file… → a file the
browser can open and cut.

get(body) returns {"video": {...}} or, when the link holds several videos (a playlist, a Drive folder), {"choices": [...]}.
On this computer the file stays here and the browser reads it from the runner. Anywhere else it goes back in pieces, as git
blobs, the same way the dashboard's own uploads travel, but locked (AES-GCM): the repo is public and the video may not be.
The key goes only into the answer on the run's private channel.

The cloud machine's log is public: never log a link, a name or a title here, only progress.
"""
from __future__ import annotations
import base64
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

import requests

from . import cli_ai

HOME = Path.home() / ".creator-studio" / "links"
KEEP_H = 48
PIECE = 32 * 1024 * 1024
BIG = 3 * 1024 ** 3                # more than this is made smaller first: every byte travels to the browser
UA = {"User-Agent": "Mozilla/5.0 (compatible; CreatorStudio/1.0)"}
VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mts", ".m2ts", ".ts", ".wmv", ".flv", ".mpg", ".mpeg", ".3gp"}
YT = re.compile(r"(^|\.)(youtube\.com|youtu\.be|youtube-nocookie\.com)$", re.I)
GD = re.compile(r"(^|\.)(drive|docs)\.google\.com$", re.I)


class LinkError(RuntimeError):
    pass


def _host(link: str) -> str:
    return (urlsplit(link).hostname or "").lower()


def clean(link) -> str:
    link = str(link or "").strip().strip("<>\"'")
    if link and "://" not in link and re.match(r"[\w-]+(\.[\w-]+)+/", link):
        link = "https://" + link
    u = urlsplit(link)
    if u.scheme not in ("http", "https") or not u.hostname or re.search(r"\s", link) or len(link) > 2000:
        raise LinkError("That isn't a web link. Copy the whole link, starting with https://")
    return link


def public(link: str):
    """A teammate's link runs on someone's computer: it may only reach the internet, never that computer or its office network."""
    if os.environ.get("LINKS_ALLOW_LOCAL") == "1":      # tests only
        return
    try:
        ips = {x[4][0] for x in socket.getaddrinfo(_host(link), None)}
    except OSError:
        raise LinkError("That website can't be found. Check the link.")
    if any(not ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips):
        raise LinkError("That link points inside a private network, not to a public website.")


def direct(link: str) -> str:
    """Share pages that have a plain download address."""
    u, q = urlsplit(link), dict(parse_qsl(urlsplit(link).query))
    if _host(link).endswith("dropbox.com"):
        q.pop("raw", None); q["dl"] = "1"
    elif _host(link).endswith("sharepoint.com"):
        q["download"] = "1"
    else:
        return link
    return urlunsplit(u._replace(query=urlencode(q)))


def _open(link: str, headers=None):
    """GET following redirects by hand, so every hop is checked."""
    for _ in range(8):
        public(link)
        r = requests.get(link, headers={**UA, **(headers or {})}, stream=True, timeout=(15, 60), allow_redirects=False)
        if r.is_redirect or r.status_code in (301, 302, 303, 307, 308):
            to = r.headers.get("Location") or ""
            r.close()
            link = clean(urljoin(link, to))
            continue
        return r
    raise LinkError("That link keeps redirecting and never reaches a video.")


def _name(title: str, ext: str = ".mp4") -> str:
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(title or ""))
    t = re.sub(r"\s+", " ", t).strip(" .")[:110].strip() or "Video"
    return t + ext


def _progress(log):
    last = {"p": -10, "t": 0.0}

    def say(done: float, total: float, what: str = "downloading the video"):
        cli_ai.check_cancel()
        p = int(done * 100 / total) if total else -1
        now = time.time()
        if total and (p >= last["p"] + 5 or p < last["p"]) and now - last["t"] > 1:
            last.update(p=p, t=now)
            log(f"{what} · {min(p, 100)}% of {total / 1e6:.0f} MB" if total > 1000 else f"{what} · {min(p, 100)}%")
        elif not total and now - last["t"] > 8:
            last["t"] = now
            log(f"{what} · {done / 1e6:.0f} MB so far")
    return say


def _save(r, dest: Path, log) -> Path:
    total, done, say = int(r.headers.get("Content-Length") or 0), 0, _progress(log)
    with open(dest, "wb") as fh:
        for chunk in r.iter_content(1024 * 1024):
            fh.write(chunk)
            done += len(chunk)
            say(done, total)
    if total and done < total and not r.headers.get("Content-Encoding"):
        raise LinkError("The download stopped halfway. Try again.")
    return dest


# ------------------------------------------------------------------ Google Drive
def drive(link: str, work: Path, log):
    from . import drive_live
    try:
        found = drive_live.list_link(link)
    except drive_live.LiveError as e:
        if "isn't a video" in str(e):
            raise LinkError("That Drive link isn't a video.")
        return None                       # not shared with the team's Drive: it may still be open to everyone with the link
    except Exception:
        return None                       # no Drive connected here
    if not found:
        raise LinkError("There are no videos in that Drive folder.")
    if "/folders/" in link or len(found) > 1:
        if len(found) > 1:
            return {"choices": [{"title": f["name"], "link": f"https://drive.google.com/file/d/{f['id']}/view", "dur": f.get("dur") or 0} for f in found[:200]], "total": len(found)}
    f = found[0]
    with requests.get(drive_live.media_url(f["id"]), headers=drive_live._auth(), stream=True, timeout=(15, 120)) as r:
        if r.status_code == 403:
            raise LinkError("Google Drive won't let this video be downloaded: its owner switched downloading off, or its limit for today is used up.")
        r.raise_for_status()
        ext = Path(f["name"]).suffix.lower() or ".mp4"
        return _save(r, work / ("in" + ext), log), Path(f["name"]).stem


# ------------------------------------------------------------------ every other site (yt-dlp)
def _ytdlp(args: list[str], on_line=None) -> tuple[int, str, str]:
    cmd = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-warnings", "--js-runtimes", "node", "--socket-timeout", "30", "--retries", "5", *args]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", start_new_session=os.name != "nt")
    err: list[str] = []
    t = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
    t.start()
    def kill():
        if os.name != "nt":
            try:
                os.killpg(p.pid, 9)
                return
            except OSError:
                pass
        p.kill()

    out: list[str] = []
    rd = threading.Thread(target=lambda: [(out.append(x), on_line and on_line(x)) for x in p.stdout], daemon=True)
    rd.start()
    try:
        while p.poll() is None:
            if cli_ai.CANCEL.is_set():
                kill()
                raise cli_ai.Cancelled("Stopped by you")
            time.sleep(.3)
    finally:
        if p.poll() is None:
            kill()
    rd.join(10); t.join(5)
    return p.returncode, "".join(out), "".join(err)


def why(err: str, link: str) -> str:
    """The site's refusal in plain words."""
    e, yt = err.lower(), bool(YT.search(_host(link)))
    if "not a bot" in e or ("429" in e and yt):
        return ("YouTube doesn't let this machine download videos. Run YouTube links on This computer or the Studio device. "
                "If it's your own video, YouTube Studio → Content → Download gives you the file to drop in.")
    if "private" in e or "members-only" in e or "join this channel" in e:
        return "That video is private or for members only, so it can't be fetched. Download it where you're signed in, then drop the file in."
    if "log in" in e or "login" in e or "logged-in" in e or "logged in" in e or "sign in" in e or "cookies" in e or "password" in e:
        return "That site only shows this video to people who are signed in, so it can't be fetched. Download it there, then drop the file in."
    if "drm" in e:
        return "That video is copy-protected, so it can't be fetched."
    if "not available in your country" in e or "geo" in e:
        return "That video isn't available in the country this machine is in. Try it on This computer."
    if "unavailable" in e or "removed" in e or "404" in e or "does not exist" in e:
        return "That video isn't available. It may have been removed, or the link may be wrong."
    if "unsupported url" in e or "no video" in e:
        return "No video was found on that page. Open the video itself and copy its link."
    if "no module named" in e:
        return "This computer's runner needs an update before it can fetch links. Restart it once."
    return "That video couldn't be fetched from its site. Check that the link opens without signing in, or download it and drop the file in."


def _fresh(log) -> bool:
    """Sites change often and an old downloader stops working: get today's version, once."""
    log("updating the downloader")
    for cmd in (["uv", "pip", "install", "-q", "-U", "--python", sys.executable, "yt-dlp[default]"], [sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp[default]"]):
        try:
            if subprocess.run(cmd, capture_output=True, timeout=180).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    return False


KNOWN = re.compile(r"not a bot|private|members-only|log ?in|logged|sign in|drm|country|unavailable|unsupported url", re.I)


def site(link: str, work: Path, log):
    public(link)
    log("looking at the link")
    one = YT.search(_host(link)) and ("v=" in link or "youtu.be/" in link or "/shorts/" in link or "/live/" in link)
    look = ["-J", "--flat-playlist", "-I", "1:200", "--no-playlist" if one else "--yes-playlist", "--", link]
    rc, out, err = _ytdlp(look)
    if rc and not KNOWN.search(err) and _fresh(log):
        rc, out, err = _ytdlp(look)
    try:
        info = json.loads(out)
    except ValueError:
        info = None
    if rc or not info:
        raise LinkError(why(err, link))
    if info.get("_type") == "playlist":
        items = [x for x in info.get("entries") or [] if x and (x.get("webpage_url") or x.get("url"))]
        if not items:
            raise LinkError("No video was found on that page. Open the video itself and copy its link.")
        if len(items) > 1:
            return {"choices": [{"title": str(x.get("title") or f"Video {n + 1}")[:160], "link": x.get("webpage_url") or x["url"], "dur": int(x.get("duration") or 0)} for n, x in enumerate(items)],
                    "total": int(info.get("playlist_count") or len(items))}
        link = items[0].get("webpage_url") or items[0]["url"]
        public(link)
        info = {**info, **items[0]}
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming"):
        raise LinkError("That video is still live or hasn't started. Fetch it after it ends.")
    say = _progress(log)

    def line(x: str):
        m = re.match(r"GOT (\S+) (\S+) (\S+)", x)
        if m:
            n = [float(v) if re.fullmatch(r"[\d.]+", v) else 0 for v in m.groups()]
            if n[1] or n[2] or n[0] > 2e6:
                say(n[0], n[1] or n[2])

    args = ["-f", "bv*+ba/b", "-S", "res:1080,vcodec:h264,acodec:aac", "--merge-output-format", "mp4", "--no-playlist", "--no-part", "--newline",
            "--progress-template", "download:GOT %(progress.downloaded_bytes)s %(progress.total_bytes)s %(progress.total_bytes_estimate)s",
            "-o", str(work / "in.%(ext)s"), "--", link]
    rc, out, err = _ytdlp(args, line)
    if rc and not KNOWN.search(err) and _fresh(log):
        rc, out, err = _ytdlp(args, line)
    got = sorted((p for p in work.glob("in.*") if p.suffix.lower() in VIDEO), key=lambda p: -p.stat().st_size)
    if rc or not got:
        raise LinkError(why(err, link))
    return got[0], str(info.get("title") or "Video")


def fetch(link: str, work: Path, log):
    """→ (path, title) or {"choices": …}"""
    if GD.search(_host(link)):
        got = drive(link, work, log)
        if got:
            return got
        if "/folders/" in link:
            raise LinkError("That Drive folder can't be opened from here. Share it with the team's Drive account, or paste the link of one video shared with “Anyone with the link”.")
        try:
            return site(link, work, log)
        except LinkError:
            raise LinkError("That Drive video can't be opened from here. In Drive, share it with “Anyone with the link” (or with the team's Drive account), then try again.")
    if not YT.search(_host(link)):
        try:
            r = _open(direct(link))
        except requests.RequestException:
            r = None
        if r is not None:
            with r:
                kind = (r.headers.get("Content-Type") or "").split(";")[0].lower()
                cd = r.headers.get("Content-Disposition") or ""
                m = re.search(r"filename\*=(?:UTF-8'')?([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)', cd, re.I)
                name = unquote(m.group(1)).strip(' "') if m else unquote(Path(urlsplit(r.url).path).name)
                ext = Path(name).suffix.lower()
                if r.ok and (kind.startswith("video/") or (ext in VIDEO and not kind.startswith("text/") and "mpegurl" not in kind)) and "mpegurl" not in kind:
                    return _save(r, work / ("in" + (ext if ext in VIDEO else {"video/webm": ".webm", "video/quicktime": ".mov"}.get(kind, ".mp4"))), log), Path(name).stem or "Video"
                if kind.startswith("audio/"):
                    raise LinkError("That link is only sound, and clips need a video.")
    vm = re.match(r"https?://(?:www\.)?vimeo\.com/(?:[\w-]+/)*?(\d{5,})(?:/([0-9a-f]{6,}))?/?(?:[?#].*)?$", link)
    if vm:                                # public Vimeo videos play in Vimeo's own embed player without an account; the page itself asks for one
        try:
            return site(f"https://player.vimeo.com/video/{vm[1]}" + (f"?h={vm[2]}" if vm[2] else ""), work, log)
        except LinkError:
            raise LinkError("Vimeo doesn't let this video be fetched: it may be private, or its owner limits where it plays. Download it from Vimeo, then drop the file in.")
    return site(link, work, log)


# ------------------------------------------------------------------ make sure the browser can open it
def probe(p: Path) -> dict:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,pix_fmt:stream_disposition=attached_pic:format=duration", "-of", "json", str(p)]
    j, bad = {}, ""
    for k in range(3):                    # a busy computer can kill or starve the checker: that says nothing about the video
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            j, bad = json.loads(r.stdout or "{}"), "" if r.returncode == 0 else f"{r.returncode} {r.stderr.strip()[-160:]}"
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            bad = type(e).__name__
        if j.get("streams"):
            break
        time.sleep(1 + k)
    if bad and not j.get("streams"):
        print(f"[links] ffprobe: {re.sub(re.escape(str(p)), 'file', bad)}", flush=True)
        raise LinkError("The file behind that link couldn't be read as a video. Try again, or download it and drop the file in.")
    S = j.get("streams") or []
    v = next((s for s in S if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in S if s.get("codec_type") == "audio"), None)
    return {"v": v, "a": a, "dur": float((j.get("format") or {}).get("duration") or 0)}


def _ffmpeg(args: list[str], dur: float, log, what: str) -> bool:
    p = subprocess.Popen(["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    say = _progress(log)
    try:
        for x in p.stdout:
            m = re.match(r"out_time_(?:us|ms)=(\d+)", x)
            if m and dur:
                say(int(m.group(1)) / 1e6 / dur * 100, 100, what)
            cli_ai.check_cancel()
        return p.wait() == 0
    finally:
        if p.poll() is None:
            p.kill()


def fit(src: Path, work: Path, body: dict, log) -> Path:
    i = probe(src)
    if not i["v"]:
        raise LinkError("That link gave a file without a picture, and clips need a video.")
    if not i["a"]:
        raise LinkError("That video has no sound, so there is nothing to find moments in.")
    vc, ac = i["v"].get("codec_name"), i["a"].get("codec_name")
    plays = vc in ("h264", "vp9", "vp8", "av1") and "10" not in str(i["v"].get("pix_fmt")) or vc == "hevc" and bool(body.get("hevc"))
    plays = plays and ac in ("aac", "opus", "mp3", "vorbis", "flac") and src.stat().st_size <= BIG
    out = work / "out.mp4"
    if plays and src.suffix.lower() in (".mp4", ".mov", ".m4v", ".webm"):
        return src
    if plays:
        log("putting the video in a file browsers can open")
        if _ffmpeg(["-i", str(src), "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-movflags", "+faststart", str(out)], i["dur"], log, "repacking the video") and probe(out)["v"]:
            return out
    log("converting the video so browsers can play it")
    if not _ffmpeg(["-i", str(src), "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale='if(gte(iw,ih),-2,min(iw,1440))':'if(gte(iw,ih),min(ih,1440),-2)',format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-movflags", "+faststart", str(out)], i["dur"], log, "converting the video"):
        raise LinkError("That video's format couldn't be read.")
    return out


# ------------------------------------------------------------------ back to the browser
def send(path: Path, repo: str, log) -> tuple[list[str], str]:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = AESGCM.generate_key(256)
    lock = AESGCM(key)
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "") or repo
    if not tok:
        try:
            tok = (Path.home() / ".creator-studio" / "github.key").read_text().strip()
        except OSError:
            tok = ""
    if not tok or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise LinkError("This device can't send the video back yet. Open the dashboard on it once, then try again.")
    api, size, out, say = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/"), path.stat().st_size, [], _progress(log)
    with open(path, "rb") as fh:
        while True:
            part = fh.read(PIECE)
            if not part:
                return out, base64.b64encode(key).decode()
            data = base64.b64encode(lock.encrypt(len(out).to_bytes(12, "big"), part, None)).decode()      # one key per video, one number per piece
            for k in range(6):
                cli_ai.check_cancel()
                wait = 4 * (k + 1)
                try:
                    r = requests.post(f"{api}/repos/{repo}/git/blobs", timeout=(20, 600), headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"},
                                      json={"content": data, "encoding": "base64"})
                    if r.status_code < 300:
                        out.append(r.json()["sha"])
                        break
                    if r.status_code == 401:
                        raise LinkError("This device's team key no longer works. Open the dashboard on it once, then try again.")
                    wait = max(wait, min(90, int(r.headers.get("Retry-After") or 0)))
                except (requests.RequestException, KeyError, ValueError):
                    pass
                time.sleep(wait)
            else:
                raise LinkError("The video was fetched, but sending it to your browser kept failing. Try again.")
            say(fh.tell(), size, "sending the video to your browser")


def _tidy():
    for d in HOME.glob("*") if HOME.exists() else []:
        try:
            if time.time() - d.stat().st_mtime > KEEP_H * 3600:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def get(body: dict, log, set_step, keep=None) -> dict:
    """keep(path): called on this computer, where the browser reads the file straight from the runner."""
    link = clean(body.get("link"))
    _tidy()
    work = HOME / f"{int(time.time())}-{os.urandom(4).hex()}"
    work.mkdir(parents=True)
    ok = False
    try:
        got = fetch(link, work, log)
        if isinstance(got, dict):
            log(f"✓ {got['total']} videos found")
            return got
        set_step(1)
        path = fit(got[0], work, body, log)
        i = probe(path)
        video = {"name": _name(got[1], ".webm" if path.suffix.lower() == ".webm" else ".mov" if path.suffix.lower() == ".mov" else ".mp4"), "size": path.stat().st_size, "dur": round(i["dur"], 1)}
        if keep and not body.get("_team"):
            keep(path)
            ok = True
            log("✓ the video is ready")
            return {"video": {**video, "here": True}}
        set_step(2)
        video["blobs"], video["key"] = send(path, str(body.get("repo") or ""), log)
        log("✓ the video is ready")
        return {"video": video}
    finally:
        if not ok:
            shutil.rmtree(work, ignore_errors=True)
