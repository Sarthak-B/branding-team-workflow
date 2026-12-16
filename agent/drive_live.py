"""Fast Google Drive access for the local runner — lists a folder in about a second, proxies thumbnails, and streams
videos (with seeking) so the dashboard never waits for a cloud machine or a full download.

Uses the Drive key already connected on this computer (~/.creator-studio/gdrive.json → agent.drive credentials) and
talks to the Drive REST API directly with a cached access token.
"""
from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from pathlib import Path

import requests

import os

API = os.environ.get("STUDIO_DRIVE_API", "https://www.googleapis.com/drive/v3/files")   # override only for tests
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".m4v", ".webm", ".wmv", ".flv", ".mts", ".m2ts", ".ts", ".3gp", ".mpg", ".mpeg"}
AUDIO_EXT = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".opus", ".flac", ".wma"}
FIELDS = "id,name,mimeType,size,videoMediaMetadata(width,height,durationMillis),thumbnailLink"

_tok = {"creds": None, "lock": threading.Lock()}
_thumbs: "OrderedDict[str, tuple[bytes, str]]" = OrderedDict()   # id → (image bytes, content type), small LRU
_links: dict = {}                                                 # id → thumbnailLink (from the last listing)


class LiveError(RuntimeError):
    pass


def token() -> str:
    """A valid access token (refreshed only when it's about to expire)."""
    if os.environ.get("STUDIO_DRIVE_TEST_TOKEN"):        # tests only
        return os.environ["STUDIO_DRIVE_TEST_TOKEN"]
    from google.auth.transport.requests import Request
    from .drive import _credentials
    with _tok["lock"]:
        c = _tok["creds"]
        if c is None:
            c, _ = _credentials()
            _tok["creds"] = c
        if not c.valid or (c.expiry and (c.expiry.timestamp() if hasattr(c.expiry, "timestamp") else 0) - time.time() < 120):
            c.refresh(Request())
        return c.token


def _auth() -> dict:
    return {"Authorization": f"Bearer {token()}"}


def file_id(link: str) -> str:
    for pat in (r"/folders/([A-Za-z0-9_-]{10,})", r"/file/d/([A-Za-z0-9_-]{10,})", r"[?&]id=([A-Za-z0-9_-]{10,})", r"^([A-Za-z0-9_-]{20,})$"):
        m = re.search(pat, (link or "").strip())
        if m:
            return m.group(1)
    raise LiveError("Couldn't read a Google Drive file or folder link.")


def _get(fid: str) -> dict:
    r = requests.get(f"{API}/{fid}", params={"fields": FIELDS, "supportsAllDrives": "true"}, headers=_auth(), timeout=20)
    if r.status_code == 404:
        raise LiveError("This computer's Drive can't see that link — share it with the Google account connected here.")
    r.raise_for_status()
    return r.json()


def _media(f: dict, audio: bool) -> bool:
    ext, mime = Path(f.get("name", "")).suffix.lower(), f.get("mimeType", "")
    return ext in VIDEO_EXT or mime.startswith("video/") or (audio and (ext in AUDIO_EXT or mime.startswith("audio/")))


def card(f: dict) -> dict:
    vm = f.get("videoMediaMetadata") or {}
    if f.get("thumbnailLink"):
        _links[f["id"]] = f["thumbnailLink"]
    return {"id": f["id"], "name": f["name"], "size": int(f.get("size") or 0), "dur": round(float(vm.get("durationMillis") or 0) / 1000),
            "w": int(vm.get("width") or 0), "h": int(vm.get("height") or 0), "thumb": bool(f.get("thumbnailLink")),
            "audio": f.get("mimeType", "").startswith("audio/") or Path(f["name"]).suffix.lower() in AUDIO_EXT}


def list_link(link: str, audio: bool = False) -> list[dict]:
    """Every video (and audio file, if asked) behind a folder or file link — one or two quick API calls."""
    meta = _get(file_id(link))
    if meta.get("mimeType") != "application/vnd.google-apps.folder":
        if not _media(meta, audio):
            raise LiveError("That link isn't a video" + (" or audio file." if audio else "."))
        return [card(meta)]
    out, page = [], None
    while True:
        params = {"q": f"'{meta['id']}' in parents and trashed = false", "fields": f"nextPageToken,files({FIELDS})",
                  "pageSize": 1000, "orderBy": "name_natural", "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
        if page:
            params["pageToken"] = page
        r = requests.get(API, params=params, headers=_auth(), timeout=30)
        r.raise_for_status()
        j = r.json()
        out += [card(f) for f in j.get("files", []) if _media(f, audio)]
        page = j.get("nextPageToken")
        if not page or len(out) >= 500:
            return out


def thumb(fid: str) -> tuple[bytes, str]:
    """The file's Drive thumbnail (fetched with this computer's key, so private files work too), cached in memory."""
    if fid in _thumbs:
        _thumbs.move_to_end(fid)
        return _thumbs[fid]
    link = _links.get(fid) or _get(fid).get("thumbnailLink")
    if not link:
        raise LiveError("No thumbnail")
    link = re.sub(r"=s\d+$", "=s400", link)
    r = requests.get(link, headers=_auth(), timeout=20)
    if r.status_code >= 400:
        r = requests.get(link, timeout=20)          # some thumbnail links are public and refuse a token
    r.raise_for_status()
    _thumbs[fid] = (r.content, r.headers.get("Content-Type", "image/jpeg"))
    while len(_thumbs) > 300:
        _thumbs.popitem(last=False)
    return _thumbs[fid]


def media_url(fid: str) -> str:
    return f"{API}/{fid}?alt=media&supportsAllDrives=true"


def stream(fid: str, range_header: str | None):
    """Open the video for streaming; returns the upstream response (status 200 / 206 with the range headers)."""
    h = _auth()
    if range_header:
        h["Range"] = range_header
    r = requests.get(media_url(fid), headers=h, stream=True, timeout=(15, 120))
    if r.status_code in (401, 403, 404):
        r.close()
        raise LiveError("This computer's Drive can't open that video.")
    return r


IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic"}
VID_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def list_assets(link: str, cap: int = 2000) -> list[dict]:
    """Every photo and video behind a folder link, sub-folders included (B-roll Lab's asset finder). Each one carries
    its folder path, so a keyword can match the folder name as well as the file name."""
    meta = _get(file_id(link))
    kind = lambda f: "video" if f.get("mimeType", "").startswith("video/") or Path(f["name"]).suffix.lower() in VID_EXT else \
        "image" if f.get("mimeType", "").startswith("image/") or Path(f["name"]).suffix.lower() in IMG_EXT else ""
    if meta.get("mimeType") != "application/vnd.google-apps.folder":
        if not kind(meta):
            raise LiveError("That link isn't a folder, a photo or a video.")
        return [{**card(meta), "kind": kind(meta), "path": ""}]
    out, todo, seen = [], [(meta["id"], "")], set()
    while todo and len(out) < cap and len(seen) < 300:
        fid, path = todo.pop(0)
        if fid in seen:
            continue
        seen.add(fid)
        page = None
        while True:
            params = {"q": f"'{fid}' in parents and trashed = false", "fields": f"nextPageToken,files({FIELDS})",
                      "pageSize": 1000, "orderBy": "name_natural", "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
            if page:
                params["pageToken"] = page
            r = requests.get(API, params=params, headers=_auth(), timeout=30)
            r.raise_for_status()
            j = r.json()
            for f in j.get("files", []):
                if f.get("mimeType") == "application/vnd.google-apps.folder":
                    todo.append((f["id"], f"{path}/{f['name']}".strip("/")))
                elif kind(f):
                    out.append({**card(f), "kind": kind(f), "path": path})
            page = j.get("nextPageToken")
            if not page or len(out) >= cap:
                break
    return out[:cap]
