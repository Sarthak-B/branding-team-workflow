"""Google Drive access for the thumbnail agent.

Auth (set one as a GitHub secret):
  GDRIVE_OAUTH_JSON  {"client_id": ..., "client_secret": ..., "refresh_token": ...}
                     Acts as a real Google user. Works for normal My Drive folders.
  GDRIVE_SA_JSON     Service-account key JSON. Can READ any folder shared with it,
                     but Google only lets service accounts WRITE inside Shared Drives.
"""
from __future__ import annotations

import io
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

SCOPES = ["https://www.googleapis.com/auth/drive"]
FOLDER_MIME = "application/vnd.google-apps.folder"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
FONT_EXT = {".ttf", ".otf", ".woff", ".woff2"}
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024

PINTEREST_NAMES = ("pinterest research", "pinterest", "research", "references", "reference thumbnails")
SB_NAMES = ("sb reference", "sb references", "sb", "brand kit", "sb photos")


class DriveError(RuntimeError):
    pass


def _load_secret(name: str, raw: str) -> dict:
    """Parse a pasted JSON secret, tolerating line breaks/tabs that sneak in when long tokens wrap."""
    try:
        info = json.loads(raw, strict=False)
    except json.JSONDecodeError as e:
        raise DriveError(f"The {name} secret isn't valid JSON ({e.msg} at character {e.pos}). "
                         "Re-paste it as one line: {\"client_id\": \"…\", \"client_secret\": \"…\", \"refresh_token\": \"…\"}") from None
    if not isinstance(info, dict):
        raise DriveError(f"The {name} secret must be a JSON object {{…}}.")
    return info


def _credentials():
    oauth = os.environ.get("GDRIVE_OAUTH_JSON", "").strip()
    sa = os.environ.get("GDRIVE_SA_JSON", "").strip()
    if oauth:
        from google.oauth2.credentials import Credentials
        info = _load_secret("GDRIVE_OAUTH_JSON", oauth)
        # tokens never contain whitespace: drop any that came from wrapped copy-paste
        info = {k: re.sub(r"\s+", "", str(v)) for k, v in info.items()}
        missing = [k for k in ("client_id", "client_secret", "refresh_token") if not info.get(k) or info[k].startswith("PASTE")]
        if missing:
            raise DriveError(f"GDRIVE_OAUTH_JSON is missing: {', '.join(missing)}. Fill in all three values.")
        return Credentials(
            token=None,
            refresh_token=info["refresh_token"],
            client_id=info["client_id"],
            client_secret=info["client_secret"],
            token_uri="https://oauth2.googleapis.com/token",
            scopes=SCOPES,
        ), "oauth"
    if sa:
        from google.oauth2 import service_account
        return service_account.Credentials.from_service_account_info(_load_secret("GDRIVE_SA_JSON", sa), scopes=SCOPES), "service_account"
    if os.environ.get("STUDIO_LOCAL_RUNNER"):
        raise DriveError("Drive isn't connected on this computer yet. Open Settings → Local run → Google Drive access, "
                         "paste your Drive key and press Connect Drive. Or use a local folder path instead of a Drive link.")
    raise DriveError("No Drive access set up for cloud runs yet.")


def folder_id_from_link(link: str) -> str:
    link = link.strip()
    for pat in (r"/folders/([A-Za-z0-9_-]{10,})", r"[?&]id=([A-Za-z0-9_-]{10,})"):
        m = re.search(pat, link)
        if m:
            return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{10,}", link):
        return link
    if "docs.google.com" in link or "/file/d/" in link:
        raise DriveError("That link opens a single file (a Doc, Sheet or file), not a folder. Paste the project folder link — "
                         "the folder that holds 'Pinterest Research' and 'SB Reference' (drive.google.com/drive/folders/…).")
    raise DriveError("Could not find a folder ID in the Drive link. Paste a link like https://drive.google.com/drive/folders/<id>")


@dataclass
class ProjectFiles:
    pinterest: list[Path] = field(default_factory=list)
    sb_photos: list[Path] = field(default_factory=list)
    logos: list[Path] = field(default_factory=list)
    fonts: list[Path] = field(default_factory=list)
    colors: dict = field(default_factory=dict)


class Drive:
    def __init__(self):
        creds, self.auth_kind = _credentials()
        self.svc = build("drive", "v3", credentials=creds, cache_discovery=False)

    # ---------- listing ----------
    def _list(self, parent: str, folders_only: bool = False) -> list[dict]:
        q = f"'{parent}' in parents and trashed = false"
        if folders_only:
            q += f" and mimeType = '{FOLDER_MIME}'"
        out, token = [], None
        while True:
            try:
                res = self.svc.files().list(
                    q=q, pageSize=200, pageToken=token,
                    fields="nextPageToken, files(id, name, mimeType, size)",
                    supportsAllDrives=True, includeItemsFromAllDrives=True,
                ).execute()
            except HttpError as e:
                if e.resp.status in (403, 404):
                    raise DriveError(
                        "The agent can't open this Drive folder. Share it with the agent's Google account "
                        "(the service-account email or the OAuth user) and try again."
                    ) from e
                raise
            out += res.get("files", [])
            token = res.get("nextPageToken")
            if not token:
                return out

    def _find_child_folder(self, parent: str, names: tuple[str, ...]) -> dict | None:
        folders = self._list(parent, folders_only=True)
        norm = lambda s: re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()
        for wanted in names:  # exact name first, in priority order
            for f in folders:
                if norm(f["name"]) == wanted:
                    return f
        for wanted in names:  # then "contains"
            for f in folders:
                if wanted in norm(f["name"]):
                    return f
        return None

    def _download(self, f: dict, dest: Path) -> Path | None:
        if int(f.get("size") or 0) > MAX_DOWNLOAD_BYTES:
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = self.svc.files().get_media(fileId=f["id"], supportsAllDrives=True)
        with io.FileIO(dest, "wb") as fh:
            dl = MediaIoBaseDownload(fh, req, chunksize=4 * 1024 * 1024)
            done = False
            while not done:
                _, done = dl.next_chunk()
        return dest

    def _walk_files(self, parent: str, depth: int = 0) -> list[dict]:
        items = self._list(parent)
        files = [i for i in items if i["mimeType"] != FOLDER_MIME]
        if depth < 1:  # allow one level of sub-folders (e.g. SB Reference/Brand Kit)
            for sub in (i for i in items if i["mimeType"] == FOLDER_MIME):
                files += self._walk_files(sub["id"], depth + 1)
        return files

    # ---------- project ----------
    def fetch_project(self, project_id: str, workdir: Path, max_refs: int = 9, max_sb: int = 12) -> ProjectFiles:
        pin_folder = self._find_child_folder(project_id, PINTEREST_NAMES)
        sb_folder = self._find_child_folder(project_id, SB_NAMES)
        if not pin_folder or not sb_folder:
            missing = [n for n, f in (("Pinterest Research", pin_folder), ("SB Reference", sb_folder)) if not f]
            raise DriveError(f"Missing folder(s) in the Drive project: {', '.join(missing)}.")

        pf = ProjectFiles()
        pins = [f for f in self._walk_files(pin_folder["id"]) if Path(f["name"]).suffix.lower() in IMAGE_EXT]
        for i, f in enumerate(sorted(pins, key=lambda x: x["name"])[:max_refs]):
            p = self._download(f, workdir / "pinterest" / f"ref_{i:02d}{Path(f['name']).suffix.lower()}")
            if p:
                pf.pinterest.append(p)

        sb_files = self._walk_files(sb_folder["id"])
        sb_count = 0
        for f in sorted(sb_files, key=lambda x: x["name"]):
            name, ext = f["name"].lower(), Path(f["name"]).suffix.lower()
            if ext in FONT_EXT:
                p = self._download(f, workdir / "fonts" / f"font_{len(pf.fonts):02d}{ext}")
                if p:
                    pf.fonts.append(p)
            elif ext == ".json" and "color" in name:
                p = self._download(f, workdir / "colors.json")
                if p:
                    try:
                        pf.colors = json.loads(p.read_text())
                    except Exception:
                        pf.colors = {}
            elif ext in IMAGE_EXT or ext == ".svg":
                if "logo" in name:
                    p = self._download(f, workdir / "logos" / f"logo_{len(pf.logos):02d}{ext}")
                    if p:
                        pf.logos.append(p)
                elif ext != ".svg" and sb_count < max_sb:
                    p = self._download(f, workdir / "sb" / f"sb_{sb_count:02d}{ext}")
                    if p:
                        pf.sb_photos.append(p)
                        sb_count += 1
        if not pf.pinterest:
            raise DriveError("The Pinterest Research folder has no JPG/PNG/WEBP images.")
        if not pf.sb_photos:
            raise DriveError("The SB Reference folder has no SB photos (JPG/PNG/WEBP without 'logo' in the name).")
        return pf

    # ---------- output ----------
    def ensure_folder(self, parent: str, name: str) -> str:
        for f in self._list(parent, folders_only=True):
            if f["name"] == name:
                return f["id"]
        meta = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
        return self.svc.files().create(body=meta, fields="id", supportsAllDrives=True).execute()["id"]

    def upload(self, parent: str, path: Path, mime: str = "image/png") -> dict:
        meta = {"name": path.name, "parents": [parent]}
        media = MediaFileUpload(str(path), mimetype=mime, resumable=False)
        try:
            return self.svc.files().create(
                body=meta, media_body=media, fields="id, webViewLink", supportsAllDrives=True
            ).execute()
        except HttpError as e:
            if "storageQuotaExceeded" in str(e) or "do not have storage quota" in str(e):
                raise DriveError(
                    "Google blocks service accounts from uploading into a normal My Drive folder. "
                    "Either move the project into a Shared Drive, or switch the secret to GDRIVE_OAUTH_JSON "
                    "(see README → Drive access)."
                ) from e
            raise

    def folder_link(self, folder_id: str) -> str:
        return f"https://drive.google.com/drive/folders/{folder_id}"


def load_local_project(root: Path) -> ProjectFiles:
    """Same structure as Drive, from a local folder (for testing without Drive)."""
    def find(names):
        for d in sorted(p for p in root.iterdir() if p.is_dir()):
            n = re.sub(r"[^a-z0-9]+", " ", d.name.lower()).strip()
            if any(n == w or w in n for w in names):
                return d
        return None

    pin_dir, sb_dir = find(PINTEREST_NAMES), find(SB_NAMES)
    if not pin_dir or not sb_dir:
        raise DriveError("Local project needs 'Pinterest Research' and 'SB Reference' folders.")
    pf = ProjectFiles()
    pf.pinterest = sorted(p for p in pin_dir.rglob("*") if p.suffix.lower() in IMAGE_EXT)[:9]
    for p in sorted(sb_dir.rglob("*")):
        ext, name = p.suffix.lower(), p.name.lower()
        if ext in FONT_EXT:
            pf.fonts.append(p)
        elif ext == ".json" and "color" in name:
            try:
                pf.colors = json.loads(p.read_text())
            except Exception:
                pass
        elif (ext in IMAGE_EXT or ext == ".svg") and "logo" in name:
            pf.logos.append(p)
        elif ext in IMAGE_EXT and len(pf.sb_photos) < 12:
            pf.sb_photos.append(p)
    return pf
