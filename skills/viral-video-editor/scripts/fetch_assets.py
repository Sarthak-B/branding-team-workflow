#!/usr/bin/env python3
"""Asset fetching — pull everything usable for an edit from a website, and stock/reference images by search.

  python fetch_assets.py site  https://brand.com/page  -o assets/site      # crawl one page (JS-rendered)
  python fetch_assets.py stock "ai voice agent phone call" -o assets/stock -n 8   # stock photos/videos
  python fetch_assets.py logo  whatsapp instagram -o assets/logos            # brand logos as SVG+PNG (Simple Icons)

site → assets/site/
  site.json        title, headings, buttons/CTAs, lists, numbers/stats found, brand colours, fonts, image manifest
  shot_full.jpg    full-page screenshot;  sec_XX.jpg  one screenshot per page section (great "real element" scenes)
  img_XX_<alt>.*   every meaningful image (≥160 px), largest srcset variant, og:image, logo/favicon
  palette.json     dominant colours of the page + CSS colours of buttons/headings (use for theme accent)
stock → Pexels (PEXELS_API_KEY) → Unsplash (UNSPLASH_ACCESS_KEY) → Wikimedia Commons (no key) fallback.
"""
import argparse, json, os, re, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path


def slug(s, n=40):
    return re.sub(r"[^a-zA-Z0-9]+", "-", (s or "").strip())[:n].strip("-").lower() or "img"


# ------------------------------------------------------------------ site
def site(url, out):
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        pg = br.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=1.5,
                         user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36")
        pg.goto(url, wait_until="networkidle", timeout=90000)
        # scroll to trigger lazy loading
        h = pg.evaluate("document.body.scrollHeight")
        for y in range(0, h, 700):
            pg.evaluate(f"window.scrollTo(0,{y})"); pg.wait_for_timeout(120)
        pg.evaluate("window.scrollTo(0,0)"); pg.wait_for_timeout(600)
        data = pg.evaluate(r"""() => {
          const abs = u => { try { return new URL(u, location.href).href } catch(e) { return null } };
          const txt = sel => [...document.querySelectorAll(sel)].map(e => e.innerText.trim()).filter(t => t && t.length < 300);
          const imgs = [];
          document.querySelectorAll('img').forEach(im => {
            let src = im.currentSrc || im.src;
            if (im.srcset) { const c = im.srcset.split(',').map(s => s.trim().split(' ')); c.sort((a,b)=>parseInt(b[1]||0)-parseInt(a[1]||0)); if (c[0]) src = c[0][0]; }
            const r = im.getBoundingClientRect();
            const sec = im.closest('section,div[class*=section],article');
            const head = sec ? (sec.querySelector('h1,h2,h3')||{}).innerText : '';
            imgs.push({src: abs(src), alt: im.alt || '', w: im.naturalWidth, h: im.naturalHeight, shownW: r.width, y: r.top + scrollY, section: (head||'').slice(0,80)});
          });
          document.querySelectorAll('*').forEach(el => {
            const bg = getComputedStyle(el).backgroundImage;
            const m = bg && bg.match(/url\(["']?([^"')]+)["']?\)/);
            if (m) { const r = el.getBoundingClientRect(); if (r.width > 150) imgs.push({src: abs(m[1]), alt: el.getAttribute('aria-label')||'', w: r.width, h: r.height, y: r.top+scrollY, section: 'background'}); }
          });
          const meta = n => (document.querySelector(`meta[property="${n}"],meta[name="${n}"]`)||{}).content;
          const icon = (document.querySelector('link[rel*=icon]')||{}).href;
          const logo = [...document.querySelectorAll('header img, nav img, img[alt*=logo i], img[src*=logo i]')].map(i => i.currentSrc||i.src)[0];
          const col = sel => [...document.querySelectorAll(sel)].slice(0,12).map(e => { const s = getComputedStyle(e); return {bg: s.backgroundColor, fg: s.color, font: s.fontFamily, weight: s.fontWeight} });
          const nums = (document.body.innerText.match(/[₹$€£]?\s?\d[\d,.]*\s?(%|\+|k|K|M|crore|lakh|x|X)?[^\n]{0,40}/g)||[]).slice(0,60);
          return {title: document.title, description: meta('description') || meta('og:description'), ogImage: abs(meta('og:image')||''), icon, logo: abs(logo||''),
            h1: txt('h1'), h2: txt('h2'), h3: txt('h3'), buttons: txt('a[class*=btn],button,a[class*=button],[role=button]').slice(0,40),
            lists: txt('li').slice(0,120), numbers: nums, styles: {buttons: col('button,a[class*=btn],a[class*=button]'), headings: col('h1,h2'), body: col('body,p')}, images: imgs};
        }""")
        pg.screenshot(path=str(out / "shot_full.jpg"), full_page=True, quality=80, type="jpeg")
        # per-section screenshots
        secs = pg.query_selector_all("section, main > div, body > div > div")
        n = 0
        for el in secs:
            bb = el.bounding_box()
            if not bb or bb["height"] < 250 or bb["width"] < 600:
                continue
            try:
                el.screenshot(path=str(out / f"sec_{n:02d}.jpg"), type="jpeg", quality=85); n += 1
            except Exception:
                pass
            if n >= 30:
                break
        # download images through the browser context (keeps cookies/referrer)
        seen, kept = set(), []
        cands = [{"src": data["ogImage"], "alt": "og-image"}, {"src": data["logo"], "alt": "logo"}, {"src": data["icon"], "alt": "favicon"}] + data["images"]
        for i, im in enumerate(cands):
            u = im.get("src")
            if not u or u in seen or u.startswith("data:"):
                continue
            seen.add(u)
            if im.get("w") and im.get("w") < 160 and im.get("alt") not in ("logo", "favicon"):
                continue
            try:
                r = pg.request.get(u, timeout=30000)
                if not r.ok:
                    continue
                ct = r.headers.get("content-type", "")
                ext = ".svg" if "svg" in ct else ".png" if "png" in ct else ".webp" if "webp" in ct else ".gif" if "gif" in ct else ".jpg"
                fn = out / f"img_{len(kept):02d}_{slug(im.get('alt') or Path(urllib.parse.urlparse(u).path).stem)}{ext}"
                fn.write_bytes(r.body())
                kept.append({**im, "file": fn.name})
            except Exception as e:
                print("skip", u, e)
        br.close()
    data["images"] = kept
    data["sections"] = n
    # convert webp/svg to png for the renderer when possible
    for k in kept:
        p = out / k["file"]
        if p.suffix == ".webp":
            try:
                from PIL import Image
                Image.open(p).save(p.with_suffix(".png")); k["file"] = p.with_suffix(".png").name
            except Exception:
                pass
    (out / "site.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    palette(out / "shot_full.jpg", out / "palette.json", data["styles"])
    print(f"[site] {len(kept)} images, {n} section shots → {out}")


def palette(img, dst, styles):
    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(img).convert("RGB").resize((200, 400))).reshape(-1, 3).astype(float)
        r = np.random.default_rng(0); c = a[r.choice(len(a), 8, replace=False)]
        for _ in range(12):
            lab = ((a[:, None] - c[None]) ** 2).sum(-1).argmin(1)
            c = np.array([a[lab == j].mean(0) if (lab == j).any() else c[j] for j in range(8)])
        cnt = np.bincount(lab, minlength=8)
        cols = [{"hex": "#%02x%02x%02x" % tuple(int(x) for x in c[j]), "share": round(float(cnt[j] / cnt.sum()), 3)} for j in np.argsort(-cnt)]
        dst.write_text(json.dumps({"dominant": cols, "css": styles}, indent=1))
    except Exception as e:
        print("palette skipped:", e)


# ------------------------------------------------------------------ stock
def get(u, headers=None):
    req = urllib.request.Request(u, headers={"User-Agent": "vve/1.0", **(headers or {})})
    return urllib.request.urlopen(req, timeout=30).read()


def stock(q, out, n, video=False):
    out.mkdir(parents=True, exist_ok=True)
    got = []
    if os.environ.get("PEXELS_API_KEY"):
        base = "https://api.pexels.com/videos/search" if video else "https://api.pexels.com/v1/search"
        js = json.loads(get(f"{base}?query={urllib.parse.quote(q)}&per_page={n}&orientation=portrait", {"Authorization": os.environ["PEXELS_API_KEY"]}))
        for i, it in enumerate(js.get("videos" if video else "photos", [])):
            u = (sorted(it["video_files"], key=lambda v: -(v.get("height") or 0))[0]["link"] if video else it["src"]["large2x"])
            fn = out / f"pexels_{slug(q)}_{i:02d}{'.mp4' if video else '.jpg'}"; fn.write_bytes(get(u)); got.append(fn.name)
    elif os.environ.get("UNSPLASH_ACCESS_KEY") and not video:
        js = json.loads(get(f"https://api.unsplash.com/search/photos?query={urllib.parse.quote(q)}&per_page={n}&orientation=portrait&client_id={os.environ['UNSPLASH_ACCESS_KEY']}"))
        for i, it in enumerate(js.get("results", [])):
            fn = out / f"unsplash_{slug(q)}_{i:02d}.jpg"; fn.write_bytes(get(it["urls"]["regular"])); got.append(fn.name)
    else:  # Wikimedia Commons, no key
        js = json.loads(get("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=%d&gsrsearch=%s&prop=imageinfo&iiprop=url|mime&iiurlwidth=1280" % (n * 2, urllib.parse.quote(q))))
        for i, pgd in enumerate((js.get("query", {}).get("pages", {}) or {}).values()):
            ii = (pgd.get("imageinfo") or [{}])[0]
            if not ii.get("mime", "").startswith("image/") or "svg" in ii.get("mime", ""):
                continue
            fn = out / f"commons_{slug(q)}_{len(got):02d}.jpg"; fn.write_bytes(get(ii.get("thumburl") or ii["url"])); got.append(fn.name)
            if len(got) >= n:
                break
    (out / f"stock_{slug(q)}.json").write_text(json.dumps({"query": q, "files": got}, indent=1))
    print(f"[stock] {len(got)} files for '{q}' → {out}")


# ------------------------------------------------------------------ logos
def logos(names, out):
    out.mkdir(parents=True, exist_ok=True)
    eng = Path(os.environ.get("VVE_ENGINE", Path.home() / ".vve" / "engine"))
    js = "const si=require('simple-icons');const n=process.argv[1];const k=Object.keys(si).find(k=>si[k].slug===n.toLowerCase().replace(/[^a-z0-9]/g,''));if(!k){process.exit(2)}const i=si[k];console.log(JSON.stringify({hex:i.hex,path:i.path,title:i.title}))"
    for n in names:
        r = subprocess.run(["node", "-e", js, n], capture_output=True, text=True, cwd=eng)
        if r.returncode:
            print("no logo for", n); continue
        d = json.loads(r.stdout)
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#{d["hex"]}" d="{d["path"]}"/></svg>'
        (out / f"{slug(n)}.svg").write_text(svg)
        print("logo", n, "→", out / f"{slug(n)}.svg")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    a1 = sp.add_parser("site"); a1.add_argument("url"); a1.add_argument("-o", "--out", default="assets/site")
    a2 = sp.add_parser("stock"); a2.add_argument("query"); a2.add_argument("-o", "--out", default="assets/stock"); a2.add_argument("-n", type=int, default=6); a2.add_argument("--video", action="store_true")
    a3 = sp.add_parser("logo"); a3.add_argument("names", nargs="+"); a3.add_argument("-o", "--out", default="assets/logos")
    a = ap.parse_args()
    if a.cmd == "site": site(a.url, Path(a.out))
    elif a.cmd == "stock": stock(a.query, Path(a.out), a.n, a.video)
    else: logos(a.names, Path(a.out))
