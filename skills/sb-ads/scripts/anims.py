"""SB_ADS look: colours, backgrounds, icons, and the built-in HyperFrames animations."""
import html, json

C = dict(green="#4EFE00", lime="#C6F24E", purple="#5126CD", ink="#0B0B10", red="#F0142F", grey="#C6C6CC")
BGS = {
    "lime": "radial-gradient(circle, rgba(90,130,40,.16) 2px, transparent 2.6px) 0 0/26px 26px, #E6FFC0",
    "green": "linear-gradient(180deg,#BDF78F,#97C56F)",
    "purple": "#5126CD",
    "violet": "radial-gradient(circle, rgba(255,255,255,.14) 2px, transparent 2.6px) 0 0/36px 36px, radial-gradient(circle at 50% 40%,#8E2BFF,#7600F4 50%,#5A00C8)",
    "aurora": "radial-gradient(circle at 12% 12%,rgba(78,254,0,.55),transparent 42%), radial-gradient(circle at 92% 88%,rgba(198,242,78,.4),transparent 40%), linear-gradient(160deg,#3B12B0,#7600F4 55%,#2A0A78)",
    "night": "radial-gradient(circle at 85% 10%,#8E2BFF,transparent 48%), radial-gradient(circle at 10% 90%,rgba(78,254,0,.35),transparent 42%), linear-gradient(180deg,#1B0640,#0A0220)",
    "dark": "radial-gradient(circle at 50% 35%,#12301a,#050807 70%)",
    "black": "#000",
    "card": "radial-gradient(circle, rgba(0,0,0,.28) 2px, transparent 2.6px) 0 0/16px 16px, linear-gradient(180deg,#BDF78F 0%,#7FA862 55%,#0A0F08 88%)",
}
I = {  # 24x24 line icons
    "website": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M2 9h20M6 13h6M6 16h4"/><rect x="15" y="12" width="4" height="5"/>',
    "funnel": '<path d="M3 4h18l-7 9v7l-4-2v-5z"/>',
    "course": '<rect x="2" y="4" width="20" height="14" rx="2"/><path d="M10 8l5 3-5 3zM7 21h10"/>',
    "checkout": '<circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l3 12h11l2-8H6"/>',
    "lead": '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-7 7-7s7 3 7 7M19 8v6M16 11h6"/>',
    "data": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "payment": '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/>',
    "sales": '<path d="M3 17l6-6 4 4 8-9M15 6h6v6"/>',
    "domain": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "mail": '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "phone": '<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M10 18h4"/>',
    "chat": '<path d="M3 4h18v13H10l-5 4v-4H3z"/><path d="M8 9h8M8 12h5"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-7 8-7s8 3 8 7"/>',
    "idea": '<path d="M9 18h6M10 21h4M8 15a6 6 0 118 0v1H8z"/>',
    "bolt": '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
    "live": '<circle cx="12" cy="12" r="3"/><path d="M6 6a8 8 0 000 12M18 6a8 8 0 010 12"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "check": '<path d="M4 12l5 5L20 6"/>',
}
POP = "{opacity:0,y:50,scale:.8},{opacity:1,y:0,scale:1,duration:.28,ease:'back.out(1.8)'}"


def e(s): return html.escape(str(s))
def J(x): return json.dumps(x, ensure_ascii=False).replace("</", "<\\/")


def icon(n, size, col="#fff", sw=2):
    return f'<svg width="{size:.0f}" height="{size:.0f}" viewBox="0 0 24 24" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">{I[n]}</svg>'


# Each animation returns (html, css, js). P = id prefix, w/h = region size, D = scene length in seconds.
def phone_chat(P, o, w, h, D):
    steps = o.get("steps", ["Understanding your business", "Designing brand style", "Writing page copy", "Building landing page", "Building sales page", "Building checkout"])
    prompt = o.get("prompt", "Build a complete sales funnel for my online coaching business")
    full = h > 900
    pw = min(800, w - 160) if "_left" not in o else w - o["_left"] - 40
    left = o.get("_left", (w - pw) / 2)
    ph = min(h - 120, 1500) if full else 1500
    top = (h - ph) / 2 if full else 50
    t1 = D * .42
    li = "".join(f'<div id="{P}st{i}" class="{P}st"><b>{icon("check", 26, C["ink"], 4)}</b>{e(s)}</div>' for i, s in enumerate(steps))
    H = f'''<div id="{P}ph" data-layout-allow-overflow>
<div class="{P}hd"><i>{icon("funnel", 40, C["ink"], 2.4)}</i><div><b>{e(o.get("app", "FunnelBuilder Agent"))}</b><small>AI FUNNEL BUILDER</small></div></div>
<div id="{P}pr"><span id="{P}tx"></span></div><div id="{P}bx">{li}</div></div>'''
    css = f'''#{P}ph{{position:absolute;left:{left:.0f}px;top:{top:.0f}px;width:{pw}px;height:{ph:.0f}px;background:{C["ink"]};border:14px solid #24242a;border-radius:76px;box-shadow:0 40px 90px rgba(0,0,0,.35);color:#fff;overflow:hidden;padding:54px 44px}}
.{P}hd{{display:flex;gap:20px;align-items:center;font-size:32px}}
.{P}hd i{{width:68px;height:68px;border-radius:18px;background:{C["green"]};display:grid;place-items:center}}
.{P}hd small{{display:block;font-size:20px;color:{C["lime"]};letter-spacing:2px}}
#{P}pr{{margin-top:40px;background:#2c3b12;border-radius:30px;padding:30px;font-size:34px;line-height:1.4;min-height:156px}}
#{P}bx{{margin-top:30px;background:#17171f;border-radius:30px;padding:20px 32px}}
.{P}st{{display:flex;gap:20px;align-items:center;font-size:33px;padding:13px 0}}
.{P}st b{{width:40px;height:40px;border-radius:50%;background:{C["lime"]};display:grid;place-items:center;flex:none}}'''
    js = f'''const {P}p={{n:0}},{P}s={J(prompt)},{P}e=document.querySelector("#{P}tx");
tl.fromTo("#{P}ph",{{y:140,opacity:0}},{{y:0,opacity:1,duration:.3,ease:"power3.out"}},0);
tl.to({P}p,{{n:{P}s.length,duration:{t1 * .8:.2f},ease:"none",onUpdate:()=>{{{P}e.textContent={P}s.slice(0,Math.round({P}p.n))}}}},{t1 * .15:.2f});
tl.fromTo("#{P}bx",{{opacity:0,y:40}},{{opacity:1,y:0,duration:.2}},{t1:.2f});
'''
    gap = max(D - t1 - .5, .1) / max(len(steps), 1)
    for i in range(len(steps)):
        t = t1 + .1 + i * gap
        js += f'tl.fromTo("#{P}st{i}",{{opacity:0,x:-20}},{{opacity:1,x:0,duration:.15}},{t:.2f});tl.fromTo("#{P}st{i} b",{{scale:0}},{{scale:1,duration:.2,ease:"back.out(2.5)"}},{t + min(.25, gap * .6):.2f});\n'
    return H, css, js


def counter(P, o, w, h, D):
    dur = min(o.get("count", 1.2), D * .75)
    dec = int(o.get("decimals", 0))
    pre, suf = o.get("prefix", ""), o.get("suffix", "")
    H = f'<div id="{P}c"><div id="{P}n">{e(pre)}0{e(suf)}</div><div id="{P}l">{e(o.get("label", ""))}</div></div>'
    css = f'''#{P}c{{position:absolute;left:60px;width:{w - 120}px;top:{h * .34:.0f}px;text-align:center;color:#fff}}
#{P}n{{font-family:"League Gothic";font-size:330px;line-height:1;color:{C["lime"]}}}
#{P}l{{font-size:56px;font-weight:700;margin-top:20px}}'''
    js = f'''const {P}p={{n:0}},{P}e=document.querySelector("#{P}n");
tl.to({P}p,{{n:{float(o["to"])},duration:{dur:.2f},ease:"power3.out",onUpdate:()=>{{{P}e.textContent={J(pre)}+{P}p.n.toLocaleString("en-IN",{{minimumFractionDigits:{dec},maximumFractionDigits:{dec}}})+{J(suf)}}}}},.05);
tl.fromTo("#{P}c",{{scale:.8,opacity:0}},{{scale:1,opacity:1,duration:.3,ease:"back.out(1.6)"}},0);
tl.fromTo("#{P}l",{{opacity:0,y:24}},{{opacity:1,y:0,duration:.25}},{dur * .5:.2f});'''
    return H, css, js


def flow(P, o, w, h, D):
    ns = o["nodes"]
    n = len(ns)
    ch = min(250, (h - 120) / n - 50)
    gap = min(70, (h - 120 - ch * n) / max(n - 1, 1))
    y0 = (h - (ch * n + gap * (n - 1))) / 2
    H = js = ""
    for i, x in enumerate(ns):
        t = x.get("_t", i * D * .75 / n)
        y = y0 + i * (ch + gap)
        if i:
            H += f'<div id="{P}a{i}" class="{P}a" style="top:{y - gap:.0f}px;height:{gap:.0f}px"></div>'
            js += f'tl.fromTo("#{P}a{i}",{{scaleY:0,transformOrigin:"50% 0%"}},{{scaleY:1,duration:.15,ease:"none"}},{max(0, t - .12):.2f});\n'
        H += f'<div id="{P}n{i}" class="{P}n" style="top:{y:.0f}px"><i>{icon(x.get("icon", "bolt"), ch * .42)}</i><span>{e(x["label"])}</span><b id="{P}k{i}">{icon("check", 34, C["ink"], 4)}</b></div>'
        js += f'tl.fromTo("#{P}n{i}",{POP},{t:.2f});tl.fromTo("#{P}k{i}",{{scale:0}},{{scale:1,duration:.22,ease:"back.out(2.5)"}},{max(0, min(t + .3, D - .3)):.2f});\n'
    css = f'''.{P}n{{position:absolute;left:{(w - 780) / 2:.0f}px;width:780px;height:{ch:.0f}px;background:#fff;border-radius:36px;box-shadow:0 24px 60px rgba(0,0,0,.28);display:flex;align-items:center;gap:36px;padding:0 40px;font-size:{min(56, ch * .3):.0f}px;font-weight:700;color:{C["ink"]}}}
.{P}n i{{width:{ch * .66:.0f}px;height:{ch * .66:.0f}px;border-radius:28px;background:{C["purple"]};display:grid;place-items:center;flex:none}}
.{P}n span{{flex:1}}.{P}n b{{width:56px;height:56px;border-radius:50%;background:{C["lime"]};display:grid;place-items:center;flex:none}}
.{P}a{{position:absolute;left:{w / 2 - 5:.0f}px;width:10px;background:{C["lime"]}}}'''
    return H, css, js


def title(P, o, w, h, D):
    big, sub = o["big"], o.get("sub")
    fs = min(330, 2250 / max(len(big), 6))
    top = o.get("top", h * .36)
    H = f'<div id="{P}b">' + "".join(f'<span>{"&nbsp;" if c == " " else e(c)}</span>' for c in big) + "</div>"
    css = f'''#{P}b{{position:absolute;left:0;width:{w}px;top:{top:.0f}px;text-align:center;color:#fff;font-family:"League Gothic";font-size:{fs:.0f}px;line-height:1;white-space:nowrap;text-transform:uppercase}}#{P}b span{{display:inline-block}}'''
    js = f'tl.fromTo("#{P}b span",{{opacity:0,filter:"blur(14px)",y:30}},{{opacity:1,filter:"blur(0px)",y:0,duration:.25,stagger:{min(.03, D * .3 / len(big)):.3f}}},0);'
    if sub:
        H += f'<div id="{P}s">{e(sub)}</div>'
        css += f'#{P}s{{position:absolute;right:110px;top:{top + fs * .98:.0f}px;background:#fff;color:{C["purple"]};font-weight:900;font-style:italic;font-size:92px;line-height:1;padding:16px 34px;border-radius:12px;text-transform:uppercase}}'
        js += f'tl.fromTo("#{P}s",{{opacity:0,x:80}},{{opacity:1,x:0,duration:.25,ease:"back.out(1.6)"}},{min(.4, D * .35):.2f});'
    return H, css, js


def domain(P, o, w, h, D):
    u = o.get("url", "yourbrand.com")
    y = h / 2 - 230
    H = f'''<div id="{P}w"><div class="{P}d"><i></i><i></i><i></i></div><div id="{P}u">{icon("domain", 50, C["purple"])}<span>https://</span><b id="{P}t"></b></div></div>
<div id="{P}ok">{icon("check", 48, C["ink"], 4)} {e(o.get("ok", "Connected"))}</div>'''
    css = f'''#{P}w{{position:absolute;left:90px;width:{w - 180}px;top:{y:.0f}px;height:320px;background:#fff;border-radius:40px;box-shadow:0 30px 80px rgba(0,0,0,.3);padding:40px}}
.{P}d{{display:flex;gap:14px}}.{P}d i{{width:24px;height:24px;border-radius:50%;background:#d6d6de}}
#{P}u{{margin-top:44px;height:120px;border:5px solid {C["purple"]};border-radius:60px;display:flex;align-items:center;padding:0 34px;font-size:50px;color:{C["ink"]}}}#{P}u svg{{margin-right:18px}}
#{P}ok{{position:absolute;left:{w / 2 - 200:.0f}px;width:400px;top:{y + 370:.0f}px;height:104px;border-radius:52px;background:{C["lime"]};color:{C["ink"]};font-weight:900;font-size:48px;display:flex;gap:16px;align-items:center;justify-content:center}}'''
    js = f'''const {P}p={{n:0}},{P}s={J(u)},{P}e=document.querySelector("#{P}t");
tl.fromTo("#{P}w",{POP},0);
tl.to({P}p,{{n:{P}s.length,duration:{D * .4:.2f},ease:"none",onUpdate:()=>{{{P}e.textContent={P}s.slice(0,Math.round({P}p.n))}}}},{D * .15:.2f});
tl.fromTo("#{P}ok",{POP},{D * .58:.2f});'''
    return H, css, js


def checkout(P, o, w, h, D):
    y = h / 2 - 430
    price = o.get("price", "")
    row = f'<div class="{P}r"><span>Total due today</span><b>{e(price)}</b></div>' if price else ""
    H = f'''<div id="{P}c"><small>SECURE CHECKOUT</small><h2>{e(o.get("product", "Your course"))}</h2>{row}
<div class="{P}f">Full name</div><div class="{P}f">Email</div><div id="{P}b"><span id="{P}b1">Pay {e(price or "now")}</span><span id="{P}b2">Payment successful</span></div></div>
<div id="{P}k">{icon("check", 110, C["ink"], 4)}</div>'''
    css = f'''#{P}c{{position:absolute;left:130px;width:{w - 260}px;top:{y:.0f}px;height:860px;background:#fff;border-radius:50px;box-shadow:0 30px 80px rgba(0,0,0,.3);padding:120px 60px 60px;color:{C["ink"]}}}
#{P}c small{{font-size:26px;letter-spacing:3px;color:#1f8a4c;font-weight:700}}#{P}c h2{{font-size:58px;margin:18px 0 34px;line-height:1.1}}
.{P}r{{display:flex;justify-content:space-between;font-size:38px;margin-bottom:34px}}.{P}f{{height:96px;border-radius:22px;background:#f1f1f5;margin-bottom:22px;padding:26px 30px;font-size:32px;color:#5a5a66}}
#{P}b{{position:absolute;left:60px;right:60px;bottom:60px;height:124px;color:#fff;font-size:44px;font-weight:700}}#{P}b span{{position:absolute;inset:0;display:grid;place-items:center;border-radius:32px;background:{C["purple"]}}}#{P}b #{P}b2{{background:#1f8a4c}}
#{P}k{{position:absolute;left:{w / 2 - 95:.0f}px;top:{y - 95:.0f}px;width:190px;height:190px;border-radius:50%;background:{C["lime"]};display:grid;place-items:center}}'''
    js = f'''tl.fromTo("#{P}c",{POP},0);
tl.fromTo("#{P}b",{{scale:1}},{{scale:.93,duration:.1,yoyo:true,repeat:1}},{D * .42:.2f});
tl.fromTo("#{P}b2",{{opacity:0}},{{opacity:1,duration:.12}},{D * .52:.2f});
tl.fromTo("#{P}k",{{scale:0}},{{scale:1,duration:.3,ease:"back.out(2.2)"}},{D * .58:.2f});'''
    return H, css, js


ANIMS = dict(phone_chat=phone_chat, counter=counter, flow=flow, title=title, domain=domain, checkout=checkout)
