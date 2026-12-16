"""Writes the custom SB_ADS animations for the 9 Dec reel into anims/."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / ".claude/skills/sb-ads/scripts"))
from anims import icon, C

OUT = Path(__file__).parent / "anims"
OUT.mkdir(exist_ok=True)
POP = "{opacity:0,y:60,scale:.8},{opacity:1,y:0,scale:1,duration:.3,ease:'back.out(1.8)'}"
CARD = "background:#fff;border-radius:40px;box-shadow:0 30px 80px rgba(10,0,50,.35);color:#0B0B10;"


def save(name, css, body, js):
    (OUT / f"{name}.html").write_text(f'''<template>
  <style>
    #root {{ position: absolute; inset: 0; font-family: "Inter"; }}
    #root * {{ box-sizing: border-box; margin: 0; }}
{css}
  </style>
  <div id="root" data-composition-id="__ID__" data-width="1080" data-height="1920">
    <div id="{name}-cam" style="position:absolute;inset:0" data-layout-allow-overflow>
{body}
    </div>
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#{name}-cam", {{ scale: 1 }}, {{ scale: 1.04, duration: __D__, ease: "none" }}, 0);
{js}
    window.__timelines["__ID__"] = tl;
  </script>
</template>
''', "utf-8")


# 1. Study paper (top of split, y 0-800)
lines = "".join(f'<i style="top:{330 + k * 62}px;width:{w}px"></i>' for k, w in enumerate((640, 590, 620, 420)))
save("study", f'''#study-p{{position:absolute;left:150px;top:90px;width:780px;height:640px;{CARD}}}
#study-p b{{position:absolute;left:60px;top:52px;background:{C["purple"]};color:#fff;font-size:30px;padding:12px 26px;border-radius:30px;letter-spacing:2px}}
#study-p h1{{position:absolute;left:60px;top:150px;font-size:88px;font-weight:900;letter-spacing:-3px;line-height:1}}
#study-p i{{position:absolute;left:60px;height:26px;border-radius:13px;background:#dcdce6}}
#study-hl{{position:absolute;left:50px;top:380px;width:610px;height:50px;border-radius:12px;background:{C["lime"]}}}
#study-g{{position:absolute;left:790px;top:470px}}''',
     f'<div id="study-p"><b>RESEARCH</b><h1>Harvard study</h1><div id="study-hl"></div>{lines}</div>\n<div id="study-g">{icon("sales", 190, C["green"], 2.4)}</div>',
     '''    tl.fromTo("#study-p", { opacity: 0, y: 200, rotation: -9 }, { opacity: 1, y: 0, rotation: -3, duration: 0.4, ease: "back.out(1.5)" }, 0);
    tl.fromTo("#study-hl", { scaleX: 0, transformOrigin: "0% 50%" }, { scaleX: 1, duration: 0.45, ease: "power2.inOut" }, 0.95);
    tl.fromTo("#study-g", { opacity: 0, scale: 0.3 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }, 1.45);''')

# 2. Leads arriving
rows = [("user", "New lead", "Website form"), ("chat", "New message", "WhatsApp"), ("phone", "Incoming call", "Phone"), ("mail", "New enquiry", "Email")]
save("leads", f'''.leads-c{{position:absolute;left:130px;width:820px;height:210px;{CARD}display:flex;align-items:center;gap:34px;padding:0 40px}}
.leads-c i{{width:126px;height:126px;border-radius:34px;background:linear-gradient(160deg,#8E2BFF,#5126CD);display:grid;place-items:center;flex:none}}
.leads-c b{{font-size:54px;display:block;font-weight:900;letter-spacing:-1.5px}}.leads-c span{{font-size:36px;color:#5a5a68}}
.leads-c u{{margin-left:auto;width:34px;height:34px;border-radius:50%;background:#22c55e}}''',
     "\n".join(f'<div id="leads-{k}" class="leads-c" style="top:{210 + k * 250}px"><i>{icon(i, 70)}</i><div><b>{a}</b><span>{b}</span></div><u></u></div>' for k, (i, a, b) in enumerate(rows)),
     "\n".join(f'    tl.fromTo("#leads-{k}", {{ opacity: 0, y: -160, scale: 0.85 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.3, ease: "back.out(1.6)" }}, {0.05 + k * 0.32:.2f});' for k in range(4)))

# 3. Reply inside 60 -> 30 seconds (top of split)
save("reply", f'''#reply-r{{position:absolute;left:80px;top:210px}}#reply-n{{position:absolute;left:80px;top:300px;width:380px;text-align:center;color:#fff;font-weight:900;font-size:130px;line-height:1;letter-spacing:-5px}}
#reply-u{{position:absolute;left:80px;top:430px;width:380px;text-align:center;color:{C["lime"]};font-weight:700;font-size:40px}}
.reply-b{{position:absolute;border-radius:36px;font-size:42px;font-weight:700;padding:30px 36px;line-height:1.2}}
#reply-a{{left:520px;top:180px;width:400px;background:#fff;color:#0B0B10;border-bottom-left-radius:8px}}
#reply-b{{left:560px;top:410px;width:440px;background:{C["lime"]};color:#0B0B10;border-bottom-right-radius:8px}}''',
     f'''<svg id="reply-r" width="380" height="380" viewBox="0 0 380 380"><circle cx="190" cy="190" r="165" fill="rgba(0,0,0,.35)" stroke="rgba(255,255,255,.2)" stroke-width="26"/><circle id="reply-c" cx="190" cy="190" r="165" fill="none" stroke="{C["green"]}" stroke-width="26" stroke-dasharray="1037" transform="rotate(-90 190 190)"/></svg>
<div id="reply-n">60</div><div id="reply-u">seconds</div>
<div id="reply-a" class="reply-b">Hi, I want to know more</div><div id="reply-b" class="reply-b">Sure! Sending the details now</div>''',
     f'''    const replyP = {{ n: 60 }}, replyE = document.querySelector("#reply-n");
    tl.fromTo("#reply-a", {POP}, 0.05);
    tl.to(replyP, {{ n: 30, duration: 1.1, ease: "none", onUpdate: () => {{ replyE.textContent = Math.round(replyP.n); }} }}, 0.4);
    tl.fromTo("#reply-c", {{ strokeDashoffset: 0 }}, {{ strokeDashoffset: 518, duration: 1.1, ease: "none" }}, 0.4);
    tl.fromTo("#reply-b", {POP}, 1.35);''')

# 4. Revenue bars 1x -> 4x
save("bars", f'''.bars-b{{position:absolute;width:300px;border-radius:40px 40px 0 0}}#bars-1{{left:180px;top:1010px;height:210px;background:rgba(255,255,255,.35)}}#bars-2{{left:600px;top:380px;height:840px;background:linear-gradient(180deg,#4EFE00,#C6F24E)}}
#bars-l{{position:absolute;left:110px;top:1220px;width:860px;height:10px;background:#fff;border-radius:5px}}
.bars-t{{position:absolute;width:300px;text-align:center;color:#fff;font-weight:900;font-size:90px;line-height:1}}#bars-x1{{left:180px;top:900px}}#bars-x2{{left:540px;top:215px;width:420px;font-size:170px;color:{C["lime"]}}}''',
     '<div id="bars-1" class="bars-b"></div><div id="bars-2" class="bars-b"></div><div id="bars-l"></div><div id="bars-x1" class="bars-t">1x</div><div id="bars-x2" class="bars-t">4x</div>',
     '''    tl.fromTo("#bars-1", { scaleY: 0, transformOrigin: "50% 100%" }, { scaleY: 1, duration: 0.25, ease: "power3.out" }, 0.05);
    tl.fromTo("#bars-x1", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.2 }, 0.15);
    tl.fromTo("#bars-2", { scaleY: 0, transformOrigin: "50% 100%" }, { scaleY: 1, duration: 0.75, ease: "power3.inOut" }, 0.4);
    tl.fromTo("#bars-x2", { opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2)" }, 1.05);''')

# 5. Leads at any time
chips = [("Early morning", 110, 250), ("Late night", 620, 330), ("Sunday", 130, 1080), ("Lunch break", 600, 1150)]
ticks = "".join(f'<rect x="347" y="30" width="6" height="30" rx="3" fill="#9a9ab0" transform="rotate({k * 30} 350 350)"/>' for k in range(12))
save("anytime", f'''#anytime-k{{position:absolute;left:190px;top:410px}}.anytime-c{{position:absolute;background:{C["lime"]};color:#0B0B10;font-weight:900;font-size:46px;padding:24px 34px;border-radius:50px;display:flex;gap:16px;align-items:center;white-space:nowrap;box-shadow:0 20px 50px rgba(0,0,0,.35)}}''',
     f'<svg id="anytime-k" width="700" height="700" viewBox="0 0 700 700"><circle cx="350" cy="350" r="340" fill="#fff"/>{ticks}<g id="anytime-h"><rect x="340" y="190" width="20" height="170" rx="10" fill="#0B0B10"/></g><g id="anytime-m"><rect x="344" y="90" width="12" height="270" rx="6" fill="#7600F4"/></g><circle cx="350" cy="350" r="22" fill="#0B0B10"/></svg>\n'
     + "\n".join(f'<div id="anytime-{k}" class="anytime-c" style="left:{x}px;top:{y}px">{icon("user", 48, C["ink"], 2.6)}{t}</div>' for k, (t, x, y) in enumerate(chips)),
     '''    tl.fromTo("#anytime-k", { opacity: 0, scale: 0.7 }, { opacity: 1, scale: 1, duration: 0.3, ease: "back.out(1.6)" }, 0);
    tl.fromTo("#anytime-m", { rotation: 0, svgOrigin: "350 350" }, { rotation: 1080, duration: __D__, ease: "none" }, 0);
    tl.fromTo("#anytime-h", { rotation: 20, svgOrigin: "350 350" }, { rotation: 110, duration: __D__, ease: "none" }, 0);
''' + "\n".join(f'    tl.fromTo("#anytime-{k}", {POP}, {0.4 + k * 0.32:.2f});' for k in range(4)))

# 6. Calendar, 9 December
save("calendar", f'''#calendar-p{{position:absolute;left:210px;top:300px;width:660px;height:760px;{CARD}overflow:hidden;text-align:center}}
#calendar-p b{{display:block;background:{C["red"]};color:#fff;font-size:84px;font-weight:900;padding:34px 0;letter-spacing:4px;line-height:1.1}}#calendar-n{{font-size:440px;font-weight:900;line-height:1.2;letter-spacing:-14px}}
.calendar-r{{position:absolute;top:262px;width:34px;height:90px;border-radius:17px;background:#1b0640}}#calendar-o{{position:absolute;left:290px;top:486px}}''',
     f'<div id="calendar-p"><b>DECEMBER</b><div id="calendar-n">9</div></div><i class="calendar-r" style="left:350px"></i><i class="calendar-r" style="left:696px"></i>\n<svg id="calendar-o" width="500" height="520" viewBox="0 0 500 520"><ellipse id="calendar-e" cx="250" cy="260" rx="225" ry="235" fill="none" stroke="{C["green"]}" stroke-width="22" pathLength="1" stroke-dasharray="1"/></svg>',
     f'''    tl.fromTo("#calendar-p", {{ opacity: 0, y: 160, rotation: -6 }}, {{ opacity: 1, y: 0, rotation: 0, duration: 0.35, ease: "back.out(1.6)" }}, 0);
    tl.fromTo("#calendar-e", {{ strokeDashoffset: 1 }}, {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, 0.45);''')

# 7. Three agentic platforms
bot = '<svg width="170" height="170" viewBox="0 0 170 170"><rect x="20" y="46" width="130" height="100" rx="34" fill="#fff"/><rect x="38" y="66" width="94" height="58" rx="26" fill="#1b0640"/><circle cx="66" cy="95" r="11" fill="#4EFE00"/><circle cx="104" cy="95" r="11" fill="#4EFE00"/><rect x="80" y="20" width="10" height="28" fill="#fff"/><circle cx="85" cy="18" r="13" fill="#4EFE00"/></svg>'
save("agents", f'''#agents-h{{position:absolute;left:60px;width:960px;top:190px;text-align:center;color:#fff;font-size:92px;font-weight:900;letter-spacing:-3px;line-height:1.05}}#agents-h b{{color:{C["lime"]};font-weight:900}}
.agents-c{{position:absolute;left:150px;width:780px;height:240px;border-radius:44px;background:rgba(255,255,255,.14);border:3px solid rgba(255,255,255,.4);display:flex;align-items:center;gap:44px;padding:0 44px;color:#fff;font-size:64px;font-weight:900}}
.agents-c u{{margin-left:auto;width:84px;height:84px;border-radius:50%;background:{C["lime"]};display:grid;place-items:center}}''',
     '<div id="agents-h"><b>3</b> agentic platforms</div>\n' + "\n".join(f'<div id="agents-{k}" class="agents-c" style="top:{390 + k * 280}px">{bot}<span>Agent {k + 1}</span><u id="agents-k{k}">{icon("bolt", 50, C["ink"], 2.6)}</u></div>' for k in range(3)),
     f'    tl.fromTo("#agents-h", {POP}, 0.05);\n' + "\n".join(f'    tl.fromTo("#agents-{k}", {{ opacity: 0, x: {-200 if k % 2 == 0 else 200} }}, {{ opacity: 1, x: 0, duration: 0.3, ease: "power3.out" }}, {0.3 + k * 0.25:.2f});\n    tl.fromTo("#agents-k{k}", {{ scale: 0 }}, {{ scale: 1, duration: 0.3, ease: "back.out(2.5)" }}, {1.45 + k * 0.18:.2f});' for k in range(3)))

# 8. Comment AGENT
save("comment", f'''#comment-b{{position:absolute;left:90px;top:480px;width:900px;height:480px;{CARD}}}#comment-b h2{{position:absolute;left:50px;top:44px;font-size:48px;font-weight:700;color:#5a5a68}}
#comment-f{{position:absolute;left:44px;top:160px;width:812px;height:190px;border:6px solid {C["purple"]};border-radius:95px;font-size:100px;font-weight:900;color:#0B0B10;padding:26px 60px;letter-spacing:3px;line-height:1.3}}
#comment-s{{position:absolute;left:770px;top:655px;width:170px;height:170px;border-radius:50%;background:{C["purple"]};display:grid;place-items:center}}#comment-a{{position:absolute;left:440px;top:210px}}''',
     f'<svg id="comment-a" width="200" height="230" viewBox="0 0 110 220"><path d="M37 0h36v128h37L55 220 0 128h37z" fill="{C["lime"]}"/></svg><div id="comment-b"><h2>Add a comment</h2><div id="comment-f"><span id="comment-t"></span></div></div><div id="comment-s">{icon("chat", 84)}</div>',
     f'''    const commentP = {{ n: 0 }}, commentE = document.querySelector("#comment-t");
    tl.fromTo("#comment-b", {POP}, 0);
    tl.fromTo("#comment-s", {{ opacity: 0, scale: 0.5 }}, {{ opacity: 1, scale: 1, duration: 0.25, ease: "back.out(2)" }}, 0.12);
    tl.fromTo("#comment-a", {{ y: -30 }}, {{ y: 20, duration: 0.3, ease: "sine.inOut", yoyo: true, repeat: 4 }}, 0);
    tl.to(commentP, {{ n: 5, duration: 0.5, ease: "none", onUpdate: () => {{ commentE.textContent = "AGENT".slice(0, Math.round(commentP.n)); }} }}, 0.55);
    tl.fromTo("#comment-s", {{ scale: 1 }}, {{ scale: 0.82, duration: 0.1, yoyo: true, repeat: 1, immediateRender: false }}, 1.15);''')

# 9. Link arrives in DM
save("dm", f'''#dm-p{{position:absolute;left:130px;top:230px;width:820px;height:960px;{CARD}}}#dm-h{{position:absolute;left:50px;top:44px;display:flex;gap:26px;align-items:center;font-size:50px;font-weight:900}}#dm-h i{{width:100px;height:100px;border-radius:50%;background:linear-gradient(160deg,#8E2BFF,#4EFE00);display:grid;place-items:center}}
#dm-a{{position:absolute;right:50px;top:220px;background:{C["purple"]};color:#fff;font-size:54px;font-weight:900;padding:30px 48px;border-radius:50px;border-bottom-right-radius:10px}}
#dm-b{{position:absolute;left:50px;top:400px;width:620px;height:420px;background:#efeff5;border-radius:44px;border-bottom-left-radius:10px;padding:40px;font-size:46px;font-weight:700}}#dm-b div{{margin-top:34px;height:210px;border-radius:30px;background:linear-gradient(120deg,#7600F4,#1b0640);color:#fff;display:flex;align-items:center;gap:26px;padding:0 36px;font-size:50px;font-weight:900}}''',
     f'<div id="dm-p"><div id="dm-h"><i>{icon("mail", 54)}</i>Direct message</div><div id="dm-a">AGENT</div><div id="dm-b">Here is your link<div>{icon("live", 90, C["green"])}Free webinar</div></div></div>',
     f'''    tl.fromTo("#dm-p", {POP}, 0);
    tl.fromTo("#dm-a", {{ opacity: 0, x: 120 }}, {{ opacity: 1, x: 0, duration: 0.25, ease: "power3.out" }}, 0.3);
    tl.fromTo("#dm-b", {{ opacity: 0, x: -120, scale: 0.9 }}, {{ opacity: 1, x: 0, scale: 1, duration: 0.3, ease: "back.out(1.6)" }}, 0.6);''')
print("animations:", sorted(p.stem for p in OUT.glob("*.html")))
