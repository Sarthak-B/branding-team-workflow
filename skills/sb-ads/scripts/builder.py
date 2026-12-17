"""plan.json -> HyperFrames project. Layout numbers were measured on the two SB reference ads (1080x1920)."""
import json, re, shutil
from pathlib import Path
from anims import ANIMS, BGS, C, I, J, POP, e, icon

W, H = 1080, 1920
TYPES = ("speaker", "split", "circle", "card", "asset", "stack3", "live", "anim", "cta")
DEFAULT_BG = {"circle": "lime", "card": "card", "anim": "violet", "split": "violet"}


def validate(job, plan, L, q, probe, IMG):
    S, err = plan["scenes"], []
    if not S: return ["no scenes"]
    for i, s in enumerate(S):
        s["start"], s["end"] = q(s["start"]), q(s["end"])
        n, an, ty = f"scene {i + 1} ({s.get('type')} at {s['start']})", s.get("anim"), s.get("type")
        assets = [a for a in [s.get("asset"), s.get("lower"), *s.get("assets", [])] if a]
        if ty not in TYPES: err.append(f"{n}: type must be one of {TYPES}")
        if s["end"] - s["start"] < .4: err.append(f"{n}: shorter than 0.4 s")
        if i and abs(s["start"] - S[i - 1]["end"]) > .001: err.append(f"{n}: must start at {S[i - 1]['end']}, where the last scene ends")
        if an and not an.get("file") and an.get("kind") not in ANIMS: err.append(f"{n}: anim.kind must be one of {sorted(ANIMS)}, or give anim.file")
        if ty in ("asset", "live") and not s.get("asset"): err.append(f"{n}: needs an asset")
        if ty in ("split", "circle") and not (s.get("asset") or an): err.append(f"{n}: needs an asset or an anim")
        if ty == "anim" and not an: err.append(f"{n}: needs an anim")
        if ty == "stack3" and len(s.get("assets", [])) != 3: err.append(f"{n}: needs exactly 3 assets")
        if s.get("bg") and s["bg"] not in BGS and not str(s["bg"]).startswith("#"): err.append(f"{n}: bg must be a #colour or one of {sorted(BGS)}")
        for a in assets:
            f = job / "assets" / a["file"]
            if not f.is_file(): err.append(f"{n}: asset not found: assets/{a['file']}")
            elif f.suffix.lower() not in IMG:
                d, need = probe(f)["dur"], (s["end"] - s["start"]) * a.get("speed", 1)
                if a.get("in", 0) + need > d + .1: err.append(f"{n}: {a['file']} is {d:.1f}s long, but {a.get('in', 0)} + {need:.1f}s is needed")
        for x in s.get("icons", []) + (an or {}).get("nodes", []):
            if x.get("icon", "bolt") not in I: err.append(f"{n}: unknown icon '{x.get('icon')}', use {sorted(I)}")
        for x in s.get("icons", []) + s.get("tags", []) + (an or {}).get("nodes", []):
            if not s["start"] - .01 <= x.get("at", s["start"]) < s["end"]: err.append(f"{n}: '{x.get('text') or x.get('label')}' at {x['at']} is outside the scene")
    if S[0]["start"] != 0: err.append("the first scene must start at 0")
    if S[-1]["end"] > L + .05: err.append(f"plan ends at {S[-1]['end']} but the speaker clip is {L:.2f}s")
    return err


def build(job, run, probe, die, FPS, IMG, SKILLS):
    pf, sp = job / "plan.json", job / "work" / "speaker.mp4"
    if not sp.exists(): die("run prep first")
    if not pf.exists(): die("write plan.json first (see references/plan.md)")
    try: plan = json.loads(pf.read_text("utf-8"))
    except ValueError as x: die(f"plan.json is not valid JSON: {x}")
    q = lambda t: round(round(float(t) * FPS) / FPS, 4)
    err = validate(job, plan, probe(sp)["dur"], q, probe, IMG)
    if err: die("plan.json:\n  - " + "\n  - ".join(err))
    S, opt, face = plan["scenes"], plan.get("options", {}), plan.get("face", {"x": .5, "y": .28})
    T, P = S[-1]["end"], job / "project"
    P.mkdir(exist_ok=True)
    for x in list(P.iterdir()):                       # empty it in place: an open preview may hold the folder itself
        try: shutil.rmtree(x) if x.is_dir() else x.unlink()
        except PermissionError: die(f"{x} is open in another program: close the preview or player, then build again")
    for d in ("assets/clips", "assets/sfx", "compositions"): (P / d).mkdir(parents=True, exist_ok=True)
    ban = opt.get("banner")
    bh, sy = (176, 850) if ban else (0, 800)          # banner height, split line
    body, css, js, sfx, stills, warn = [], [], [], [], [], []
    bx = {}   # scene → the ids of its media boxes (for the zoom transition)

    def clip(src, name, w, h, t, d, crop=None, speed=1, fit="cover"):
        w, h = int(w) // 2 * 2, int(h) // 2 * 2
        f = ["crop=iw*%f:ih*%f:iw*%f:ih*%f" % (crop[2], crop[3], crop[0], crop[1])] if crop else []
        if speed != 1: f.append(f"setpts=PTS/{speed}")
        base = ",".join(f + [f"fps={FPS}"])
        cover = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"
        if fit == "blur":
            vf = f"[0:v]{base},split[a][b];[a]{cover},gblur=sigma=40[g];[b]scale={w}:{h}:force_original_aspect_ratio=decrease[k];[g][k]overlay=(W-w)/2:(H-h)/2"
        else: vf = f"[0:v]{base},{cover}"
        vf += f",setsar=1,tpad=stop_mode=clone:stop_duration=1,format=yuv420p[v]"
        still = Path(src).suffix.lower() in IMG
        inp = ["-loop", "1", "-t", f"{d + .2:.3f}", "-i", src] if still else ["-ss", f"{t:.3f}", "-t", f"{d * speed + .2:.3f}", "-i", src]
        run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", vf, "-map", "[v]", "-an", "-t", f"{d + .1:.3f}",
             "-c:v", "libx264", "-crf", "15", "-preset", "fast", "-g", "15", P / "assets" / "clips" / f"{name}.mp4"])
        return f"assets/clips/{name}.mp4"

    def box(n, src, s, x, y, w, h, z, r=0, zoom=(1, 1.04)):
        d = round(s["end"] - s["start"], 4)
        bx.setdefault(id(s), []).append(n)
        css.append(f"#{n} {{ position: absolute; left: {x:.0f}px; top: {y:.0f}px; width: {w:.0f}px; height: {h:.0f}px; border-radius: {r}px; overflow: hidden; z-index: {z}; }}")
        css.append(f"#{n} div, #{n} video {{ width: 100%; height: 100%; display: block; object-fit: cover; }}")
        body.append(f'<div id="{n}"><div id="{n}-z"><video id="{n}-v" class="clip" src="{src}" muted playsinline data-start="{s["start"]}" data-duration="{d}" data-track-index="0"></video></div></div>')
        if zoom:
            f0, t0 = zoom if isinstance(zoom[0], dict) else ({"scale": zoom[0]}, {"scale": zoom[1]})
            js.append(f'tl.fromTo("#{n}-z", {json.dumps(f0)}, {{ ...{json.dumps(t0)}, duration: {d}, ease: "none" }}, {s["start"]});')

    def speaker(s, n, w, h, zoom=1.0, fy=.36):
        """Crop the speaker so the face sits at height fy of the box."""
        cw = min(1.0, 1 / zoom)
        ch = cw * W * h / w / H
        if ch > 1: cw, ch = cw / ch, 1.0
        x, y = min(max(face["x"] - cw / 2, 0), 1 - cw), min(max(face["y"] - ch * fy, 0), 1 - ch)
        return clip(sp, n, w, h, s["start"], s["end"] - s["start"], [x, y, cw, ch])

    MOT = {"none": False, "zoomin": ({"scale": 1}, {"scale": 1.15}), "zoomout": ({"scale": 1.15}, {"scale": 1}),
           "panl": ({"scale": 1.14, "x": 40}, {"scale": 1.14, "x": -40}), "panr": ({"scale": 1.14, "x": -40}, {"scale": 1.14, "x": 40})}

    def mo(a, dflt):   # the asset's movement, chosen in Editing Studio's check (auto = the layout's own slow push)
        m = (a or {}).get("motion")
        return MOT[m] if m in MOT else dflt

    def media(s, a, n, w, h):
        return clip(job / "assets" / a["file"], n, w, h, a.get("in", 0), s["end"] - s["start"], a.get("crop"), a.get("speed", 1), a.get("fit", "cover"))

    def host(name, start, dur, z, kind, tr):
        css.append(f"#{name} {{ z-index: {z}; }}")
        body.append(f'<div id="{name}" data-composition-id="{name}" data-composition-src="compositions/{name}.html" data-start="{start}" data-duration="{round(dur, 4)}" data-track-index="{tr}" data-track-kind="{kind}" data-width="{W}" data-height="{H}"></div>')

    def comp(name, start, dur, z, h_, c_, j_, kind="graphics", tr=2):
        (P / "compositions" / f"{name}.html").write_text(f'''<template>
  <style>
    #root {{ position: absolute; inset: 0; font-family: "Inter"; }}
    #root * {{ box-sizing: border-box; margin: 0; }}
{c_}
  </style>
  <div id="root" data-composition-id="{name}" data-width="{W}" data-height="{H}">
{h_}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{j_}
    window.__timelines["{name}"] = tl;
  </script>
</template>
''', "utf-8")
        host(name, start, dur, z, kind, tr)

    def snd(name, t, vol):
        if opt.get("sfx", True) and 0 <= t < T - .1: sfx.append((name, round(t, 3), vol))

    for i, s in enumerate(S):
        n, ty, st, D, z = f"s{i + 1:02d}", s["type"], s["start"], round(s["end"] - s["start"], 4), 10 + i * 10
        a, an, zm = s.get("asset"), s.get("anim"), s.get("zoom", 1.0)
        stills.append([n, round(st + D * .72, 2)])
        oh = oc = oj = ""
        bg = s.get("bg", DEFAULT_BG.get(ty, "black"))
        css.append(f"#{n}-bg {{ position: absolute; inset: 0; z-index: {z}; background: {BGS.get(bg, bg)}; }}")
        body.append(f'<div id="{n}-bg" class="clip" data-start="{st}" data-duration="{D}" data-track-index="1" data-layout-ignore></div>')
        reg = (0, bh, W, H - bh)
        tagx, tagy = 130, 980 + bh // 2
        if ty == "anim" and opt.get("captions", True) and s.get("captions") is not False: reg = (0, bh + 50, W, 1290 - bh)   # caption zone below

        # ---- layouts
        if ty in ("speaker", "cta"): box(n + "sp", speaker(s, n + "sp", W, H, zm), s, 0, 0, W, H, z + 1)
        elif ty == "split":
            reg = (0, bh, W, sy - bh)
            if a: box(n + "a", media(s, a, n + "a", W, sy - bh), s, 0, bh, W, sy - bh, z + 1, 0, mo(a, (1, 1.04)))
            if s.get("lower"): box(n + "lo", media(s, s["lower"], n + "lo", W, H - sy), s, 0, sy, W, H - sy, z + 4)
            else: box(n + "sp", speaker(s, n + "sp", W, H - sy, zm, .34), s, 0, sy, W, H - sy, z + 4)
        elif ty == "circle":
            if s.get("side", "top") == "top": d, cx, cy, reg = 480, 300, 70 + bh, (90, 590 + bh, 560, 1230 - bh)
            else: d, cx, cy, reg = 420, 30, 300 + bh, (250, 200 + bh, 780, 1600 - bh)
            tagx, tagy = 540, reg[1] + 150
            if a: box(n + "a", media(s, a, n + "a", reg[2], reg[3]), s, *reg, z + 1, s.get("radius", 70), mo(a, (1, 1.04)))
            box(n + "sp", speaker(s, n + "sp", d, d, s.get("zoom", 1.35), .42), s, cx, cy, d, d, z + 4, d // 2, None)
            oh += f'<div id="{n}rg"></div>'
            oc += f"#{n}rg{{position:absolute;left:{cx - 10}px;top:{cy - 10}px;width:{d + 20}px;height:{d + 20}px;border-radius:50%;border:12px solid {C['green']};box-shadow:0 0 34px rgba(78,254,0,.45)}}\n"
            oj += f'tl.fromTo("#{n}rg",{{opacity:0,scale:1.12}},{{opacity:1,scale:1,duration:.25,ease:"power3.out"}},0);\n'
        elif ty == "card": box(n + "sp", speaker(s, n + "sp", 1020, 1270, zm, .34), s, 30, 24 + bh, 1020, 1270, z + 1, 14)
        elif ty == "asset": box(n + "a", media(s, a, n + "a", W, H - bh), s, 0, bh, W, H - bh, z + 1, 0, mo(a, (1, 1.08)))
        elif ty == "stack3":
            hh = (H - bh) / 3
            for k, x in enumerate(s["assets"]): box(f"{n}a{k}", media(s, x, f"{n}a{k}", W, hh), s, 0, bh + k * hh, W, hh + 1, z + 1 + k, 0, (1, 1.08) if k % 2 == 0 else (1.08, 1))
        elif ty == "live":
            y, t = 330 + bh // 2, s.get("title", "LIVE WORKSHOP")
            box(n + "a", media(s, a, n + "a", 1040, 1780 - y), s, 20, y, 1040, 1780 - y, z + 1, 24, mo(a, (1, 1.04)))
            oh += f'<div id="{n}lt"><i></i><span id="{n}lx"></span></div>'
            oc += f"#{n}lt{{position:absolute;left:110px;top:{y - 96}px;height:80px;display:flex;align-items:center;gap:22px;color:#fff;font-size:72px;font-weight:900;font-style:italic;white-space:nowrap}}#{n}lt i{{width:30px;height:30px;border-radius:50%;background:#ff1b1b}}\n"
            oj += f'const {n}p={{n:0}},{n}e=document.querySelector("#{n}lx");tl.to({n}p,{{n:{len(t)},duration:{min(.9, D * .45):.2f},ease:"none",onUpdate:()=>{{{n}e.textContent={J(t)}.slice(0,Math.round({n}p.n))}}}},.05);\ntl.fromTo("#{n}lt i",{{opacity:1}},{{opacity:.25,duration:.35,yoyo:true,repeat:{int(D / .35)}}},0);\n'
            snd("typing", st, .25)

        # ---- animation layer
        if an and an.get("file"):
            f, cid = job / an["file"], n + "-anim"
            if not f.is_file(): die(f"{n}: animation file not found: {an['file']}")
            txt = f.read_text("utf-8").replace("__ID__", cid).replace("__D__", str(D))
            if f'data-composition-id="{cid}"' not in txt or f'__timelines["{cid}"]' not in txt: die(f'{an["file"]}: needs data-composition-id="__ID__" and window.__timelines["__ID__"] = tl')
            (P / "compositions" / f"{cid}.html").write_text(txt, "utf-8")
            host(cid, st, D, z + 2, "graphics", 2)
        elif an:
            x, y, w, h = reg
            p = n + "n"
            for nd in an.get("nodes", []):
                if "at" in nd: nd["_t"] = max(0, nd["at"] - st)
            if ty == "split" and (s.get("timer") or s.get("hook_boxes")): an["_left"] = 450   # keep the left side free
            h_, c_, j_ = ANIMS[an["kind"]](p, an, w, h, D)
            comp(n + "-anim", st, D, z + 2, f'<div id="{p}rg" data-layout-allow-overflow><div id="{p}cm">{h_}</div></div>',
                 f"#{p}rg{{position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;overflow:hidden}}#{p}cm{{position:absolute;inset:0}}\n" + c_,
                 j_ + f'\ntl.fromTo("#{p}cm",{{scale:1}},{{scale:1.04,duration:{D},ease:"none"}},0);')
            if an["kind"] in ("phone_chat", "domain"): snd("typing", st + D * .12, .22)
            if an["kind"] == "checkout": snd("chime", st + D * .58, .35)
            if an["kind"] == "flow":
                for k, nd in enumerate(an["nodes"]): snd("pop", st + nd.get("_t", k * D * .75 / len(an["nodes"])), .3)

        # ---- word-timed overlays
        tg = s.get("tags", [])
        for k, x in enumerate(tg):
            t, lead = max(0, x.get("at", st + .1 + k * (D - .4) / len(tg)) - st), x.get("style") == "lime"
            oh += f'<div id="{n}t{k}" class="{n}tg" style="top:{tagy + k * 106}px;{"background:" + C["green"] + ";color:#071000" if lead else ""}">{e(x["text"])}</div>'
            oj += f'tl.fromTo("#{n}t{k}",{{opacity:0,x:-120}},{{opacity:1,x:0,duration:.2,ease:"power3.out"}},{t:.2f});\n'
            snd("pop", st + t, .3)
        if tg: oc += f'.{n}tg{{position:absolute;left:{tagx}px;padding:12px 24px;border-radius:14px;background:#050805;color:{C["green"]};font-weight:900;font-style:italic;font-size:46px;line-height:1.15;white-space:nowrap;text-transform:uppercase;box-shadow:0 10px 26px rgba(0,0,0,.3)}}\n'
        ic = s.get("icons", [])
        for k, x in enumerate(ic):
            t, (row, col) = max(0, x.get("at", st + .1 + k * (D - .4) / len(ic)) - st), divmod(k, 4)
            cnt = min(4, len(ic) - row * 4)
            x0 = (W - (cnt * 220 + (cnt - 1) * 18)) / 2
            oh += f'<div id="{n}i{k}" class="{n}ic" style="left:{x0 + col * 238:.0f}px;top:{1150 + bh // 2 + row * 238}px">{icon(x.get("icon", "bolt"), 104)}<span>{e(x["label"])}</span></div>'
            oj += f'tl.fromTo("#{n}i{k}",{POP},{t:.2f});\n'
            snd("pop", st + t, .3)
        if ic: oc += f'.{n}ic{{position:absolute;width:220px;height:220px;border-radius:36px;background:linear-gradient(180deg,#6A35FF,#4312C4);border:3px solid #7d55ff;box-shadow:0 16px 40px rgba(20,0,80,.45);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;color:#fff;font-weight:700;font-size:29px;line-height:1.1;text-align:center;text-transform:uppercase}}\n'
        hb = [x if isinstance(x, dict) else {"text": x} for x in s.get("hook_boxes", [])]
        for k, x in enumerate(hb):
            t = max(0, x.get("at", st + .1 + k * .35) - st)
            oh += f'<div id="{n}h{k}" class="{n}hb" data-layout-allow-occlusion style="top:{bh + 190 + k * 104}px"><span data-layout-allow-overlap>{e(x["text"])}</span></div>'
            oj += f'tl.fromTo("#{n}h{k}",{{opacity:0,y:46,scaleY:.3}},{{opacity:1,y:0,scaleY:1,duration:.2,ease:"power3.out"}},{t:.2f});\n'
            snd("pop", st + t, .3)
        if hb: oc += f".{n}hb{{position:absolute;left:70px;width:700px}}.{n}hb span{{display:inline-block;background:#fff;color:{C['ink']};font-weight:900;font-style:italic;font-size:64px;line-height:1;padding:14px 24px;white-space:nowrap;text-transform:uppercase}}\n"
        tm = s.get("timer")
        if tm:
            m, sec = map(int, tm["from"].split(":"))
            tot, u = m * 60 + sec, min(tm.get("until", s["end"] - .4), s["end"]) - st
            oh += f'<div id="{n}tm" data-layout-allow-overlap>{e(tm["from"])}</div>'
            oc += f"#{n}tm{{position:absolute;left:50px;top:{bh + 190}px;width:360px;height:156px;border-radius:18px;background:#000;color:#ff2a2a;font-weight:900;font-size:104px;display:grid;place-items:center;font-variant-numeric:tabular-nums}}\n"
            oj += f'const {n}m={{v:{tot}}},{n}b=document.querySelector("#{n}tm");tl.to({n}m,{{v:0,duration:{u:.2f},ease:"none",onUpdate:()=>{{const v=Math.round({n}m.v);{n}b.textContent=Math.floor(v/60)+":"+String(v%60).padStart(2,"0");{n}b.style.color=v>{tot * .6:.0f}?"#ff2a2a":v>{tot * .25:.0f}?"#ffe12a":"{C["green"]}"}}}},0);\n'
        if ty == "cta":
            ct = opt.get("cta", {})
            b, sub = s.get("button", ct.get("button", "REGISTER NOW")), s.get("sub", ct.get("sub"))
            oh = f'<div id="{n}gr" data-layout-ignore></div>' + oh
            oc += f"#{n}gr{{position:absolute;inset:0;background:linear-gradient(180deg,transparent 50%,rgba(0,0,0,.94) 88%)}}\n"
            if b:
                oh += f'<div id="{n}bt">{e(b)}</div>'
                oc += f"#{n}bt{{position:absolute;left:230px;width:620px;top:1330px;height:150px;border-radius:75px;background:{C['red']};color:#fff;font-weight:900;font-style:italic;font-size:62px;display:grid;place-items:center}}\n"
                oj += f'tl.fromTo("#{n}bt",{{scale:.6,opacity:0}},{{scale:1,opacity:1,duration:.3,ease:"back.out(1.8)"}},.1);\n'
                k = 1.0
                while k < D - .4:
                    oj += f'tl.fromTo("#{n}bt",{{scale:1}},{{scale:1.06,duration:.16,yoyo:true,repeat:1,immediateRender:false}},{k:.2f});\n'
                    k += 1.2
                for k, x in enumerate((90, 880)):
                    oh += f'<svg id="{n}ar{k}" style="position:absolute;left:{x}px;top:1290px" width="110" height="220" viewBox="0 0 110 220"><path d="M37 0h36v128h37L55 220 0 128h37z" fill="#FF1E0A"/></svg>'
                    oj += f'tl.fromTo("#{n}ar{k}",{{y:0}},{{y:34,duration:.4,ease:"sine.inOut",yoyo:true,repeat:{int(D / .4)}}},{k * .15});\n'
            if sub:
                oh += f'<div id="{n}sb">{e(sub)}</div>'
                oc += f"#{n}sb{{position:absolute;left:110px;width:860px;top:1545px;text-align:center;color:#fff;font-weight:700;font-size:48px}}\n"
                oj += f'tl.fromTo("#{n}sb",{{opacity:0,y:24}},{{opacity:1,y:0,duration:.25}},.35);\n'
        if oh: comp(n + "-over", st, D, z + 6, oh, oc, oj, tr=3)

        # ---- transition into this scene
        tr = s.get("in", "cut")
        if i and tr == "flash":
            comp(n + "-tr", round(st - .0333, 4), .1, 900, f'<div id="{n}fx" data-layout-ignore></div>', f"#{n}fx{{position:absolute;inset:0;background:#fff}}", f'tl.fromTo("#{n}fx",{{opacity:1}},{{opacity:1,duration:.1}},0);', tr=4)
        elif i and tr == "leak":
            comp(n + "-tr", round(st - .25, 4), .5, 900, f'<div id="{n}fx" data-layout-ignore></div>',
                 f"#{n}fx{{position:absolute;inset:0;background:radial-gradient(circle at 10% 70%,#FFD08A,#FF7A1E 40%,rgba(160,30,60,.75))}}",
                 f'tl.fromTo("#{n}fx",{{opacity:0}},{{opacity:.92,duration:.25,ease:"power2.in"}},0);tl.to("#{n}fx",{{opacity:0,duration:.23,ease:"power2.out"}},.25);', tr=4)
        elif i and tr == "fade":   # dip through black
            comp(n + "-tr", round(max(0, st - .2), 4), .4, 900, f'<div id="{n}fx" data-layout-ignore></div>', f"#{n}fx{{position:absolute;inset:0;background:#000}}",
                 f'tl.fromTo("#{n}fx",{{opacity:0}},{{opacity:1,duration:.2,ease:"power1.in"}},0);tl.to("#{n}fx",{{opacity:0,duration:.2,ease:"power1.out"}},.2);', tr=4)
        elif i and tr == "whip":   # a light streak sweeps across the cut
            comp(n + "-tr", round(max(0, st - .15), 4), .3, 900, f'<div id="{n}fx" data-layout-ignore></div>',
                 f"#{n}fx{{position:absolute;top:0;left:0;width:{W * 2}px;height:{H}px;background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,255,255,.9) 45%,rgba(255,255,255,.9) 55%,rgba(255,255,255,0));filter:blur(18px)}}",
                 f'tl.fromTo("#{n}fx",{{x:-{W * 2}}},{{x:{W},duration:.3,ease:"power2.inOut"}},0);', tr=4)
        elif i and tr == "zoom" and bx.get(id(s)):   # the new shot punches in
            js.append(f'tl.fromTo({J(", ".join("#" + b for b in bx[id(s)]))},{{scale:1.22}},{{scale:1,duration:.38,ease:"power3.out"}},{st});')
        if i and tr in ("flash", "leak", "whip", "zoom"): snd("whoosh-short", st - .15, .35)
        elif i and tr == "fade": snd("whoosh-short", st - .2, .2)

    # ---- captions: upcoming words grey, spoken words black
    caps = plan.get("captions", []) if opt.get("captions", True) else []
    ch = cj = ""
    for k, c in enumerate(caps):
        a0, b0 = float(c["start"]), float(c["end"])
        sc = next((s for s in S if s["start"] <= a0 + .05 < s["end"]), None)
        if not sc or sc.get("captions") is False or (sc["type"] == "circle" and sc.get("tags")): continue
        b0 = min(b0, sc["end"], float(caps[k + 1]["start"]) if k + 1 < len(caps) else T)
        if b0 - a0 < .2: warn.append(f"caption '{c['text']}' has only {b0 - a0:.2f}s before the next one or the cut: dropped"); continue
        ws = c["text"].split()
        if len(ws) > 5: warn.append(f"caption '{c['text']}' is over 5 words")
        y = sc.get("caption_y", {"split": sy - 44, "card": 1030 + bh // 2, "anim": 1380}.get(sc["type"], 1150))
        ch += f'<div id="cp{k}" class="cp" style="top:{y}px"><span class="cb">' + " ".join(f'<span class="w">{e(w)}</span>' for w in ws) + "</span></div>\n"
        cj += f'tl.set("#cp{k}",{{opacity:1}},{max(a0, .02):.2f});tl.set("#cp{k}",{{opacity:0}},{b0:.2f});\n'
        tot, t = sum(len(w) + 2 for w in ws), a0
        for m, w in enumerate(ws):
            cj += f'tl.fromTo("#cp{k} .w:nth-child({m + 1})",{{color:"{C["grey"]}"}},{{color:"{C["ink"]}",duration:.06}},{max(t, .03):.2f});\n'
            t += (b0 - a0) * .85 * (len(w) + 2) / tot
    if ch:
        comp("captions", 0, T, 950, ch, f".cp{{position:absolute;left:0;width:{W}px;text-align:center;opacity:0}}.cb{{display:inline-block;background:#fff;border-radius:12px;padding:14px 30px;font-size:54px;line-height:1.15;font-weight:700;letter-spacing:-1.5px;white-space:nowrap;box-shadow:4px 5px 0 rgba(0,0,0,.85)}}", cj, "captions", 5)
    if ban:
        comp("banner", 0, T, 960, f'<div id="bn">{"<br>".join(e(x.strip()) for x in ban.split("|"))}</div>',
             f'#bn{{position:absolute;left:0;top:0;width:{W}px;height:{bh}px;background:#FF0000;color:#fff;font-family:"League Gothic";font-size:88px;line-height:.94;text-align:center;text-transform:uppercase;display:grid;place-items:center}}',
             'tl.fromTo("#bn",{opacity:1},{opacity:1,duration:.1},0);', tr=6)

    # ---- sound
    run(["ffmpeg", "-v", "error", "-y", "-i", sp, "-vn", "-t", T, "-c:a", "aac", "-b:a", "256k", P / "assets" / "voice.m4a"])
    body.append(f'<audio id="voice" src="assets/voice.m4a" data-start="0" data-duration="{T}" data-track-index="10" data-volume="1"></audio>')
    mu = next((job / f"music{x}" for x in (".mp3", ".wav", ".m4a") if (job / f"music{x}").exists()), None)
    if mu:
        run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", mu, "-vn", "-t", T, "-af", f"loudnorm=I=-16,afade=t=out:st={max(T - 1, 0):.2f}:d=1", "-ar", "48000", "-c:a", "aac", P / "assets" / "music.m4a"])
        body.append(f'<audio id="music" src="assets/music.m4a" data-start="0" data-duration="{T}" data-track-index="11" data-volume="{opt.get("music_volume", .14)}"></audio>')
    sd, lanes, durs = SKILLS / "media-use/audio/assets/sfx", [], {}
    for k, (f, t, v) in enumerate(sorted(sfx, key=lambda x: x[1])):
        src = sd / f"{f}.mp3"
        if not src.exists(): continue
        if f not in durs: shutil.copy(src, P / "assets/sfx"); durs[f] = probe(src)["dur"]
        d = round(min(durs[f], 1.4 if f == "typing" else 2, T - t), 3)
        lane = next((x for x, en in enumerate(lanes) if en <= t), len(lanes))
        if lane == len(lanes): lanes.append(0)
        lanes[lane] = t + d
        body.append(f'<audio id="fx{k}" src="assets/sfx/{f}.mp3" data-start="{t}" data-duration="{d}" data-track-index="{12 + lane}" data-volume="{v}"></audio>')

    nl = "\n      "
    (P / "index.html").write_text(f'''<!doctype html>
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {W}px; height: {H}px; overflow: hidden; background: #000; }}
      #root {{ position: relative; width: 100%; height: 100%; overflow: hidden; }}
      {nl.join(css)}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{T}" data-width="{W}" data-height="{H}">
      {nl.join(body)}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      {nl.join(js)}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
''', "utf-8")
    slug = re.sub(r"[^a-z0-9]+", "-", job.name.lower()).strip("-") or "ad"
    (P / "package.json").write_text(json.dumps({"name": slug, "private": True, "type": "module"}), "utf-8")
    (P / "meta.json").write_text(json.dumps({"id": slug, "name": slug}), "utf-8")
    (P / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}, "media": {"autoProxy": True}, "authoringSkill": "hyperframes"}), "utf-8")
    (job / "work" / "stills.json").write_text(json.dumps(stills))

    seen = sum(s["end"] - s["start"] for s in S if s["type"] in ("speaker", "cta", "card", "circle") or (s["type"] == "split" and not s.get("lower")))
    real = sum(bool(s.get("asset") or s.get("assets")) for s in S)
    print(f"built {len(S)} scenes, {T:.2f}s | a new shot every {T / len(S):.1f}s | speaker visible {seen / T:.0%} | real assets in {real} scenes, animation in {sum(bool(s.get('anim')) for s in S)} | music: {'yes' if mu else 'no file given'}")
    for s in S:
        if s["end"] - s["start"] > 5 and s["type"] not in ("cta", "circle") and not (s.get("tags") or s.get("icons")):
            warn.append(f"{s['type']} at {s['start']} holds {s['end'] - s['start']:.1f}s with nothing new")
    for x in warn: print("  note:", x)
