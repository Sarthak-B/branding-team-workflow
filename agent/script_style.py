"""Script Studio playbook — the only kinds of Reel scripts the dashboard writes.

Learned from the team's reference scripts (Dec 2026):
  * "X is cooked" news-jack reels   (Eren-style: ClickFunnels / GoHighLevel / developers are cooked)
  * Problem → sales-system reels     (backend-integration campaign, Hinglish)
  * Numbered "Bhai" list reels       (MCP reel: Sabse pehla / Doosra / Teesra / Aur best part?)
  * Money-opportunity reels          (earn by building funnels / sell solutions, not time)

Used by the laptop runner (Claude Code / Codex / Antigravity) and by the cloud workflow (Groq).
Cloud: python -m agent.script_style --from-event   (reads the workflow_dispatch inputs, posts the result
to the dashboard's private progress channel).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

STYLES = {
    "cooked": "“X is cooked” news-jack",
    "system": "Problem → sales system",
    "list": "Numbered list (Bhai)",
    "money": "Money opportunity",
}
AI_NAMES = ["Claude", "ChatGPT", "OpenAI", "Claude Opus", "Fable 5", "GPT"]
RIVALS = ["ClickFunnels", "GoHighLevel"]
WPS = 2.7          # reels in the references are delivered fast: ~2.7 spoken words a second

PRODUCT = """PRODUCT — an AI-powered platform where you build a complete online sales system just by chatting with AI
(not just an AI website builder). You type your business or product idea in plain language and it creates pages, sales funnels,
landing / product / checkout pages, courses, order bumps, one-click upsells and downsells. It has the whole backend in one place:
orders, products, customer data / CRM, payment gateways, email automation, lead & sales automation, analytics, Meta Pixel,
Meta Conversions API, Google Ads conversion tracking, source tracking, and A/B split tests on pages and offers. You change or
optimise anything by asking the AI ("add testimonials", "add conversion optimisation"). No coding, no developers, no juggling
10 tools. A basic funnel can be launch-ready in about 10 minutes. 14-day free trial.
POSITIONING: building a website is easy; building a system that actually sells is what matters.
AUDIENCE: business owners, advertisers, digital marketers, agencies, coaches, non-technical entrepreneurs (India first).
Never use a brand or company name for it — call it "this AI platform" (Hinglish: "yeh AI platform")."""

GUIDE = {
    "cooked": """STYLE — “X is cooked” news-jack (fast, punchy, a little dramatic, talking to camera; usually English or light Hinglish).
Beats (keep these exact labels):
  HOOK — open on the shock line: "Oh my god, <RIVAL> is so cooked." or "<Developers / Funnel builders / Agencies> are so cooked."
         then "Less than 24 hours ago, <AI> replaced <RIVAL>, and <funnel builders / funnel CEOs> are in a panic." and
         "There's a new funnel platform powered by <AI>." Optional: "I'm gonna give you a 20-second rundown so you don't get left behind."
  DEMO — what you do: "drop in a single text of your business or product idea, hit send, and you get something that would have taken
         days on <RIVAL>." It creates pages, funnels, courses, upsells and automates the funnel with lead and sales automation.
         "If you want to optimize your conversions, you just ask, and it straight up builds it for you without needing any other app."
         Include one example prompt said out loud ("Look, I want to add videos, images and testimonials to my sales page. Easy. And boom, done.").
  INSIGHT — the bigger picture: A/B split tests on pages and offers that lift sales and AOV, full backend (orders, products, analytics,
         integrations) "just like <RIVAL>, but it's using AI to directly impact revenue", "a cheat code for funnel building",
         FOMO close: "the people who make the most from this are the ones who get in before everyone else."
  CTA — flat and quick: If you need the link, just comment "<KEYWORD>", and I'll send it over to you.
Every section also gets on_screen (the title text / caption) and visual (camera + screen-recording direction, like
"face-cam, finger pointing up at a '<AI> Funnel' graphic" or "over-the-shoulder phone shot of the dashboard → prompt typed → page generated").
The HOOK's on_screen is a big title like "<RIVAL> is DONE 💀 (<AI> Update)" or "<AI> Funnel RELEASED! (<RIVAL> cooked)".""",

    "system": """STYLE — Problem → sales system (education + mild fear of loss; Hinglish like the backend-integration campaign).
Beats (keep these exact labels):
  HOOK — one sharp line that calls out a costly mistake or a belief to break, e.g. "You don't need a website to sell online. What you actually
         need is a sales funnel." / "Agar aap ads chala rahe ho aur aapke funnel mein conversion tracking nahi hai, toh aap apne paison mein aag
         laga rahe ho." / "Agar aapko nahi pata ki aapki sales kahan se aa rahi hain, toh aap apna business grow nahi, guess kar rahe ho."
  BODY — make it concrete ("Imagine karo, aapne ads par ₹50,000 spend kiye…", "raat ke 3 baje koi aapka product purchase karta hai…"),
         name the missing piece in plain words ("That's where Meta Pixel comes in." / "That's called conversion tracking."), say what it does
         in one or two lines, then bring in the platform: "Is AI platform ke saath, aap … bina coding ke set up kar sakte ho." Close the body
         with a memorable line ("Because running ads without tracking is like running a business with your eyes closed." / "No coding. Just
         smarter business decisions.").
  CTA — a one-line benefit + keyword: "Stop guessing. Start tracking. Comment “<KEYWORD>” for a 14-day free trial."
Also return "angle" (e.g. "Money loss + Meta Pixel"). on_screen = short caption for that beat; visual = what to show (face-cam,
screen recording of the platform doing the exact feature, ₹ figure motion graphic).""",

    "list": """STYLE — Numbered list, “Bhai” reel (Hinglish, friendly expert talking to a friend).
Beats (keep these exact labels):
  HOOK — "Bhai, <common belief> enough nahi hai. Agar <problem>, to <bad result>. But yeh <tool / yeh AI platform> in saari problems ko fix
         karne mein help kar sakta hai, to reel end tak dekhna."
  POINT 1 — "Sabse pehla, <feature> — <3-4 concrete parts>." + one line on how you just tell the AI in plain language and it does it.
  POINT 2 — "Doosra, <feature> — …, taaki <business result>."
  POINT 3 — "Teesra, <feature> — <actions> …"   (add POINT 4 "Chautha, …" only for 90s)
  BEST PART — "Aur best part? Har cheez manually manage karne ke bajaye, <AI> ko conversationally bas batao ki kya create, change ya optimize karna hai."
  CTA — Comment “<KEYWORD>” and I'll send you the link.
on_screen = the point's name as a big caption ("1. Conversion-focused page structure"); visual = the matching screen recording.""",

    "money": """STYLE — Money opportunity (income / agency angle, aspirational but practical).
Beats (keep these exact labels):
  HOOK — an earning or identity line: "Ek sales funnel banane ke ₹50,000 se ₹80,000 tak mil sakte hain. Aur ab imagine karo, agar aap ye kaam AI ki
         help se kar pao!" / "Stop selling your time. Start selling solutions."
  BODY — before vs now: before, a funnel meant manually setting up landing page, product page, checkout, payment integration and email automation
         over several days; now you describe the funnel in chat and AI generates the pages, checkout and structure; you just review, customise
         and launch — and offer this as a service to businesses ("Every business needs an online presence…"). Keep it about the skill and the
         opportunity, not guaranteed income.
  CTA — "Interested ho toh comment karo “<KEYWORD>”, details DM kar dunga."
Also return "angle". on_screen and visual as above.""",
}

EXAMPLES = {
    "cooked": """Oh my god, ClickFunnels is so cooked. Less than 24 hours ago, Claude replaced ClickFunnels, and funnel builders are in a panic. There's a new funnel platform powered by Fable 5.
You can drop in a single text of the idea of your business or product, hit send, and you get something that would have taken days on ClickFunnels. It creates your pages, funnels, courses, upsells, and automates your entire funnel with lead and sales automation. And if you want to optimize your conversions, you just ask, and it straight up builds it for you without needing any other app.
You can even deploy an agent that runs A/B tests on your sales page and offers and lifts your sales and AOV while you sleep. It has an entire back end with products, analytics, and all the integrations, just like GoHighLevel, but it's actually using AI to directly impact revenue. I'm telling you, the people who are gonna make the most from this are the ones who get in before everyone else.
If you need the link, just comment "FUNNEL", and I'll send it over to you.""",
    "system": """HOOK: Agar aap ads chala rahe ho aur aapke funnel mein conversion tracking nahi hai, toh aap apne paison mein aag laga rahe ho.
BODY: Imagine karo, aapne ads par ₹50,000 spend kiye. Log aapki website par aaye, kuch ne product dekha, kuch checkout tak gaye aur kuch ne purchase kiya. Lekin aapko kaise pata chalega ki kaunsi ad actually sales generate kar rahi hai? That's where Meta Pixel comes in. Ye customer ki website activities track karne mein help karta hai, jisse aap apni ads ko better optimize kar sakte ho. Aur is AI platform ke saath aap apne sales funnel mein tracking integrations bina coding knowledge ke setup kar sakte ho. Because running ads without tracking is like running a business with your eyes closed.
CTA: Apne business ko smarter banana chahte ho? Comment "FUNNEL" for a 14-day free trial.""",
    "list": """Bhai, premium funnel sirf AI se bana lena enough nahi hai. Agar structure, copy aur checkout flow weak hai, to design achha hoke bhi conversion suffer karega. But yeh MCP in saari problems ko fix karne mein help kar sakta hai, to reel end tak dekhna.
Sabse pehla, conversion-focused page structure — hero section, clear offer, strong CTA aur social proof. Is MCP ko bas plain language mein batao ki kis type ka funnel chahiye, aur yeh page structure aur sales copy create karne mein help karega.
Doosra, checkout optimization — checkout pages ke saath order bumps, one-click upsells aur downsells add kar sakte ho, taaki average order value improve karne ke more opportunities milen.
Teesra, conversion optimization — headlines, offers, CTAs aur social proof optimize karo, A/B split tests chalao, conversion analytics dekho aur traffic sources track karo.
Aur best part? Har cheez manually manage karne ke bajaye, is MCP ko conversationally bas batao ki kya create, change ya optimize karna hai.
Comment "MCP" and I'll send you the link.""",
    "money": """HOOK: Ek sales funnel banane ke ₹50,000 se ₹80,000 tak mil sakte hain. Aur ab imagine karo, agar aap ye kaam AI ki help se kar pao!
BODY: Pehle ek complete sales funnel banane ke liye landing page, product page, checkout, payment integration aur email automation sab kuch manually set karna padta tha. Aur is process mein several days lag jaate the. Lekin ab AI ke saath ye process completely change ho raha hai. Aap bas chat mein describe karo ki aapko kis type ka funnel chahiye, aur AI aapke liye pages generate karne, checkout setup karne aur funnel structure create karne mein help karta hai. Aapko bas output review karna hai, customize karna hai aur launch ke liye ready karna hai.
CTA: Interested ho toh comment karo "AUTOMATE", details DM kar dunga.""",
}

HOOK_BANK = [
    "Your expensive website might be your most useless business asset.",
    "Ads par paise lagane se pehle ye 3 integrations setup kar lo.",
    "Beautiful websites don't guarantee sales. Smart funnels help generate them.",
    "Stop buying tools. Start building systems.",
    "Aapke competitors zyada ads nahi, better systems chala rahe ho sakte hain.",
    "Aap ads chala rahe ho ya paison mein aag laga rahe ho?",
    "AI se website banana easy hai. Lekin kya woh website sell kar sakti hai?",
    "Frontend dikhta hai. Backend business chalata hai.",
    "Why are you using 10 different tools to run one online business?",
]


def pick_style(topic: str) -> str:
    t = topic.lower()
    if re.search(r"cooked|replaced|panic|dead|done|killer|vs\.?\s|clickfunnels|gohighlevel|ghl|launch(ed)?|released|developers?", t):
        return "cooked"
    if re.search(r"earn|income|₹|rs\.?\s*\d|money|freelanc|agency|client|side hustle|service", t):
        return "money"
    if re.search(r"\b\d\s+(things|ways|tips|steps|mistakes|features|cheez)|top\s*\d|list", t):
        return "list"
    return "system"


HOOK_LAW = """THE HOOK LAW (non-negotiable — it outranks every other rule, including the format's usual opener)
Assume the viewer just watched a cute puppy video and their thumb is already moving. All we are preventing is a thumb scroll:
half a second of disinterest. The opening line, the opening visual and the first-frame title must together do BOTH, in the first second:
  1. OPEN A CURIOSITY GAP: plant one specific question the viewer now NEEDS answered. Use a surprising claim, a hidden mistake they're
     making, a result without the "how", a "why does…", or a "this changes…". Do NOT answer it in the hook. The answer is paid off
     later, just before the CTA, so they stay to find out.
  2. CAUSE AN EMOTION: make them feel something real at once: fear of losing money or falling behind, shock or surprise, desire or envy,
     anger at something unfair, relief, or pride / identity ("people like me"). Pick ONE dominant emotion and hit it hard and
     specifically (rupees, time, a named rival, their exact situation), not vaguely.
A hook FAILS if it greets ("hi guys", "namaste", "aaj hum"), announces a topic ("in this video…", "today I'll tell you…"), is neutral or
generic, or answers its own question. A failed hook gets rewritten before you return anything.
The first frame must work with the SOUND OFF: title_text plus the HOOK's visual must create the same gap and emotion on their own.

RETENTION: at every moment the viewer must believe "this is the best thing I could possibly be watching right now".
  - Re-hook every 5–8 seconds: each section pays something off AND opens the next loop ("but here's the catch…", "aur yahin pe game
    change hota hai…"), in the format's voice.
  - No warm-up, no filler, no repeating a point. Delete any line whose removal loses nothing.
  - Close the main curiosity gap only near the end, right before the CTA."""


def hook_fails(out: dict) -> str:
    """Why the hook breaks the hook law ('' = it passes the checks we can make without the AI)."""
    hook = out["sections"][0]["body"].strip() if out.get("sections") else ""
    hc = out.get("hook_check") or {}
    low = hook.lower()
    if re.match(r"^(hi|hello|hey|namaste|namaskar|what'?s up|welcome)\b|^(aaj|today)\b.{0,40}\b(hum|i|we)\b|\bin (this|today'?s) (video|reel)\b|^is (video|reel) (mein|me)\b", low):
        return "it opens with a greeting or a topic announcement instead of a curiosity gap"
    if len(hook.split()) < 6:
        return "it's too thin to open a curiosity gap and land an emotion"
    if not str(hc.get("curiosity_gap", "")).strip() or not str(hc.get("emotion", "")).strip():
        return "it doesn't name the curiosity gap it opens and the emotion it causes"
    return ""


def build_prompt(body: dict) -> tuple[str, dict]:
    topic = str(body.get("topic", "")).strip()
    secs = {"30s": 30, "45s": 45, "60s": 60, "90s": 90}.get(str(body.get("length", "60s")), 60)
    style = str(body.get("style") or "auto")
    style = style if style in STYLES else pick_style(topic)
    lang = str(body.get("language") or ("English" if style == "cooked" else "Hinglish"))
    ai = str(body.get("ai_name") or "").strip()
    rival = str(body.get("rival") or "").strip()
    kw = re.sub(r"[^A-Za-z0-9 ]", "", str(body.get("cta") or body.get("keyword") or "")).strip().upper()[:20] or ("MCP" if "mcp" in topic.lower() else "FUNNEL")
    words = int(secs * WPS)
    beats = {"cooked": 4, "system": 3, "list": 6 if secs >= 90 else 5, "money": 3}[style]
    info = {"style": style, "secs": secs, "words": words, "lang": lang, "keyword": kw}
    prompt = f"""You are the reel scriptwriter for the team's Instagram (vertical Reels, spoken to camera by the creator).
In every "visual", never name or abbreviate the speaker (no "SB", no names) — write "the speaker", "face-cam" or "talking to camera".
You only write scripts in the team's proven reel formats. Copy the rhythm, sentence length, structure and energy of the reference
example below — but write completely new lines for this topic (never reuse a reference sentence word-for-word).

{HOOK_LAW}

{PRODUCT}

{GUIDE[style]}

REFERENCE EXAMPLE (this is the voice to match):
\"\"\"{EXAMPLES[style]}\"\"\"

STRONG HOOKS THE TEAM HAS TESTED (for inspiration): {json.dumps(HOOK_BANK, ensure_ascii=False)}

THIS REEL
- Topic / idea: {topic}
- Length: {secs} seconds spoken — about {words} spoken words in total (stay within ±10%; never over {int(secs * WPS * 1.1)} words).
- Language: {lang}. Hinglish = natural Hindi-English mix in Roman script, the way the references are written (English tech words stay English).
- AI name to drop: {ai or 'pick the one that fits best from ' + ', '.join(AI_NAMES)}.
- Rival to name: {rival or 'pick ClickFunnels or GoHighLevel if the format needs one'}.
- Comment keyword for the CTA: "{kw}".

RULES
- Short, punchy sentences that are easy to say fast on camera. Every spoken word is written out. No stage directions inside the spoken text.
- Only claim what the product description above supports. Never invent personal results (revenue, sales numbers, student counts),
  fake tweets or fake testimonials. If a proof line would help, write it as a placeholder like "[your real result]".
- Never name a brand or company. Call the product "this AI platform" ("a new funnel platform" in the "cooked" style).
- Timings in the titles must add up to about {secs} seconds.
- Before you answer, test your HOOK against THE HOOK LAW: name the exact question it plants and the emotion it causes. If either is
  weak, rewrite the hook — never return a hook that fails.

Return JSON only:
{{"style":"{style}","angle":"<marketing angle in 2-5 words>","title_text":"<big on-screen title for the first frame>",
 "sections":[{{"title":"HOOK · 0–<n>s","body":"<spoken words>","on_screen":"<caption / title text>","visual":"<what the camera / screen shows>"}}, ... {beats} sections in the order of the beats above],
 "hook_check":{{"curiosity_gap":"<the exact question the hook plants in the viewer's head>","emotion":"<the one emotion it causes, and how>","first_frame":"<what the viewer sees in frame 1 with the sound off, and why it stops the thumb>","payoff":"<which section answers the gap>"}},
 "alt_hooks":["<3 alternative hooks in the same style — each opens a curiosity gap and targets a DIFFERENT emotion; start each with the emotion in brackets, e.g. [Fear] …>"]}}"""
    return prompt, info


def unname(t: str) -> str:
    """Visual notes describe the shot, not who's in it: 'SB talking to camera' → 'The speaker talking to camera'."""
    t = re.sub(r"\b(SB|S\.B\.?|Saurabh(?: Bhatnagar)?|Saurabh sir|SB sir)'s\b", "the speaker's", t, flags=re.I)
    t = re.sub(r"\b(SB sir|Saurabh sir|Saurabh Bhatnagar|Saurabh|S\.B\.?|SB)\b", "the speaker", t, flags=re.I)
    return re.sub(r"(^|[.!?]\s+)the speaker", lambda m: m.group(1) + "The speaker", t)


def normalize(res: dict, info: dict) -> dict:
    secs = []
    for s in (res.get("sections") or []):
        if not isinstance(s, dict) or not str(s.get("body", "")).strip():
            continue
        secs.append({"title": str(s.get("title", ""))[:60] or "Part", "body": str(s.get("body", "")).strip(),
                     "on_screen": str(s.get("on_screen", "")).strip()[:200], "visual": unname(str(s.get("visual", "")).strip())[:400]})
    if not secs:
        raise ValueError("The AI reply had no script sections.")
    return {"sections": secs, "style": info["style"], "style_name": STYLES[info["style"]],
            "angle": str(res.get("angle", "")).strip()[:80], "title_text": str(res.get("title_text", "")).strip()[:120],
            "alt_hooks": [str(h).strip() for h in (res.get("alt_hooks") or []) if str(h).strip()][:4],
            "hook_check": {k: str((res.get("hook_check") or {}).get(k, "")).strip()[:240] for k in ("curiosity_gap", "emotion", "first_frame", "payoff")
                           if str((res.get("hook_check") or {}).get(k, "")).strip()},
            "keyword": info["keyword"], "words": sum(len(s["body"].split()) for s in secs)}


def write(body: dict, chat_json, log=print) -> dict:
    prompt, info = build_prompt(body)
    log(f"Style: {STYLES[info['style']]} · {info['secs']}s (~{info['words']} words) · {info['lang']} · keyword {info['keyword']}")
    res = chat_json(prompt)
    out = normalize(res, info)
    if out["words"] > info["words"] * 1.25:      # far too long for the reel: one tightening pass
        log(f"Draft is {out['words']} words — tightening to ~{info['words']}")
        res = chat_json(prompt + f"\n\nYour last draft was {out['words']} words — too long. Rewrite it at about {info['words']} words, same JSON.")
        out = normalize(res, info)
    why = hook_fails(out)
    if why:      # the hook law is non-negotiable: one rewrite pass aimed only at the hook
        log(f"Hook check failed ({why}) — rewriting the hook")
        try:
            res2 = chat_json(prompt + f"\n\nYour last HOOK broke THE HOOK LAW because {why}. Your last hook was: \"{out['sections'][0]['body']}\". "
                             "Write a new hook that plants a specific curiosity gap and causes one strong emotion in the first second, and a first-frame "
                             "title that works with the sound off. Keep every other section as it was. Same JSON, with a filled hook_check.")
            out2 = normalize(res2, info)
            if not hook_fails(out2) or len(out2.get("hook_check") or {}) >= len(out.get("hook_check") or {}):
                out = out2
        except Exception as e:
            log(f"Hook rewrite didn't work ({str(e)[:80]}) — keeping the first draft")
    hc = out.get("hook_check") or {}
    if hc.get("emotion"):
        log(f"Hook: {hc.get('emotion', '')[:60]} · gap: {hc.get('curiosity_gap', '')[:80]}")
    log(f"✓ {len(out['sections'])} sections, {out['words']} words")
    return out


def _send_result(ch: str, obj: dict, relay):
    """The script is usually bigger than one ntfy message (4 KB), so it goes as a small JSON attachment."""
    body = json.dumps(obj, ensure_ascii=False)
    if not re.fullmatch(r"ff[a-z0-9]{6,60}", ch or ""):
        return
    if len(body.encode()) < 3600:
        relay.event(obj)
        return
    import requests
    from agent.progress import RELAY
    for _ in range(8):
        try:
            r = requests.put(f"{RELAY}/{ch}", data=body.encode(), timeout=15,
                             headers={"Filename": "script.json", "Message": json.dumps({"t": "big"}), "Firebase": "no"})
            if r.status_code < 300:
                return
        except Exception:
            pass
        import time
        time.sleep(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-event", action="store_true")
    a = ap.parse_args()
    inp = {}
    if a.from_event and os.environ.get("GITHUB_EVENT_PATH"):
        inp = (json.load(open(os.environ["GITHUB_EVENT_PATH"])).get("inputs") or {})
    from agent import groq_ai
    from agent.progress import Relay
    relay = Relay(inp.get("progress_channel") or None)
    code = 0
    try:
        if not os.environ.get("GROQ_API_KEY"):
            raise SystemExit("GROQ_API_KEY isn't set in the repo secrets, so the cloud can't write scripts.")
        out = write(inp, lambda p: groq_ai.chat_json(p, temperature=0.8), log=lambda m: (print(m, flush=True), relay.log(m)))
        _send_result(inp.get("progress_channel") or "", {"t": "script", **out}, relay)
        summ = os.environ.get("GITHUB_STEP_SUMMARY")
        if summ:
            with open(summ, "a") as fh:
                fh.write(f"### Script · {out['style_name']}\n\n" + "\n\n".join(f"**{s['title']}**\n\n{s['body']}" for s in out["sections"]) + "\n")
    except SystemExit as e:
        relay.error(str(e)); print(e, file=sys.stderr); code = 1
    except Exception as e:
        relay.error(f"Couldn't write the script: {e}"); print(e, file=sys.stderr); code = 1
    finally:
        relay.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
