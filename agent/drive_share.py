"""Hand the team's Google Drive access (the GDRIVE_OAUTH_JSON / GDRIVE_SA_JSON repository secret) to the admin's
dashboard — encrypted so only that browser can read it — so the admin connects Drive with one button instead of
copying JSON. The browser sends a one-time public key (P-256); this job does ECDH with a fresh key of its own,
derives an AES-GCM key (SHA-256 of the shared secret + "studio-drive-v1") and posts only the ciphertext to the
dashboard's private relay channel. Nothing readable is ever printed to the public log.

  python -m agent.drive_share      (env: PUBKEY, CHAN, GDRIVE_OAUTH_JSON or GDRIVE_SA_JSON)
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys

import requests

RELAY = os.environ.get("STUDIO_RELAY", "https://ntfy.sh")


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def post(chan: str, obj: dict):
    body = json.dumps(obj).encode()
    for _ in range(4):
        try:
            if len(body) > 3800:      # long → a small attachment (the dashboard fetches it)
                r = requests.put(f"{RELAY}/{chan}", data=body, timeout=20,
                                 headers={"Filename": "drive.json", "Message": json.dumps({"t": "big"}), "Firebase": "no"})
            else:
                r = requests.post(f"{RELAY}/{chan}", data=body, timeout=15, headers={"Firebase": "no"})
            if r.status_code < 300:
                return
        except requests.RequestException:
            pass
    print("couldn't reach the relay", file=sys.stderr)


def main() -> int:
    chan, pub = os.environ.get("CHAN", ""), os.environ.get("PUBKEY", "")
    if not re.fullmatch(r"ff[a-z0-9]{10,40}", chan):
        print("bad channel", file=sys.stderr)
        return 1
    raw = os.environ.get("GDRIVE_OAUTH_JSON", "").strip() or os.environ.get("GDRIVE_SA_JSON", "").strip()
    if not raw:
        post(chan, {"t": "dk", "error": "The repository has no Google Drive secret yet (GDRIVE_OAUTH_JSON). Add it once in GitHub → Settings → Secrets → Actions, or paste the key below."})
        return 0
    try:
        info = json.loads(raw, strict=False)
        if "refresh_token" in info:     # tokens never contain whitespace: drop any from wrapped copy-paste
            info = {k: re.sub(r"\s+", "", str(v)) for k, v in info.items()}
        plain = json.dumps(info).encode()
    except Exception:
        post(chan, {"t": "dk", "error": "The repository's Drive secret isn't valid JSON — fix it in GitHub → Settings → Secrets."})
        return 0
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(pub))
    except Exception:
        post(chan, {"t": "dk", "error": "The dashboard's key didn't arrive intact — press Connect again."})
        return 0
    mine = ec.generate_private_key(ec.SECP256R1())
    shared = mine.exchange(ec.ECDH(), peer)
    key = hashlib.sha256(shared + b"studio-drive-v1").digest()
    iv = os.urandom(12)
    ct = AESGCM(key).encrypt(iv, plain, None)
    from cryptography.hazmat.primitives import serialization
    epk = mine.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    post(chan, {"t": "dk", "epk": b64u(epk), "iv": b64u(iv), "ct": b64u(ct)})
    print("sent (encrypted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
