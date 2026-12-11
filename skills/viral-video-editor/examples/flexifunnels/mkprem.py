import json
W=json.load(open('raw.words.json'))['words']; toks=[w['w'].lower().strip('.,') for w in W]
def T(ph, a=0):
    p=ph.lower().split()
    for i in range(len(toks)-len(p)+1):
        if W[i]['s']>=a and toks[i:i+len(p)]==p: return round(W[i]['s'],2)
S=[
 {"start":0,"type":"phook","text":"I hope you are super excited for the mega workshop today","special":"mega workshop","name":"Saurabh Bhatnagar","role":"Co-founder & CEO, FlexiFunnels"},
 {"start":T('we will tell'),"type":"paroll","text":"you will get 3 mega AI agentic platforms","special":"3 mega AI","zoom":1.12},
 {"start":T('by the way yesterday'),"type":"pbroll","src":"assets/dashboard.jpg","fx":"select","track":[[0,40,560,520,240],[1.5,520,560,520,240]],"label":"Live AI calls","lead":"yesterday's","big":"rundown","enter":"blur"},
 {"start":T('how do you multiply'),"type":"pfull","mode":"light","layout":"upper","headline":"MULTIPLY|your *revenue*","upper":True,"visual":"linegraph","points":[1,1.3,1.2,2,2.8,4.4,7],"label":"Business revenue","enter":"fade"},
 {"start":T('they are extremely'),"type":"paroll","text":"they are extremely great","special":"extremely great"},
 {"start":T('by the way we had'),"type":"pfull","layout":"side","visual":"image","src":"assets/card_called.jpg","headline":"A *real*|case study","side":"left","enter":"whip"},
 {"start":T('very very powerful'),"type":"pcutout","big":"HACK","text":"a very very powerful hack","special":"powerful hack","outline":True},
 {"start":T('listen to this'),"type":"pbroll","src":"assets/grid_fill.mp4","fx":"lines","lead":"listen","big":"very carefully"},
 {"start":T('29th of november'),"type":"pfull","mode":"light","layout":"center","headline":"29th *November*","kicker":"we recently had a webinar","visual":"counter","from":0,"to":19567,"label":"Calls by one AI agent"},
]
plan={"fps":30,"theme":{"style":"premium","vibrant":"#8bdc2b","deep":"#295e0e","white":"#f9fdf4","black":"#0c0f0b"},"aroll":{"src":"src.mp4","track":"src.faces.json","matte":"matte"},"words":"raw.words.json","duration":33.5,"scenes":S}
json.dump(plan,open('plan_premium.json','w'),indent=1)
print([s['start'] for s in S])
