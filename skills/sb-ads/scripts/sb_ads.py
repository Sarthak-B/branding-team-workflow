#!/usr/bin/env python3
"""SB_ADS pipeline.  prep -> (Claude writes plan.json) -> build -> render
  python sb_ads.py prep   <job> [--lang hi] [--keep-silence]
  python sb_ads.py gradient <job>      optional: brand gradient behind the speaker
  python sb_ads.py build  <job>
  python sb_ads.py check  <job>      HyperFrames check only (render runs it too)
  python sb_ads.py render <job>
  python sb_ads.py doctor            what this computer has (HyperFrames, Whisper, FFmpeg, sound effects)
Job folder:  speaker.mp4  assets/  [music.mp3]  [anims/*.html]  plan.json

Works on Windows, macOS and Linux. Tools are looked up in this order:
  HyperFrames  $SB_ADS_HF · the hyperframes skill's plugin-cli.mjs (~/.claude/skills or Claude Code's plugin cache)
               · $HYPERFRAMES_BIN · `hyperframes` on PATH · npx hyperframes@$HYPERFRAMES_VERSION
  Whisper      $WHISPER_CLI + $WHISPER_MODEL · HyperFrames' whisper-cli · whisper-cli on PATH (with a ggml model)
               · else the faster-whisper Python package (large-v3-turbo, downloads once)
  Sound fx     the media-use skill's audio/assets/sfx (skipped when it isn't installed)
"""
import argparse, json, math, os, re, shutil, subprocess, sys, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

HOME = Path.home()
SKILLS = Path(os.environ.get("SB_ADS_SKILLS") or HOME / ".claude" / "skills")
HF_VERSION = os.environ.get("HYPERFRAMES_VERSION", "0.10.33")
VID = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMG = {".png", ".jpg", ".jpeg", ".webp"}
FPS = 30


def die(m): sys.exit("SB_ADS ERROR: " + m)


# ---------------------------------------------------------------- where the tools are on this computer
def _skill_file(rel, ok=lambda p: True):
    """A file of another installed skill (e.g. hyperframes/scripts/plugin-cli.mjs): ~/.claude/skills, ~/.agents/skills,
    ~/.codex/skills, then the plugin caches of Claude Code and Codex (<cache>/<market>/<plugin>/<version>/skills/…).
    The newest copy that passes ok() wins."""
    for base in (SKILLS, HOME / ".claude" / "skills", HOME / ".agents" / "skills", HOME / ".codex" / "skills"):
        if (base / rel).exists() and ok(base / rel):
            return base / rel
    for base in (HOME / ".claude" / "plugins", HOME / ".codex" / "plugins"):
        if base.is_dir():
            for depth in range(5):
                hits = sorted(base.glob("*/" * depth + "skills/" + rel), key=lambda p: p.stat().st_mtime, reverse=True)
                for h in hits:
                    if ok(h):
                        return h
    return None


_MANIFESTS = ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".cursor-plugin/plugin.json", "gemini-extension.json")
_RELEASE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")
BAD_HF = set()   # launchers that refused to start on this computer


def _hf_launcher_ok(cli):
    """HyperFrames' plugin-cli.mjs refuses to start when its plugin's manifest isn't name "hyperframes" with an exact
    release (Claude Code's synced plugin copies can carry such a manifest). Check that the same way, so a broken copy
    is skipped instead of failing every check and render."""
    if str(cli) in BAD_HF:
        return False
    for up in (3, 2):   # <plugin>/skills/hyperframes/scripts, or one level shallower
        root = cli.parents[up] if len(cli.parents) > up else None
        if not root:
            continue
        for m in _MANIFESTS:
            f = root / m
            if f.exists():
                try:
                    j = json.loads(f.read_text("utf-8"))
                except Exception:
                    return False
                return j.get("name") == "hyperframes" and bool(_RELEASE.match(str(j.get("version") or "")))
    return True


def hf_cmd(skip_skill=False):
    if os.environ.get("SB_ADS_HF"):
        return os.environ["SB_ADS_HF"].split()
    cli = None if skip_skill else _skill_file("hyperframes/scripts/plugin-cli.mjs", _hf_launcher_ok)
    if cli and shutil.which("node"):
        return [shutil.which("node"), str(cli)]
    if os.environ.get("HYPERFRAMES_BIN"):
        v = os.environ["HYPERFRAMES_BIN"].strip()
        try:
            return [str(x) for x in json.loads(v)] if v.startswith("[") else v.split()
        except ValueError:
            return v.split()
    if shutil.which("hyperframes"):
        return [shutil.which("hyperframes")]
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if npx:
        return [npx, "--yes", f"hyperframes@{HF_VERSION}"]
    die("HyperFrames isn't installed. Install Node.js 22+, then either the HyperFrames skills "
        "(claude plugin marketplace add heygen-com/hyperframes && claude plugin install hyperframes@hyperframes) "
        "or let npx fetch it (npx hyperframes --version).")


def sfx_root():
    """The skills folder that holds media-use's sound effects (builder.py reads <root>/media-use/audio/assets/sfx)."""
    d = _skill_file("media-use/audio/assets/sfx")
    return d.parent.parent.parent.parent if d else SKILLS


def whisper_cpp():
    """(whisper-cli, ggml model) when whisper.cpp is set up here, else None (faster-whisper is used instead)."""
    exe = os.environ.get("WHISPER_CLI")
    if not exe:
        wdir = HOME / ".hyperframes" / "whisper"
        found = [p for pat in ("whisper-cli.exe", "whisper-cli", "*/whisper-cli.exe", "*/whisper-cli", "*/*/whisper-cli", "*/*/*/whisper-cli")
                 for p in (sorted(wdir.glob(pat)) if wdir.is_dir() else []) if p.is_file()]
        exe = str(found[0]) if found else shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    if not exe or not Path(exe).exists():
        return None
    model = os.environ.get("WHISPER_MODEL")
    if not model:
        cands = [HOME / ".cache/whisper/ggml-large-v3-turbo.bin"]
        for d in (HOME / ".cache/whisper", HOME / ".hyperframes/whisper", HOME / ".hyperframes/whisper/models"):
            cands += sorted(d.glob("ggml-*.bin"), key=lambda p: p.stat().st_size, reverse=True) if d.is_dir() else []
        model = next((str(p) for p in cands if p.is_file() and p.stat().st_size > 30_000_000), "")
    return (Path(exe), Path(model)) if model and Path(model).exists() else None


_FW = {}


def faster_whisper():
    if "m" not in _FW:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            die("no speech-to-text here: install whisper.cpp (whisper-cli + a ggml model) or `pip install faster-whisper`")
        name = os.environ.get("SB_ADS_FW_MODEL") or os.environ.get("STUDIO_ASR_MODEL") or "large-v3-turbo"
        print(f"speech model: faster-whisper {name} (the first time it downloads about 1.6 GB)", flush=True)
        _FW["m"] = WhisperModel(name, device="cpu", compute_type="int8")
    return _FW["m"]


def doctor(job=None, a=None):
    """Print what this computer has. Exit code 1 when something required is missing."""
    ok = True
    def line(good, what, how=""):
        nonlocal ok
        print(("  ok   " if good else "  --   ") + what + ("" if good else "   ->  " + how))
    print("SB_ADS doctor")
    line(bool(shutil.which("ffmpeg") and shutil.which("ffprobe")), "FFmpeg + ffprobe", "Mac: brew install ffmpeg · Windows: winget install Gyan.FFmpeg")
    ok = ok and bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    for mod, pkg in (("numpy", "numpy"), ("PIL", "pillow")):
        try:
            __import__(mod); line(True, f"python: {pkg}")
        except ImportError:
            line(False, f"python: {pkg}", f"pip install {pkg}"); ok = False
    node = shutil.which("node")
    line(bool(node), "Node.js (22 or newer)", "https://nodejs.org or brew install node"); ok = ok and bool(node)
    cli = _skill_file("hyperframes/scripts/plugin-cli.mjs", _hf_launcher_ok)
    route = "SB_ADS_HF" if os.environ.get("SB_ADS_HF") else f"skill {cli}" if cli else "HYPERFRAMES_BIN" if os.environ.get("HYPERFRAMES_BIN") \
        else "hyperframes on PATH" if shutil.which("hyperframes") else f"npx hyperframes@{HF_VERSION}" if shutil.which("npx") else ""
    line(bool(route), f"HyperFrames: {route or 'missing'}", "claude plugin install hyperframes@hyperframes, or install Node.js so npx can fetch it")
    ok = ok and bool(route)
    wc = whisper_cpp()
    if wc:
        line(True, f"Whisper: whisper.cpp {wc[0].name} + {wc[1].name}")
    else:
        try:
            import faster_whisper  # noqa: F401
            line(True, "Whisper: faster-whisper (Python)")
        except ImportError:
            line(False, "Whisper", "pip install faster-whisper (or install whisper.cpp)"); ok = False
    sd = sfx_root() / "media-use/audio/assets/sfx"
    print(("  ok   sound effects: " + str(sd)) if sd.is_dir() else
          "  opt  sound effects (media-use skill) not found, ads build without whoosh / pop / typing   ->  npx skills add heygen-com/hyperframes --full-depth")
    print("ready" if ok else "NOT READY: fix the lines marked --")
    if not ok: sys.exit(1)


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode: die(f"{Path(str(cmd[0])).name} failed:\n{(r.stderr or r.stdout)[-1500:]}")
    return r


def probe(f):
    j = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", f]).stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    return {"dur": float(j.get("format", {}).get("duration", 0) or 0), "w": v.get("width"), "h": v.get("height"),
            "audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def sheet(src, out, n, cols, w=200):
    """n frames labelled with their real time."""
    from PIL import Image, ImageDraw
    d = probe(src)["dur"]; ims = []
    tmp = out.parent / "_f.png"
    for i in range(n):
        t = min((i + .5) * d / n, max(d - .1, 0))
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", src, "-frames:v", "1", "-vf", f"scale={w}:-2", tmp])
        im = Image.open(tmp).convert("RGB"); dr = ImageDraw.Draw(im)
        dr.rectangle((0, 0, 74, 22), fill="black"); dr.text((4, 2), f"{t:.2f}", fill="yellow", font_size=17); ims.append(im)
    tmp.unlink(missing_ok=True)
    h = ims[0].height; rows = math.ceil(n / cols)
    o = Image.new("RGB", (cols * w, rows * h))
    for i, im in enumerate(ims): o.paste(im, (i % cols * w, i // cols * h))
    o.save(out, quality=85)


# ---------------------------------------------------------------- prep
def silences(f, noise, d):
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-af", f"silencedetect=noise={noise}dB:d={d}", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace").stderr
    s = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", e)]
    z = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", e)]
    return list(zip(s, z + [None] * (len(s) - len(z))))


def transcribe(wav, lang, work):
    """Whisper drops or loops speech in long windows, so feed it ~10 s pieces cut at the quietest point."""
    import numpy as np
    with wave.open(str(wav)) as w:
        sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float)
    hop = sr // 20; n = len(a) // hop
    rms = np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(1)) if n else np.zeros(1)
    total = len(a) / sr; cuts = [0.0]
    while total - cuts[-1] > 13:
        lo, hi = int((cuts[-1] + 7) * 20), int((cuts[-1] + 11) * 20)
        cuts.append((lo + int(np.argmin(rms[lo:hi])) + .5) / 20)
    cuts.append(total); words, bad = [], []
    wc = whisper_cpp()
    print("speech-to-text: " + (f"whisper.cpp ({wc[1].name})" if wc else "faster-whisper"), flush=True)

    def one(s, e, lg):
        if not wc:                                   # faster-whisper: same ~10 s pieces, word times from the model
            seg = a[int(s * sr):int(e * sr)].astype(np.float32) / 32768.0
            seg = np.concatenate([seg, np.zeros(int(.6 * sr), np.float32)])
            it, _ = faster_whisper().transcribe(seg, language=lg, beam_size=5, word_timestamps=True, vad_filter=False,
                                                condition_on_previous_text=False)
            out = []
            for sg in it:
                for w in getattr(sg, "words", None) or []:
                    t = str(w.word).strip()
                    if t and float(w.start) < e - s:
                        out.append({"text": t, "start": round(s + float(w.start), 2), "end": round(min(e, s + float(w.end)), 2)})
            return out
        c = work / "chunk.wav"
        run(["ffmpeg", "-v", "error", "-y", "-ss", s, "-i", wav, "-t", e - s, "-af", "apad=pad_dur=0.6", c])
        run([wc[0], "-m", wc[1], "-f", c, "-l", lg, "-mc", "0", "-ml", "1", "-sow", "-ocsv", "-of", work / "chunk"])
        out = []
        for ln in (work / "chunk.csv").read_text("utf-8", errors="replace").splitlines()[1:]:
            m = re.match(r'(\d+),(\d+),"(.*)"$', ln)
            if m and m[3].strip() and int(m[1]) / 1000 < e - s:
                out.append({"text": m[3].strip(), "start": round(s + int(m[1]) / 1000, 2), "end": round(min(e, s + int(m[2]) / 1000), 2)})
        return out

    def broken(ws, s, e):
        t = [w["text"].lower().strip(".,।") for w in ws]
        return (any(len(set(t[i:i + 4])) == 1 for i in range(len(t) - 3)) or any(w["end"] - w["start"] > 2.5 for w in ws)
                or len(ws) < (e - s) * .8)
    for s, e in zip(cuts, cuts[1:]):
        ws = one(s, e, lang)
        if broken(ws, s, e):
            alt = one(s, e, "en" if lang != "en" else "hi")
            if not broken(alt, s, e): ws = alt
            else: bad.append([round(s, 2), round(e, 2)])
        words += ws
    for x in work.glob("chunk.*"): x.unlink()
    return words, bad


def prep(job, a):
    sp = next((p for p in sorted(job.iterdir()) if p.stem.lower() == "speaker" and p.suffix.lower() in VID), None)
    if not sp: die(f"put the raw talking clip at {job / 'speaker.mp4'}")
    if not probe(sp)["audio"]: die("the speaker clip has no sound")
    w = job / "work"; w.mkdir(exist_ok=True)
    d = probe(sp)["dur"]; keep = [[0, d]]
    if not a.keep_silence:
        keep, t = [], 0.0
        for s, e in silences(sp, a.noise, .35):
            e = e if e is not None else d
            ks, ke = t, min(d, max(s, 0) + .10)
            if ke - ks > .15: keep.append([ks, ke])
            t = max(ke, e - .08)
        if d - t > .15: keep.append([t, d])
        keep = keep or [[0, d]]
    vf = "scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,setsar=1,format=yuv420p"
    g = "".join(f"[0:v]trim={s:.3f}:{e:.3f},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS[a{i}];" for i, (s, e) in enumerate(keep))
    g += "".join(f"[v{i}][a{i}]" for i in range(len(keep))) + f"concat=n={len(keep)}:v=1:a=1[v][a];[v]fps={FPS},{vf}[vo]"
    print(f"speaker: {d:.1f}s, keeping {len(keep)} pieces")
    run(["ffmpeg", "-v", "error", "-y", "-i", sp, "-filter_complex", g, "-map", "[vo]", "-map", "[a]", "-c:v", "libx264", "-crf", "15", "-preset", "fast",
         "-g", "15", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", w / "speaker.mp4"])
    run(["ffmpeg", "-v", "error", "-y", "-i", w / "speaker.mp4", "-ar", "16000", "-ac", "1", w / "voice16.wav"])
    words, bad = transcribe(w / "voice16.wav", a.lang, w)
    (w / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=0), "utf-8")
    nd = probe(w / "speaker.mp4")["dur"]
    sheet(w / "speaker.mp4", w / "speaker_sheet.jpg", min(40, max(8, int(nd))), 8)
    inv = []
    ad = job / "assets"; (w / "sheets").mkdir(exist_ok=True)
    for i, f in enumerate(sorted(p for p in ad.rglob("*") if p.suffix.lower() in VID | IMG) if ad.exists() else []):
        p = probe(f); kind = "image" if f.suffix.lower() in IMG else "video"
        r = {"file": f.relative_to(ad).as_posix(), "kind": kind, "size": [p["w"], p["h"]]}
        if kind == "video":
            r["dur"] = round(p["dur"], 2); r["sheet"] = f"work/sheets/{i:02d}.jpg"
            sheet(f, job / r["sheet"], 12, 6, 220)
        inv.append(r)
    (w / "assets.json").write_text(json.dumps(inv, ensure_ascii=False, indent=1), "utf-8")
    print(f"\nprepared speaker: {nd:.2f}s   (all plan times refer to work/speaker.mp4)\nassets: {len(inv)}")
    print("words: " + " ".join(f"{x['start']:.2f}:{x['text']}" for x in words))
    if bad: print(f"\nWARNING: speech unclear at {bad}: ask the user what is said there, never guess.")


# ---------------------------------------------------------------- gradient background behind the speaker
def gradient(job, a):
    """Cut the speaker out and put a slowly drifting brand gradient behind. Best on a plain studio background."""
    import numpy as np
    from PIL import Image
    w = job / "work"; src = w / "speaker_original.mp4"; cut = w / "cut.webm"
    if not (w / "speaker.mp4").exists(): die("run prep first")
    if not src.exists(): shutil.copy(w / "speaker.mp4", src); cut.unlink(missing_ok=True)
    n = round(probe(src)["dur"] * FPS)
    if not cut.exists():
        print(f"cutting out the speaker, about {n / 3.1 / 60:.0f} min on CPU", flush=True)
        c, o = hf(["remove-background", str(src), "-o", str(w / "cut_tmp.webm"), "--quality", "best"], job)
        if c or not (w / "cut_tmp.webm").exists(): die("cut-out failed:\n" + o[-1500:])
        (w / "cut_tmp.webm").rename(cut)
    W_, H_ = 1400, 2300; y, x = np.mgrid[0:H_, 0:W_]; x = x / W_; y = y / H_
    img = np.array([34, 8, 92.]) * (1 - y[..., None]) + np.array([12, 3, 36.]) * y[..., None]
    for cx, cy, rad, col, k in ((.5, .34, .52, (142, 43, 255), .95), (.02, .95, .42, (78, 254, 0), .5), (1, .05, .36, (198, 242, 78), .38)):
        g = np.clip(1 - np.hypot((x - cx), (y - cy) * H_ / W_) / rad, 0, 1)[..., None] ** 1.6 * k
        img = img * (1 - g) + np.array(col, float) * g
    img += np.random.default_rng(7).normal(0, 2.2, img.shape)          # grain stops banding
    Image.fromarray(np.clip(img, 0, 255).astype("uint8")).save(w / "gradient.png")
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", FPS, "-i", w / "gradient.png", "-c:v", "libvpx-vp9", "-i", cut, "-i", src, "-filter_complex",
         f"[0:v]crop=1080:1920:'160+150*sin(t/4)':'190+170*cos(t/5)'[b];[1:v]fps={FPS}[f];[b][f]overlay=format=auto:shortest=1,format=yuv420p[v]", "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-g", "15", "-c:a", "copy", "-t", f"{n / FPS:.3f}", w / "speaker_gradient.mp4"])
    (w / "speaker_gradient.mp4").replace(w / "speaker.mp4")
    sheet(w / "speaker.mp4", w / "speaker_sheet.jpg", 16, 8)
    print("gradient background ready; check the edges in work/speaker_sheet.jpg, then build")


# ---------------------------------------------------------------- render
def hf(args, cwd):
    cmd = hf_cmd()
    r = subprocess.run([*cmd, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    o = r.stdout + r.stderr
    if r.returncode and re.search(r"Invalid HyperFrames plugin release|pins HyperFrames .* launcher runs", o) and len(cmd) > 1:
        BAD_HF.add(cmd[-1])   # that launcher won't start here: use the next way to HyperFrames from now on
        print("HyperFrames: an installed plugin copy refused to start (" + o.strip().splitlines()[-1][:160] + ") — using the regular HyperFrames instead", flush=True)
        r = subprocess.run([*hf_cmd(skip_skill=True), *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        o = r.stdout + r.stderr
    return r.returncode, o


def check(job, a):
    """HyperFrames check of the built project. Dies on errors unless --force."""
    proj = job / "project"
    if not (proj / "index.html").exists(): die("run build first")
    c, o = hf(["check", "--json"], proj)
    (job / "work" / "check.json").write_text(o, "utf-8")
    try:
        j = json.loads(o[o.index("{"):o.rindex("}") + 1])
    except ValueError: die("check gave no result:\n" + o[-1500:])
    errs = []

    def walk(x):
        if isinstance(x, dict):
            if x.get("severity") == "error": errs.append(f"{x.get('code') or x.get('rule')}: {x.get('message', '')[:200]} {x.get('selector', '')}")
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(j); errs = list(dict.fromkeys(errs))
    print("check ok:", j.get("ok"), "| errors:", len(errs)); [print("  -", e) for e in errs[:20]]
    if (errs or not j.get("ok")) and not a.force: die("fix these in plan.json or the scene file, then build and render again (details: work/check.json)")


def render(job, a):
    check(job, a)
    proj = job / "project"
    raw = job / "work" / "raw.mp4"; raw.unlink(missing_ok=True)
    c, o = hf(["render", "--output", str(raw)], proj)
    if c or not raw.exists(): die("render failed:\n" + o[-2500:])
    (job / "out").mkdir(exist_ok=True); out = job / "out" / f"{job.name}.mp4"
    run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-c:v", "copy", "-af", "loudnorm=I=-10:TP=-1:LRA=3,aresample=48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    e = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128=peak=true", "-vn", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    loud = (re.findall(r"I:\s+(-?[\d.]+) LUFS", e) or ["?"])[-1]; pk = (re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e) or ["?"])[-1]
    from PIL import Image, ImageDraw
    sc = json.loads((job / "work" / "stills.json").read_text()); ims = []; tmp = job / "work" / "_s.png"
    for n, t in sc:
        run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", out, "-frames:v", "1", "-vf", "scale=270:-2", tmp])
        im = Image.open(tmp).convert("RGB"); dr = ImageDraw.Draw(im); dr.rectangle((0, 456, 150, 480), fill="black"); dr.text((4, 458), f"{n} {t:.2f}", fill="yellow", font_size=17); ims.append(im)
    tmp.unlink(); o = Image.new("RGB", (6 * 270, math.ceil(len(ims) / 6) * 480))
    for i, im in enumerate(ims): o.paste(im, (i % 6 * 270, i // 6 * 480))
    o.save(job / "work" / "final_sheet.jpg", quality=88)
    print(f"DONE {out}\n{probe(out)['dur']:.2f}s  {loud} LUFS  peak {pk} dB\nlook at: {job / 'work' / 'final_sheet.jpg'}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("cmd", choices=["prep", "gradient", "build", "check", "render", "doctor"]); p.add_argument("job", type=Path, nargs="?")
    p.add_argument("--lang", default="hi"); p.add_argument("--keep-silence", action="store_true"); p.add_argument("--noise", type=int, default=-38); p.add_argument("--force", action="store_true")
    a = p.parse_args(); sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "doctor": doctor(); sys.exit(0)
    if a.job is None: die("give the job folder: python sb_ads.py " + a.cmd + " <job>")
    job = a.job.resolve()
    if not job.is_dir(): die(f"no such folder: {job}")
    if a.cmd == "prep": prep(job, a)
    elif a.cmd == "gradient": gradient(job, a)
    elif a.cmd == "check": check(job, a)
    elif a.cmd == "render": render(job, a)
    else:
        from builder import build
        root = sfx_root()
        if not (root / "media-use/audio/assets/sfx").is_dir():
            print("note: no sound effects here (the media-use skill isn't installed) — building without whoosh / pop / typing")
        build(job, run, probe, die, FPS, IMG, root)
