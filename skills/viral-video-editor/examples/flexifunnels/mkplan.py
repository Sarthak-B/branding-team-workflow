import json
W=json.load(open('raw.words.json'))['words']; toks=[w['w'].lower().strip('.,') for w in W]
last=[0.0]
def T(ph, after=None):
    a=last[0] if after is None else after
    p=ph.lower().split()
    for i in range(len(toks)-len(p)+1):
        if W[i]['s']>=a-0.01 and toks[i:i+len(p)]==p: return round(W[i]['s'],2)
    raise SystemExit('not found '+ph)
S=[]
def sc(anchor, **k):
    t=0.0 if anchor is None else T(anchor); last[0]=t; k['start']=t; S.append(k)
PL=[{"label":"AI Voice Calling Agent","icon":"phone-call"},{"label":"AI Sales Chat Agent","icon":"message-circle"},{"label":"AI Support Chat Agent","icon":"headphones"}]
# --- intro / hook
sc(None, type='kfull', title='Mega Workshop *Tonight*', zoom=1.0)
sc('the mega workshop', type='kstack', title='[7:30 PM] Today', visual='calendar', month='TONIGHT', year='7:30 PM', days=7, startDay=0, highlight=[5], color='#8BD13F', enter='blur')
sc('will get 3', type='kstack', title='3 Mega *AI Agentic* Platforms', visual='list', items=[p['label'] for p in PL], active='all', step=.3)
sc('by the way yesterday', type='kstack', title="Yesterday's *Rundown*", visual='phone', src='assets/screen_clip.mp4', enter='whip')
sc('it was 3 minutes', type='kstack', title='3 Minutes. *3 Platforms.*', visual='pipeline', nodes=[{"icon":"phone-call","label":"Voice"},{"icon":"message-circle","label":"Sales chat"},{"icon":"headphones","label":"Support"}], hub={"label":"Your business","icon":"building-2"})
sc('how do you multiply', type='kstack', title='Multiply Your *Revenue*', visual='linegraph', points=[1,1.2,1.1,1.6,2.2,3.1,4.6,7.4], label='Business revenue', drawDur=1.4, enter='blur')
sc('they are extremely', type='kfull', zoom=1.12)
# --- case study setup
sc('by the way we', type='kstack', title='A Real *Case Study*', visual='image', src='assets/dashboard.jpg', w=900, h=500, tilt=8, enter='whip')
sc('very very powerful', type='kfull', zoom=1.18, enter='flash', emph=['powerful','hack'])
sc('listen to this', type='kstack', title='Listen *Carefully*', visual='neon', icon='ear', mode='light')
sc('29th of november', type='kstack', title='29th *November*', visual='calendar', month='NOVEMBER', year='2026', days=30, startDay=6, highlight=[29], mode='light', enter='push')
sc('our registration is less', type='kstack', title='Registrations Were *Too Low*', visual='users', highlight=.08, at=.25, hotColor='#8BD13F', percent=None, mode='light')
sc('so for the very', type='kfull', zoom=1.0, enter='blur')
sc('ai voice calling agent', type='kstack', title='Our [AI Voice] Agent', visual='selector', options=PL, selected=0, select_at=.45, enter='whip')
sc('our old hot leads', type='kstack', title='Old *Hot Leads* Database', visual='users', layout='circle', count=110, highlight=.35, at=.2, center='HOT LEADS')
sc('give them a call', type='kstack', title='Call. Qualify. *Register.*', visual='radar', centerLabel='AI agent', dots=[{"angle":20,"r":.85},{"angle":110,"r":.7},{"angle":200,"r":.9},{"angle":290,"r":.75}])
sc('okay and we gave', type='kstack', title='Just An *8-Hour* Timeline', visual='counter', **{"from":0,"to":8}, suffix=' hrs', label='Timeline given to the AI', countDur=.8, enter='blur')
sc('19567 calls', type='kstack', title='[Calls Made] By The AI', visual='counter', **{"from":0,"to":19567}, countDur=1.4, label='One AI agent', enter='flash')
sc('made all right', type='kstack', title='Every Square = *One Call*', visual='phone', src='assets/grid_fill.mp4', h=780)
sc('4792 people', type='kstack', title='Registered *Same Day*', visual='counter', **{"from":0,"to":4792}, countDur=1.2, label='Registered', enter='zoomout')
sc('on just the day', type='kstack', title='The Real *Dashboard*', visual='image', src='assets/card_registered.jpg', w=880, h=250, fit='contain')
sc('2345 people', type='kstack', title='Showed Up *Live*', visual='counter', **{"from":0,"to":2345}, countDur=1.0, label='Showed up live', enter='blur')
sc('out of those', type='kstack', title='[Bought] Live', visual='counter', **{"from":0,"to":138}, countDur=.9, label='Sales on the webinar', enter='flash')
sc('purchased live on', type='kstack', title='The AI *Calling* Funnel', visual='funnel', items=['19,567 Called','4,792 Registered','2,345 Showed Up'], badge='138 Bought', active='all')
sc('now imagine these', type='kfull', zoom=1.15, enter='blur', emph=['138'])
sc('which is not', type='kstack', title='Sales We *Never* Had', visual='split', a={"icon":"phone-off","value":"0","label":"No calls"}, b={"icon":"phone-call","value":"138","label":"AI calls"}, enter='whip')
sc('this is a very powerful', type='kfull', zoom=1.0)
sc('and im not even', type='kstack', title='Nobody Is *Talking* About It', visual='users', highlight=.03, at=.3, percent=None)
sc('because this is very new', type='kstack', title='Brand *New* To The Market', visual='bigword', word='NEW', mode='light', enter='blur')
sc('and this is just', type='kfull', zoom=1.12, enter='flash', emph=['one'])
sc('if you havent seen', type='kstack', title="Watch Yesterday's *Video*", visual='phone', src='assets/screen_clip.mp4', enter='whip')
sc('i shared multiple', type='kstack', title='More *Use Cases*', visual='cluster', center='Your|Business', count=8)
sc('whatever your business', type='kfull', zoom=1.0)
sc('thats number one', type='kstack', title='[01] Watch The Video', visual='list', items=["Watch yesterday's video","Join today's workshop"], active=0, enter='push')
sc('is in todays video', type='kstack', title='[02] Join The Workshop', visual='list', items=["Watch yesterday's video","Join today's workshop"], active=1)
sc('im going to be sharing', type='kfull', zoom=1.12, enter='blur')
sc('how can you get', type='kstack', title='Get Them *Free Of Cost*', visual='selector', options=PL, selected=0, select_at=9, cols=1, enter='zoomout')
sc('your business all right', type='kfull', zoom=1.0)
sc('see you 7.30', type='kend', title='See You At *7:30 PM*|Tonight', cardText='MEGA WORKSHOP · 7:30 PM', cardColor='#2E7D12', enter='blur')
sc('the link would', type='kend', title='Link In Your *Email*|& WhatsApp', cardText='Check your Email + WhatsApp', cardColor='#2E7D12', enter='push')
plan={"fps":30,"theme":{"style":"kallaway","accent":"#7ED321","accentDeep":"#2F6B0F"},"aroll":{"src":"src.mp4","track":"src.faces.json"},
 "words":"raw.words.json","duration":107.5,"scenes":S}
json.dump(plan,open('plan.json','w'),indent=1)
print(len(S),'scenes; full A-roll:',sum(s['type']=='kfull' for s in S))
