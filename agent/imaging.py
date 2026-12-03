"""Image helpers: frame normalisation, person segmentation (rembg), palettes, cutouts."""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

W, H = 1280, 720
_session = None


def session():
    global _session
    if _session is None:
        from rembg import new_session
        _session = new_session("u2net_human_seg")
    return _session


def load_rgb(path: Path) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def to_frame(img: Image.Image) -> Image.Image:
    """Cover-crop any reference to 16:9 at 1280x720, so layout fractions map 1:1 to the canvas."""
    return ImageOps.fit(img, (W, H), method=Image.LANCZOS, centering=(0.5, 0.5))


def person_alpha(img: Image.Image) -> np.ndarray:
    from rembg import remove
    out = remove(img, session=session(), only_mask=True, post_process_mask=True)
    return np.array(out.convert("L"))


def largest_component_bbox(alpha: np.ndarray, thresh: int = 128):
    """Returns (x, y, w, h) in pixels of the largest foreground blob, and its area fraction."""
    m = (alpha >= thresh).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n <= 1:
        return None, 0.0
    idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h, area = stats[idx]
    return (int(x), int(y), int(w), int(h)), float(area) / (alpha.shape[0] * alpha.shape[1])


def subject_box(frame: Image.Image) -> dict | None:
    """Person box in the reference frame as fractions (x, y, w, h) plus whether it touches the bottom edge."""
    alpha = person_alpha(frame)
    bbox, frac = largest_component_bbox(alpha)
    if not bbox or frac < 0.03:
        return None
    x, y, w, h = bbox
    return {
        "x": x / W, "y": y / H, "w": w / W, "h": h / H,
        "touches_bottom": (y + h) >= H - 6,
        "area": round(frac, 3),
        "_alpha": alpha,
    }


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb)


def palette(frame: Image.Image, exclude_alpha: np.ndarray | None = None, k: int = 5) -> list[dict]:
    """Dominant colours of the background (person pixels excluded), most common first."""
    arr = np.array(frame.resize((320, 180)))
    pixels = arr.reshape(-1, 3)
    if exclude_alpha is not None:
        mask = cv2.resize(exclude_alpha, (320, 180)).reshape(-1) < 100
        if mask.sum() > 500:
            pixels = pixels[mask]
    pixels = np.float32(pixels)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(pixels, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [{"hex": _hex(centers[i]), "share": round(float(counts[i]) / len(labels), 3)} for i in order]


def region_luma(frame: Image.Image, box: dict) -> float:
    """Average brightness (0-255) of a region given as fractions."""
    x0, y0 = int(box["x"] * W), int(box["y"] * H)
    x1, y1 = int((box["x"] + box["w"]) * W), int((box["y"] + box["h"]) * H)
    crop = np.array(frame.convert("L"))[max(0, y0):max(y0 + 1, y1), max(0, x0):max(x0 + 1, x1)]
    return float(crop.mean()) if crop.size else 128.0


def cutout(photo: Path, dest: Path) -> dict:
    """Background-removed SB photo cropped to the person. Returns size info."""
    from rembg import remove
    img = load_rgb(photo)
    img.thumbnail((1600, 1600), Image.LANCZOS)
    rgba = remove(img, session=session(), post_process_mask=True)
    alpha = np.array(rgba.getchannel("A"))
    bbox, frac = largest_component_bbox(alpha, thresh=40)
    if not bbox or frac < 0.02:
        raise ValueError("no person found")
    x, y, w, h = bbox
    # keep only the largest blob (drops stray background bits)
    m = (alpha >= 40).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = labels == (1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])))
    alpha = np.where(keep, alpha, 0).astype(np.uint8)
    rgba.putalpha(Image.fromarray(alpha))
    rgba = rgba.crop((x, y, x + w, y + h))
    dest.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(dest)
    return {"path": dest, "w": w, "h": h, "aspect": w / h}


def data_url(path: Path) -> str:
    mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    ext = path.suffix.lower()
    mime = {".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf"}.get(ext, mime)
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def readable_text_color(hex_bg: str) -> str:
    h = hex_bg.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#111111" if (0.299 * r + 0.587 * g + 0.114 * b) > 165 else "#ffffff"
