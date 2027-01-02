// Pure logic for Clipping Studio: sentences, moment scoring, cuts, captions, transliteration.
// No browser APIs here, so tests/studio.test.mjs can run it in Node.

export const LENGTHS={short:{label:'15–30s',min:14,max:31},medium:{label:'30–45s',min:28,max:47},long:{label:'45–75s',min:43,max:77},mixed:{label:'Mixed',min:16,max:60}};
export const MAX_MOMENTS=40;

const END=/[.?!।…]["'”’)]*$/;
/** Group timed words into sentences. Speech without punctuation is split on pauses. */
export function toSentences(words){
 const out=[];let from=0;
 for(let i=0;i<words.length;i++){
  const next=words[i+1],gap=next?next.s-words[i].e:9,len=words[i].e-words[from].s,count=i-from+1;
  const stop=!next||(END.test(words[i].w)&&count>=3)||gap>0.9||(gap>0.45&&count>=8)||(count>=34&&gap>0.12)||len>16;
  if(stop){out.push({i:out.length,a:from,b:i,s:words[from].s,e:words[i].e,gapAfter:gap,text:words.slice(from,i+1).map(x=>x.w).join(' ')});from=i+1;}
 }
 return out;
}

// Signals are kept simple and visible: each one that fires becomes a reason the user can read.
const RULES=[
 [/\?/,9,'Opens with a question'],
 [/\b(mistakes?|wrong|never|stop|don'?t|avoid|worst|galti\w*|galat|mat kar\w*|kabhi (mat|nahi)|band kar\w*)\b|गलती|गलत|कभी (मत|नहीं)|मत कर|बंद कर/i,10,'Warns about a mistake'],
 [/\b(secret|truth|nobody|no one|most people|everyone thinks|actually|honestly|raaz|sach|sacchai|koi nahi|zyada\s?tar|asli)\b|राज़?|सच|कोई नहीं|ज़?्यादातर|असली/i,9,'Reveals something surprising'],
 [/\b(how (to|do|did|i|we)|why|here'?s (how|why|what)|the (reason|way|trick|key)|kaise|kyu\w*|kyon|tarika|tareeka)\b|कैसे|क्यों|क्यूँ|तरीका/i,8,'Promises a how or why'],
 [/(₹|\$|\brs\.?\s?\d|\b\d[\d,.]*\s?(k|lakhs?|crores?|percent|%|x|times|days?|din|months?|mahine|years?|saal|hazaa?r|million|thousand)?\b)|लाख|करोड़|हज़?ार|प्रतिशत/i,7,'Has a concrete number'],
 [/\b(first|second|third|step|number one|pehl[ai]|doosr[ai]|teesr[ai]|sabse)\b|पहल[ाीे]|दूसर[ाीे]|सबसे/i,4,'Gives clear steps'],
 [/\b(imagine|story|remember when|one day|when i was|socho|sochiye|kahani|ek din|maan lo)\b|सोचो|सोचिए|कहानी|एक दिन|मान लो/i,7,'Starts a story'],
 [/\b(best|biggest|most important|game.?changer|powerful|free|easiest|fastest|zaroori|sabse (bad\w*|achh?\w*|important))\b|सबसे (बड|अच्छ|ज़रूरी)|ज़रूरी|मुफ़?्त/i,6,'Makes a strong claim'],
 [/\b(you|your|aap\w*|tum\w*)\b|आप|तुम/i,3,'Talks to the viewer'],
];
const WEAK=/^(and|so|but|or|because|also|then|which|that'?s|um+|uh+|okay|ok|right|yeah|well|aur|toh?|lekin|kyunki|matlab|haan|to|और|तो|लेकिन|क्योंकि|मतलब|हाँ|हां)\b/i;

/** Average loudness (0..1 peaks, `rate` per second) between two times. */
export function level(peaks,rate,s,e){
 let sum=0,n=0;for(let i=Math.max(0,Math.floor(s*rate)),z=Math.min(peaks.length,Math.ceil(e*rate));i<z;i++){sum+=peaks[i];n++;}
 return n?sum/n:0;
}

/** Score every sensible start→end window and return non-overlapping moments, best first. */
export function findMoments(words,{min=28,max=47,peaks=null,rate=20,limit=MAX_MOMENTS}={}){
 const S=toSentences(words);if(!S.length)return [];
 const total=words.at(-1).e-words[0].s;
 const avg=peaks?level(peaks,rate,words[0].s,words.at(-1).e)||1:1,pace=words.length/Math.max(1,total),target=(min+max)/2;
 const found=[];
 for(let a=0;a<S.length;a++){
  let best=null;
  const head=S[a].text+(S[a].b-S[a].a<5&&S[a+1]?' '+S[a+1].text:'');
  let hook=0;const reasons=[];
  for(const [re,pts,why] of RULES)if(re.test(head)){hook+=pts;reasons.push([pts,why]);}
  if(WEAK.test(S[a].text.trim()))hook-=7;
  if(a===0||S[a-1].gapAfter>0.5)hook+=4;
  for(let b=a;b<S.length;b++){
   const d=S[b].e-S[a].s;if(d>max)break;if(d<min&&!(b===S.length-1&&a===0))continue;
   const body=S.slice(a,b+1).map(x=>x.text).join(' ');
   let score=44+Math.min(30,hook),extra=[];
   let depth=0;for(const [re] of RULES)if(re.test(body))depth++;
   score+=Math.min(9,depth*1.3);
   const n=S[b].b-S[a].a+1,p=n/d;
   if(p>pace*1.08){score+=4;extra.push([4,'Fast, lively delivery']);}else if(p<pace*0.7)score-=7;
   if(peaks){const l=level(peaks,rate,S[a].s,S[b].e)/avg;if(l>1.1){score+=5;extra.push([5,'Spoken with energy']);}else if(l<0.75)score-=5;}
   if(S[b].gapAfter>0.5||END.test(words[S[b].b].w)){score+=5;extra.push([2,'Ends on a finished thought']);}
   score-=Math.abs(d-target)/target*7;
   if(!best||score>best.score)best={start:S[a].s,end:S[b].e,score,reasons:[...reasons,...extra].sort((x,y)=>y[0]-x[0]).slice(0,3).map(x=>x[1]),a,b};
  }
  if(best)found.push(best);
 }
 found.sort((x,y)=>y.score-x.score);
 return dedupe(found,limit).map(m=>({start:m.start,end:m.end,score:Math.max(1,Math.min(99,Math.round(m.score))),reasons:m.reasons,hook:hookFrom(S[m.a].text),title:titleFrom(S[m.a].text),source:'auto'}));
}
/** Keep the best of any moments that share more than a fifth of their time. */
export function dedupe(list,limit=MAX_MOMENTS){
 const keep=[];
 for(const m of list){if(keep.length>=limit)break;if(!keep.some(k=>Math.min(k.end,m.end)-Math.max(k.start,m.start)>0.2*Math.min(k.end-k.start,m.end-m.start)))keep.push(m);}
 return keep;
}
const strip=t=>t.replace(/^[\s,.–-]+|[\s,.।–-]+$/g,'');
export function hookFrom(text,maxWords=9){let w=strip(text).split(/\s+/);while(w.length>4&&WEAK.test(w[0]))w=w.slice(1);let n=w.length<=maxWords+3?w.length:maxWords;if(w.length>n)for(let i=maxWords-1;i>=3;i--)if(/[,;:.?!।]$/.test(w[i])){n=i+1;break;}const cut=w.slice(0,n).join(' ');const t=strip(cut.replace(/[,;:]$/,''))+(w.length>n&&!/[,;:.?!।]$/.test(w[n-1])?'…':'');return t.charAt(0).toUpperCase()+t.slice(1);}
export function titleFrom(text){return hookFrom(text,7);}

/** The AI answers in seconds: line its picks up with whole sentences. Anything out of range or the wrong length is repaired or dropped. */
export function fromTimes(list,sentences,limits){
 const near=(t,key)=>{let k=0;for(let i=1;i<sentences.length;i++)if(Math.abs(sentences[i][key]-t)<Math.abs(sentences[k][key]-t))k=i;return k;};
 return fromAI((Array.isArray(list)?list:[]).filter(m=>Number.isFinite(m?.a)&&Number.isFinite(m?.b)).map(m=>{const start=near(m.a,'s');return {...m,start,end:Math.max(start,near(m.b,'e'))};}),sentences,limits);
}
export function fromAI(list,sentences,{min,max}){
 const out=[];
 for(const m of Array.isArray(list)?list:[]){
  let a=Number(m.start),b=Number(m.end);if(!Number.isInteger(a)||!Number.isInteger(b)||!sentences[a]||!sentences[b]||b<a)continue;
  while(b>a&&sentences[b].e-sentences[a].s>max*1.15)b--;
  while(b<sentences.length-1&&sentences[b].e-sentences[a].s<min*0.85&&sentences[b+1].e-sentences[a].s<=max*1.15)b++;
  if(sentences[b].e-sentences[a].s<min*0.5)continue;
  out.push({start:sentences[a].s,end:sentences[b].e,score:Math.max(1,Math.min(99,Math.round(Number(m.score)||60))),title:String(m.title||'').slice(0,80)||titleFrom(sentences[a].text),hook:String(m.hook||'').slice(0,90)||hookFrom(sentences[a].text),reasons:[String(m.reason||'Picked by the AI').slice(0,140)],source:'ai',caption:String(m.caption||''),tags:String(m.tags||''),hooks:Array.isArray(m.hooks)?m.hooks:[],cut:Array.isArray(m.cut)?m.cut:[]});
 }
 return out.sort((x,y)=>y.score-x.score);
}
/** Words inside a clip, with their index in the full transcript. */
export function clipWords(words,start,end){
 let lo=0,hi=words.length;while(lo<hi){const m=(lo+hi)>>1;if((words[m].s+words[m].e)/2<start)lo=m+1;else hi=m;}
 const out=[];for(let i=lo;i<words.length&&(words[i].s+words[i].e)/2<=end;i++)out.push(i);return out;
}
/** Source ranges that stay in the clip after removed words and (optionally) long pauses. */
export function segments(words,clip,tight=false){
 let keep=[[clip.start,clip.end]];
 const drop=(s,e)=>{if(e-s<0.02)return;const next=[];for(const [a,b] of keep){if(e<=a||s>=b){next.push([a,b]);continue;}if(s>a)next.push([a,s]);if(e<b)next.push([e,b]);}keep=next;};
 const idx=clipWords(words,clip.start,clip.end),cut=new Set(clip.cuts||[]);
 for(const i of idx)if(cut.has(i)){const prev=words[i-1],next=words[i+1];drop(prev?Math.max(prev.e,words[i].s-0.12):words[i].s,next&&next.s<=clip.end?Math.min(next.s,words[i].e+0.35):words[i].e);}
 if(tight){const live=idx.filter(i=>!cut.has(i));
  if(live.length){if(words[live[0]].s-clip.start>0.35)drop(clip.start,words[live[0]].s-0.12);if(clip.end-words[live.at(-1)].e>0.5)drop(words[live.at(-1)].e+0.25,clip.end);}
  for(let k=1;k<live.length;k++){const a=words[live[k-1]].e,b=words[live[k]].s;if(b-a>0.42)drop(a+0.12,b-0.1);}}
 return keep.filter(([a,b])=>b-a>0.06);
}
const FILLER=/^(u+h+|u+h*m+|e+r+m?|a+h+|h+m+|m{2,}|m+h+m+|अं+|उम्म*|हम्म*)$/i;
// Only these small words are ever cut when doubled ("I I", "to to"). Doubling is good grammar elsewhere: "very very", "dheere dheere".
const STUTTER=new Set('i a an the to and so we is in it that this of but if on my your they he she was are for with or as at because aur ki ke ka ko se to toh main mein hum jo yeh ye woh wo ek par है की के का को से तो मैं में हम जो यह ये वह वो एक और कि'.split(' '));
/** Words an editor would remove: um and uh, stumbles, and phrases said twice in a row. Returns word numbers. */
export function autoCuts(words){
 const bare=words.map(x=>x.w.toLowerCase().normalize('NFC').replace(/[^\p{L}\p{M}\p{N}]/gu,'')),out=new Set(),ends=i=>/[.?!।]["'”’)]*$/.test(words[i].w);
 for(let i=0;i<words.length;i++){
  if(FILLER.test(bare[i])){out.add(i);continue;}
  if(/\w-$/.test(words[i].w)&&bare[i+1]?.startsWith(bare[i])){out.add(i);continue;}
  if(STUTTER.has(bare[i])&&bare[i]===bare[i+1]&&!ends(i)&&words[i+1].s-words[i].e<1.5){out.add(i);continue;}
  for(let n=5;n>=2;n--){
   if(i+2*n>words.length)continue;let same=true;for(let k=0;k<n&&same;k++)same=!!bare[i+k]&&bare[i+k]===bare[i+n+k]&&!ends(i+k);
   if(same&&new Set(bare.slice(i,i+n)).size>1&&words[i+n].s-words[i+n-1].e<1.5){for(let k=0;k<n;k++)out.add(i+k);i+=n-1;break;}
  }
 }
 return [...out].sort((a,b)=>a-b);
}
/** All the clean-up for one clip: the rules above plus the AI's cuts (in seconds). Never more than a quarter of the clip by the AI. */
export function cleanUp(words,clip,rules,aiCuts=[]){
 const idx=clipWords(words,clip.start-45,clip.end+45),wide=new Set(idx),inside=clipWords(words,clip.start,clip.end),cut=new Set(rules.filter(i=>wide.has(i)));let room=Math.floor(inside.length*.25);
 for(const [a,b] of Array.isArray(aiCuts)?aiCuts:[]){const list=inside.filter(i=>(words[i].s+words[i].e)/2>=a&&(words[i].s+words[i].e)/2<=b);if(!list.length||list.length>room)continue;room-=list.length;list.forEach(i=>cut.add(i));}
 return [...cut].sort((x,y)=>x-y);
}
/** A small zoom that changes at a cut makes the jump look meant. Returns the zoom for a source time. */
export function punch(segs){
 let on=false,since=0,out=0;const marks=segs.map(([a,b],i)=>{if(i&&a-segs[i-1][1]>.05&&out-since>1.8){on=!on;since=out;}out+=b-a;return [a,on?1.09:1];});
 return t=>{let z=1;for(const [a,k] of marks)if(t>=a-.001)z=k;return z;};
}
/** When to show the name tag: the first stretch of about 3 seconds where the main speaker is on screen. */
export function tagTime(segs,clip,secs=3.4){
 const total=keptLength(segs);let from=-1;for(let t=.5;t<total;t+=.1){if(frameAt(clip,toSource(segs,t)).main){if(from<0)from=t;if(t-from>=secs)return [from,from+secs];}else from=-1;}return null;
}
export const keptLength=segs=>segs.reduce((t,[a,b])=>t+b-a,0);
/** Output time → source time. */
export function toSource(segs,t){for(const [a,b] of segs){if(t<b-a)return a+t;t-=b-a;}return segs.length?segs.at(-1)[1]-0.001:0;}
/** Source time → output time (cut parts collapse to the join). */
export function toOutput(segs,s){let t=0;for(const [a,b] of segs){if(s<a)return t;if(s<b)return t+s-a;t+=b-a;}return t;}

/** Group a clip's words into short on-screen caption lines. */
export function captionLines(words,clip,{perLine=4,script='original'}={}){
 const cut=new Set(clip.cuts||[]),lines=[];let cur=[];
 const flush=()=>{if(cur.length){lines.push(cur);cur=[];}};
 const live=clipWords(words,clip.start,clip.end).filter(i=>!cut.has(i));
 live.forEach((i,k)=>{
  const w=words[i],text=displayWord(words,clip,i,script);if(!text)return;
  const prev=cur.at(-1);if(prev&&(w.s-prev.e>0.6||cur.length>=perLine||cur.reduce((n,x)=>n+x.w.length+1,0)+text.length>perLine*7+4))flush();
  cur.push({i,w:text,s:w.s,e:w.e});
  if(/[.?!।,;:]$/.test(text)&&cur.length>=Math.min(2,perLine))flush();
 });flush();
 return lines.map((ws,k)=>{const next=lines[k+1]?.[0].s??Infinity;return {words:ws,s:ws[0].s,e:Math.min(next,ws.at(-1).e+0.5)};});
}
export function displayWord(words,clip,i,script){
 if(clip.edits&&clip.edits[i]!==undefined)return clip.edits[i];
 if(script==='roman'){if(clip.roman&&clip.roman[i]!==undefined)return clip.roman[i];return romanize(words[i].w);}
 return words[i].w;
}

// Devanagari → everyday Hinglish spelling, with the silent "a" rules people expect ("करना" → "karna").
const CONS={क:'k',ख:'kh',ग:'g',घ:'gh',ङ:'n',च:'ch',छ:'chh',ज:'j',झ:'jh',ञ:'n',ट:'t',ठ:'th',ड:'d',ढ:'dh',ण:'n',त:'t',थ:'th',द:'d',ध:'dh',न:'n',प:'p',फ:'f',ब:'b',भ:'bh',म:'m',य:'y',र:'r',ल:'l',ळ:'l',व:'v',श:'sh',ष:'sh',स:'s',ह:'h'};
const NUKTA={क:'q',ख:'kh',ग:'g',ज:'z',ड:'d',ढ:'dh',फ:'f'};
const VOW={अ:'a',आ:'aa',इ:'i',ई:'ee',उ:'u',ऊ:'oo',ऋ:'ri',ए:'e',ऐ:'ai',ओ:'o',औ:'au',ऑ:'o',ऍ:'e'};
const SIGN={'ा':'aa','ि':'i','ी':'ee','ु':'u','ू':'oo','ृ':'ri','े':'e','ै':'ai','ो':'o','ौ':'au','ॉ':'o','ॅ':'e'};
const COMMON={है:'hai',हैं:'hain',मैं:'main',में:'mein',हम:'hum',तुम:'tum',यह:'yeh',ये:'ye',वह:'woh',वो:'woh',और:'aur',नहीं:'nahi',की:'ki',भी:'bhi',ही:'hi',जो:'jo',क्या:'kya',क्यों:'kyun',हाँ:'haan',हां:'haan',एक:'ek',पर:'par',आप:'aap',को:'ko',से:'se',का:'ka',के:'ke',तो:'toh',मेरा:'mera',सकते:'sakte',लिए:'liye',बिजनेस:'business',बिज़नेस:'business',फनल:'funnel',मार्केटिंग:'marketing',कोर्स:'course',वेबसाइट:'website',कस्टमर:'customer',ऑनलाइन:'online',सेल्स:'sales',लीड्स:'leads',वीडियो:'video',कंटेंट:'content',प्रोडक्ट:'product',क्लाइंट:'client',पेज:'page',फिर:'phir',फेल:'fail',पहले:'pehle',पहला:'pehla',पहली:'pehli',मैंने:'maine',चाहते:'chahte',चाहता:'chahta',चाहिए:'chahiye',क्योंकि:'kyunki',रुपये:'rupaye',रुपए:'rupaye',मार्केट:'market',कॉल:'call',टीम:'team',क्लास:'class',लाइव:'live',फ्री:'free'};
export function romanize(word){
 return word.normalize('NFC').replace(/[\u0900-\u097F]+/g,run=>{
  run=run.replace(/।/g,'.').normalize('NFD').normalize('NFC');
  if(COMMON[run])return COMMON[run];
  const u=[];// syllables: {c:consonant, v:vowel|null(inherent), n:nasal}
  let tail='';
  for(let i=0;i<run.length;i++){
   const ch=run[i];let c=CONS[ch];
   if(c){let j=i+1;if(run[j]==='़'){c=NUKTA[ch]||c;j++;}
    if(run[j]==='्'){u.push({c,v:''});i=j;}else if(SIGN[run[j]]){u.push({c,v:SIGN[run[j]]});i=j;}else{u.push({c,v:null});i=j-1;}continue;}
   if(VOW[ch])u.push({c:'',v:VOW[ch]});
   else if(ch==='ं'||ch==='ँ'){if(u.length)u.at(-1).n=true;}
   else if(ch==='ः'){if(u.length)u.at(-1).h=true;}
   else if(ch>='०'&&ch<='९')u.push({c:String(ch.charCodeAt(0)-0x966),v:''});
   else if(ch==='.')tail+='.';
  }
  const n=u.length;
  if(n>1&&u[n-1].v===null&&!u[n-1].n)u[n-1].v='';
  for(let i=n-2;i>0;i--)if(u[i].v===null&&!u[i].n&&!u[i-1].n&&u[i-1].v!==''&&u[i+1].v!==''&&!(u[i+1].v===null))u[i].v='';
  const beats=u.filter(x=>x.v!=='').length;
  return u.map((x,i)=>{let v=x.v===null?'a':x.v;const last=i===n-1;if(v==='aa'&&!last&&!x.n&&(i>0||(beats>2&&x.c)))v='a';if(last&&v==='aa')v='a';if(last&&v==='ee')v='i';if(last&&v==='oo')v='u';return x.c+v+(x.n?(last&&v.length>1?'n':/^[pbm]/.test(u[i+1]?.c||'')?'m':'n'):'')+(x.h?'h':'');}).join('').replace(/chchh/g,'chh')+tail;
 });
}
export const hasHindi=words=>words.some(w=>/[\u0900-\u097F]/.test(w.w));

export function clock(t,tenths=false){t=Math.max(0,t);const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;const ss=tenths?s.toFixed(1).padStart(4,'0'):String(Math.floor(s)).padStart(2,'0');return (h?h+':'+String(m).padStart(2,'0'):m)+':'+ss;}
export function safeName(t){return (t||'clip').normalize('NFKC').replace(/[^\p{L}\p{M}\p{N}]+/gu,'-').replace(/^-+|-+$/g,'').slice(0,60)||'clip';}
export function csv(rows){return '\ufeff'+rows.map(r=>r.map(v=>{let t=String(v??'');if(/^[=+\-@\t\r]/.test(t))t="'"+t;return '"'+t.replaceAll('"','""')+'"';}).join(',')).join('\r\n');}

/** Subtitle files (.srt or .vtt) → timed words, spreading each line's words by their length. */
export function parseSubtitles(text){
 const time=t=>{const p=t.trim().replace(',','.').split(':').map(Number);return p.reduce((a,b)=>a*60+b,0);};const words=[];
 for(const block of text.replace(/\r/g,'').split(/\n\n+/)){
  const lines=block.split('\n'),k=lines.findIndex(l=>l.includes('-->'));if(k<0)continue;
  const [a,b]=lines[k].split('-->');const s=time(a),e=time(b.trim().split(/\s/)[0]);
  const ws=lines.slice(k+1).join(' ').replace(/<[^>]+>/g,'').replace(/^[A-Z][\p{L} .'’-]{1,40}: /u,'').split(/\s+/).filter(Boolean);if(!ws.length||!(e>s))continue;
  const chars=ws.reduce((n,w)=>n+w.length+1,0);let t=s;for(const w of ws){const d=(e-s)*(w.length+1)/chars;words.push({w,s:t,e:t+d*0.96});t+=d;}
 }
 return words.sort((x,y)=>x.s-y.s);
}

/** Give a pick a little air before the first word and after the last, without touching neighbouring words. */
export function pad(words,start,end){
 let a=0;while(a<words.length&&words[a].e<=start+0.02)a++;let b=words.length-1;while(b>0&&words[b].s>=end-0.02)b--;
 const prev=words[a-1],next=words[b+1];return {start:Math.max(0,prev?Math.min(start,Math.max(prev.e,start-0.12)):start-0.12),end:next?Math.max(end,Math.min(next.s,end+0.25)):end+0.25};
}
export const suggestCount=seconds=>Math.max(3,Math.min(30,Math.round(seconds/240)));
/** Framing at a moment in the source. Clips with camera changes keep one framing per camera shot. */
export function shotIndex(shots,t){let k=0;for(let i=1;i<(shots?.length||0);i++)if(shots[i].t<=t+0.001)k=i;return k;}
export function frameAt(clip,t){const f=clip.frame;return f.layout==='fill'&&clip.shots?.length?{...f,...clip.shots[shotIndex(clip.shots,t)]}:f;}

/** One name per video for a link: short, mobile, shared and tracked versions of the same link are equal. */
export function linkKey(link){
 let u;try{u=new URL(link);}catch{return link;}
 const h=u.hostname.toLowerCase().replace(/^(www|m|music|player|web)\./,''),p=u.pathname.replace(/\/+$/,''),q=u.searchParams;let m;
 if(/^(youtube\.com|youtu\.be|youtube-nocookie\.com)$/.test(h)){const v=h==='youtu.be'?p.slice(1).split('/')[0]:q.get('v')||(p.match(/^\/(?:shorts|live|embed|v)\/([\w-]+)/)||[])[1];if(v)return 'yt:'+v;if(q.get('list'))return 'ytlist:'+q.get('list');}
 if(/^(drive|docs)\.google\.com$/.test(h)){const d=(p.match(/\/(?:d|folders)\/([\w-]{10,})/)||[])[1]||q.get('id');if(d)return 'gd:'+d;}
 if(h==='vimeo.com'&&!/showcase|album/.test(p)&&(m=p.match(/(?:^|\/)(\d{5,})(?:\/|$)/)))return 'vimeo:'+m[1];
 if(h==='loom.com'&&(m=p.match(/\/(?:share|embed)\/([a-f0-9]{16,})/)))return 'loom:'+m[1];
 const keep=[...q].filter(([k])=>!/^(utm_.*|fbclid|gclid|igshid?|si|feature|ref|usp|dl|raw|t|start|share|source)$/i.test(k)).map(x=>x.join('=')).sort().join('&');
 return h+(u.port?':'+u.port:'')+p+(keep?'?'+keep:'');
}
