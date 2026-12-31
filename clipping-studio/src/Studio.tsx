import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {ArrowLeft,Check,CheckCircle2,Download,FolderDown,LoaderCircle,Plus,Redo2,Search,Trash2,Undo2,X,TriangleAlert} from 'lucide-react';
import {dash,type Team} from './bridge';
import {buildMoments,chooseWithAI,findWithAI,inspect,readAudio,transcribe,Stopped,type Ask,type Moment} from './engine';
import {exportClip} from './exporter';
import {dress,findShots,findSpeaker} from './framing';
import {MAX_MOMENTS,LENGTHS,clipWords,clock,csv,displayWord,frameAt,hasHindi,hookFrom,keptLength,pad,parseSubtitles,romanize,safeName,segments,suggestCount,shotIndex,titleFrom,toSentences} from './logic.mjs';
import {deleteProject,listProjects,projectId,saveProject} from './store';
import {defaultLook,newFrame,PEAK_RATE,type Clip,type Info,type Length,type Look,type Project,type Setup,type Word} from './types';
import Start,{Count,Pick} from './Start';
import Preview,{type PreviewApi} from './Preview';
import Timeline,{type TimelineApi} from './Timeline';
import Inspector from './Inspector';

const cap=(t:string)=>t.charAt(0).toUpperCase()+t.slice(1);
const uid=()=>Math.random().toString(36).slice(2,10);
const firstSetup=():Setup=>{try{const s=JSON.parse(localStorage.getItem('clipping-studio:setup')||'');if(s.count&&LENGTHS[s.length as Length])return s;}catch{}return {count:10,length:'medium',language:'hinglish',engine:'team'};};
const firstLook=():Look=>{try{return {...defaultLook(),...JSON.parse(localStorage.getItem('clipping-studio:look')||'{}')};}catch{return defaultLook();}};
/** p is 0 to 1, or below 0 when there is no way to tell how far along it is. */
type Work={stage:'audio'|'words'|'moments';p:number;note:string;text:string};
type Job={id:string;name:string;state:'waiting'|'working'|'done'|'failed';p:number;error?:string};
type Edit={pool:Clip[];look:Look};

const setNotice=(t:string)=>{if(t)dash().toast(t);};

export default function Studio({host,onReady}:{host:HTMLElement;onReady:(show:(v:boolean)=>void)=>void}){
 const [visible,setVisible]=useState(true),[team,setTeam]=useState<Team>(()=>dash().team());
 const [phase,setPhase]=useState<'start'|'work'|'edit'>('start'),[file,setFile]=useState<File|null>(null),[url,setUrl]=useState(''),[info,setInfo]=useState<Info|null>(null),[setup,setSetup]=useState<Setup>(firstSetup),[busy,setBusy]=useState(false),[error,setError]=useState(''),[recent,setRecent]=useState<Project[]>([]),[subs,setSubs]=useState<{name:string;words:Word[]}|null>(null);
 const [work,setWork]=useState<Work>({stage:'audio',p:0,note:'',text:''}),[words,setWords]=useState<Word[]>([]),[peaks,setPeaks]=useState<Uint8Array>(new Uint8Array()),[edit,setEdit]=useState<Edit>({pool:[],look:defaultLook()}),[count,setCount]=useState(10),[current,setCurrent]=useState(''),[thumbs,setThumbs]=useState<Record<string,string>>({}),[active,setActive]=useState(-1);
 const [find,setFind]=useState<string|null>(null),[panel,setPanel]=useState(false),[jobs,setJobs]=useState<Job[]>([]),[quality,setQuality]=useState<'best'|'small'>('best'),[repick,setRepick]=useState(false);
 const abort=useRef<AbortController|null>(null),exporting=useRef<AbortController|null>(null),handle=useRef<FileSystemFileHandle|undefined>(undefined),preview=useRef<PreviewApi>(null),timeline=useRef<TimelineApi>(null),past=useRef<Edit[]>([]),future=useRef<Edit[]>([]),lastKey=useRef({key:'',at:0}),reopen=useRef<Project|null>(null),again=useRef<HTMLInputElement>(null),root=useRef<HTMLDivElement>(null);
 const {pool,look}=edit;
 // Until someone picks who does the work, use the AI when it is ready and this browser when it is not.
 const engine:Setup['engine']=setup.chosen?setup.engine:team.ok?'team':'fast',ai=team.ok;
 useEffect(()=>{listProjects().then(setRecent);onReady(setVisible);},[]);
 useEffect(()=>{if(!visible)return;const look=()=>setTeam(old=>{const t=dash().team();return JSON.stringify(t)===JSON.stringify(old)?old:t;});look();const t=setInterval(look,2500);return()=>clearInterval(t);},[visible]);
 useEffect(()=>dash().phase(phase),[phase]);
 useEffect(()=>{try{localStorage.setItem('clipping-studio:setup',JSON.stringify(setup));}catch{}},[setup]);
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
 useEffect(()=>{if(!visible)preview.current?.pause();},[visible]);
 const running=jobs.some(j=>j.state==='working'||j.state==='waiting');
 useEffect(()=>{if(phase!=='work'&&!running)return;const stop=(e:BeforeUnloadEvent)=>{e.preventDefault();};addEventListener('beforeunload',stop);return()=>removeEventListener('beforeunload',stop);},[phase,running]);

 // ---- editing with undo; quick repeats of the same change are one step
 const change=useCallback((fn:(e:Edit)=>Edit,key='')=>{setEdit(old=>{const next=fn(old),now=performance.now();if(next===old)return old;if(!key||lastKey.current.key!==key||now-lastKey.current.at>900){past.current=[...past.current.slice(-79),old];future.current=[];}lastKey.current={key,at:now};return next;});},[]);
 const undo=()=>setEdit(old=>{const p=past.current.pop();if(!p)return old;future.current.push(old);lastKey.current.key='';return p;}),redo=()=>setEdit(old=>{const n=future.current.pop();if(!n)return old;past.current.push(old);lastKey.current.key='';return n;});
 const setClip=useCallback((id:string,x:Partial<Clip>,key='')=>change(e=>({...e,pool:e.pool.map(c=>c.id===id?{...c,...x,touched:true}:c)}),key&&id+key),[change]);
 const setLook=useCallback((x:Partial<Look>,key='')=>change(e=>{const look={...e.look,...x};try{const {hookY,y,...keep}=look;localStorage.setItem('clipping-studio:look',JSON.stringify({...keep,hookY,y,script:undefined}));}catch{}return {...e,look};},'look'+key),[change]);

 // The list shows the best N, plus anything the person has worked on.
 const clips=useMemo(()=>{let n=0;return pool.filter(c=>c.source==='manual'||c.approved||c.touched||n<count?(c.source!=='manual'&&n++,true):false);},[pool,count]);
 const picks=pool.filter(c=>c.source!=='manual').length,clip=clips.find(c=>c.id===current)||clips[0],approved=clips.filter(c=>c.approved);
 useEffect(()=>{if(phase!=='edit'||!file||!info)return;const missing=clips.filter(c=>!thumbs[c.id]);if(!missing.length)return;const a=new AbortController(),t=setTimeout(()=>dress(file,missing,info.width,info.height,(id,u,frame)=>{setThumbs(x=>({...x,[id]:u}));setEdit(e=>({...e,pool:e.pool.map(c=>c.id===id&&!c.framed?{...c,framed:true,frame:frame||c.frame}:c)}));},a.signal),150);return()=>{clearTimeout(t);a.abort();};},[clips.map(c=>c.id).join(),phase,file]);
 useEffect(()=>{if(phase!=='edit'||!info||!file)return;const t=setTimeout(async()=>{const ok=await saveProject({id:projectId(file),info,setup:{...setup,count},words,peaks,pool,look,updated:Date.now(),handle:handle.current,poster:thumbs[pool[0]?.id]});if(!ok)setNotice('Your edits could not be saved in this browser. Export before you close the page.');},700);return()=>clearTimeout(t);},[edit,phase,words,count,thumbs]);

 // ---- opening
 async function open(f:File,h?:FileSystemFileHandle){setError('');setBusy(true);try{const i=await inspect(f);const saved=reopen.current||recent.find(p=>p.id===projectId(f));reopen.current=null;handle.current=h;setFile(f);setUrl(URL.createObjectURL(f));setInfo(i);if(saved&&saved.id===projectId(f))restore(saved);else{if(saved)setNotice('That is a different video, so it was opened as a new project.');setSubs(null);if(!localStorage.getItem('clipping-studio:count'))setSetup(s=>({...s,count:Math.min(10,suggestCount(i.duration))}));}}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 function restore(p:Project){past.current=[];future.current=[];setWords(p.words);setPeaks(p.peaks);setSetup(s=>({...p.setup,engine:s.engine,chosen:s.chosen}));setCount(p.setup.count);setThumbs({});setEdit({pool:p.pool,look:{...defaultLook(),...p.look}});setCurrent(p.pool[0]?.id||'');setPhase('edit');}
 async function openRecent(p:Project){const h=p.handle as any;if(h){try{if(await h.queryPermission({mode:'read'})==='granted'||await h.requestPermission({mode:'read'})==='granted'){reopen.current=p;await open(await h.getFile(),h);return;}}catch{/* moved or renamed: ask for it below */}}reopen.current=p;setNotice(`Choose “${p.info.name}” again to continue. The video itself is never stored.`);again.current?.click();}
 async function addSubs(f:File|null){if(!f){setSubs(null);return;}const w=parseSubtitles(await f.text().catch(()=>''));if(!w.length){setError('No timed lines were found in that transcript. Use an .srt or .vtt file.');return;}setError('');setSubs({name:f.name,words:w});}
 function leave(){if(running&&!confirm('Stop exporting and close this video?'))return;abort.current?.abort();exporting.current?.abort();setJobs([]);setPanel(false);setPhase('start');setFile(null);setUrl('');setInfo(null);setSubs(null);setPeaks(new Uint8Array());setWords([]);setEdit({pool:[],look:firstLook()});listProjects().then(setRecent);}

 // ---- finding moments
 const asClips=(list:Moment[],ws:Word[],roman:boolean):Clip[]=>list.map(m=>({id:uid(),...pad(ws,m.start,m.end),score:m.score,reasons:m.reasons,title:cap(roman?romanize(m.title):m.title),hook:cap(roman?romanize(m.hook):m.hook),source:m.source,approved:false,touched:false,cuts:[],edits:{},frame:newFrame(),caption:m.caption||'',tags:m.tags||'',hooks:m.hooks?.length?m.hooks:undefined}));
 async function run(){
  if(!file||!info)return;const a=new AbortController();abort.current=a;setError('');setWork({stage:'audio',p:0,note:'',text:''});setPhase('work');
  const progress=(stage:Work['stage'],p:number,note='',fresh?:Word[])=>setWork(w=>({stage,p,note:note||(stage===w.stage&&fresh?w.note:''),text:fresh?.length?(w.text+' '+fresh.map(x=>x.w).join(' ')).slice(-420):w.text}));
  // Work done in this browser goes on the Runs page too; AI jobs put themselves there.
  let ended=engine==='team'?null:dash().log('Find moments · '+info.name,()=>{a.abort();setPhase('start');});const end=(...x:Parameters<NonNullable<typeof ended>>)=>{ended?.(...x);ended=null;};
  try{
   if(!info.hasAudio)throw Error('This video has no sound, so there is nothing to find moments in.');
   const look=firstLook(),ask:Ask={signal:a.signal,title:'Find moments · '+info.name,cta:look.cta,brand:look.handle,note:(step,text)=>{const m=text.match(/listened to ([\d:]+) of ([\d:]+)/),sec=(t:string)=>t.split(':').reduce((n,x)=>n*60+ +x,0),sent=text.match(/(\d+)%/);progress(subs||step>=2?'moments':'words',m?sec(m[1])/sec(m[2]):sent?+sent[1]/100:-1,text);}};
   const sound=await readAudio(file,info.duration,progress,a.signal);
   let ws:Word[],picks:any[]=[],note='';
   if(subs){ws=subs.words.filter(w=>w.s<info.duration);if(engine==='team'&&ws.length>=12)picks=await chooseWithAI(ws,setup,ask);}
   else if(engine==='team'){progress('words',-1,'Sending the sound');({words:ws,picks,note}=await findWithAI(sound.pcm,info.duration,setup,ask));}
   else ws=await transcribe(sound.pcm,{...setup,engine},progress,a.signal);
   if(a.signal.aborted)throw new Stopped();
   if(ws.length<12)throw Error('Almost no speech was found. Check that the video has clear talking and that the spoken language is right.');
   progress('moments',1);const list=buildMoments(ws,sound.peaks,setup,picks);
   if(!list.length)throw Error('No moment of that length was found. Try a shorter clip length.');
   const roman=setup.language!=='hindi'&&hasHindi(ws),p=asClips(list,ws,roman);try{localStorage.setItem('clipping-studio:count',String(setup.count));}catch{}
   past.current=[];future.current=[];setWords(ws);setPeaks(sound.peaks);setThumbs({});setCount(setup.count);setEdit({pool:p,look:{...look,script:roman?'roman':'original'}});setCurrent(p[0].id);setPhase('edit');end('done','',Math.min(p.length,setup.count));
   if(note)dash().toast(note,true);else if(p.length<setup.count)setNotice(`This video has ${p.length} separate moments of that length, so that is what you get.`);
  }catch(e){const stopped=e instanceof Stopped||a.signal.aborted;end(stopped?'cancelled':'error',stopped?'Stopped by you':(e as Error).message);if(abort.current===a){setPhase('start');if(!stopped)setError((e as Error).message);}}
 }
 async function changeLength(length:Length){
  const a=new AbortController();abort.current=a;setRepick(true);setSetup(s=>({...s,length}));
  try{const next={...setup,length,count},picks=engine==='team'&&ai?await chooseWithAI(words,next,{signal:a.signal,title:'New picks · '+(info?.name||''),cta:look.cta,brand:look.handle,note:()=>{}}):[],list=buildMoments(words,peaks,next,picks);if(a.signal.aborted)return;const kept=pool.filter(c=>c.approved||c.touched||c.source==='manual'),fresh=asClips(list,words,look.script==='roman').filter(m=>!kept.some(k=>Math.min(k.end,m.end)-Math.max(k.start,m.start)>.5*(m.end-m.start)));change(e=>({...e,pool:[...kept,...fresh]}));if(kept.length)setNotice(`New picks are in. ${kept.length} clip${kept.length>1?'s':''} you already worked on stayed.`);else if(fresh[0])setCurrent(fresh[0].id);}
  catch(e){if(!a.signal.aborted)dash().toast((e as Error).message,true);}finally{setRepick(false);}
 }
 function addOwn(at:number){const S=toSentences(words),k=Math.max(0,S.findIndex((s:any)=>s.e>at)),max=LENGTHS[setup.length].max;let b=k;while(S[b+1]&&S[b+1].e-S[k].s<=max)b++;if(!S[k])return;const c:Clip={...asClips([{start:S[k].s,end:S[b].e,score:0,reasons:['Added by you'],title:titleFrom(S[k].text),hook:hookFrom(S[k].text),source:'auto'}],words,look.script==='roman')[0],source:'manual',touched:true};change(e=>({...e,pool:[c,...e.pool]}));setCurrent(c.id);setFind(null);}
 const hits=useMemo(()=>{const q=(find||'').trim().toLowerCase();if(q.length<2)return [];return toSentences(words).filter((s:any)=>s.text.toLowerCase().includes(q)||romanize(s.text).toLowerCase().includes(q)).slice(0,30);},[find,words]);

 // ---- AI wording for one clip
 // Framing changes apply to the camera shot on screen, or to the whole clip when there is only one.
 const at=()=>preview.current?.now()??clip?.start??0;
 const setFrame=(f:Partial<Clip['frame']>,k:string)=>{if(!clip)return;if(clip.frame.layout==='fill'&&clip.shots?.length&&!f.layout){const i=shotIndex(clip.shots,at());setClip(clip.id,{manual:true,shots:clip.shots.map((s,n)=>n===i?{...s,...f}:s)},k+i);}else setClip(clip.id,{framed:true,manual:true,frame:{...clip.frame,...f}},k);};
 const shotsFor=async(c:Clip,signal:AbortSignal)=>{if(!file||!info||c.manual||c.shots||c.frame.layout!=='fill')return c;const shots=await findShots(file,c,info.width,info.height,signal).catch(()=>null);if(!shots||signal.aborted)return c;setEdit(e=>({...e,pool:e.pool.map(x=>x.id===c.id&&!x.manual?{...x,shots}:x)}));if(shots.length>1)setThumbs(({[c.id]:_,...rest})=>rest);return {...c,shots};};
 const nextShots=clips.find(c=>c.id===clip?.id&&c.framed&&!c.manual&&!c.shots&&c.frame.layout==='fill')||clips.find(c=>c.framed&&!c.manual&&!c.shots&&c.frame.layout==='fill');
 useEffect(()=>{if(phase!=='edit'||!nextShots||running||clips.some(c=>!thumbs[c.id]))return;const a=new AbortController(),t=setTimeout(()=>shotsFor(nextShots,a.signal),250);return()=>{clearTimeout(t);a.abort();};},[nextShots?.id,phase,running,Object.keys(thumbs).length]);
 const clipText=(c:Clip)=>clipWords(words,c.start,c.end).filter((i:number)=>!c.cuts.includes(i)).map((i:number)=>displayWord(words,c,i,look.script)).join(' ');
 const askFor=(c:Clip,what:string)=>({title:what+' · '+(c.title||'clip'),signal:new AbortController().signal,onNote:()=>{}});
 async function writePost(){if(!clip)return;const d=await dash().job('post',{text:clipText(clip),language:setup.language,cta:look.cta,brand:look.handle},askFor(clip,'Write the post'));setClip(clip.id,{caption:d.caption,tags:d.tags,hooks:d.hooks},'post'+performance.now());setNotice('Caption written. Three hook ideas are waiting in the Text tab.');}
 const hindiIn=(c:Clip)=>(clipWords(words,c.start,c.end) as number[]).filter(i=>/[\u0900-\u097F]/.test(words[i].w)&&c.roman?.[i]===undefined);
 async function fixSpelling(){if(!clip)return;const idx=hindiIn(clip),d=await dash().job('spell',{words:idx.map(i=>words[i].w)},askFor(clip,'Fix the spelling')),roman={...clip.roman};idx.forEach((i,k)=>{if(d.words[k])roman[i]=d.words[k];});setClip(clip.id,{roman},'spell'+performance.now());}

 // ---- export
 const download=(b:Blob,name:string)=>{const u=URL.createObjectURL(b),a=document.createElement('a');a.href=u;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),60000);};
 async function exportAll(list:Clip[]){
  if(!file||!info||!list.length||running)return;const a=new AbortController();let dir:any=null;
  if(list.length>1&&(window as any).showDirectoryPicker){try{dir=await (window as any).showDirectoryPicker({mode:'readwrite'});}catch(e){if((e as Error).name==='AbortError')return;}}
  exporting.current=a;preview.current?.pause();const end=dash().log(list.length>1?`Export ${list.length} clips · ${info.name}`:`Export · ${list[0].title}`,()=>a.abort());const used=new Set<string>(),names=list.map((c,i)=>{let n=(list.length>1?String(i+1).padStart(2,'0')+'-':'')+safeName(c.title);while(used.has(n))n+='-2';used.add(n);return n+'.mp4';});
  setJobs(list.map((c,i)=>({id:c.id,name:names[i],state:'waiting',p:0})));setPanel(true);const put=(id:string,x:Partial<Job>)=>setJobs(j=>j.map(y=>y.id===id?{...y,...x}:y));
  const save=async(b:Blob,name:string)=>{if(!dir){download(b,name);return;}const w=await (await dir.getFileHandle(name,{create:true})).createWritable();await w.write(b);await w.close();};
  const ok:number[]=[];
  for(let i=0;i<list.length;i++){let c=list[i];if(a.signal.aborted)break;put(c.id,{state:'working'});try{c=await shotsFor(c,a.signal);const b=await exportClip(file,{clip:c,look,words,srcW:info.width,srcH:info.height},quality,p=>put(c.id,{p}),a.signal);await save(b,names[i]);ok.push(i);put(c.id,{state:'done',p:1});}catch(e){if(a.signal.aborted)break;put(c.id,{state:'failed',error:(e as Error).message});}}
  if(ok.length&&list.length>1)await save(new Blob([csv([['file','title','hook','caption','hashtags','seconds'],...ok.map(i=>{const c=list[i];return [names[i],c.title,c.hook,c.caption,c.tags,Math.round(keptLength(segments(words,c,look.tight)))];})])],{type:'text/csv'}),'posts.csv').catch(()=>{});
  end(a.signal.aborted?'cancelled':ok.length?'done':'error',a.signal.aborted?'Stopped by you':ok.length?'':'No clip could be saved.',ok.length);
  if(a.signal.aborted)setJobs(j=>j.filter(x=>x.state==='done'||x.state==='failed'));
 }

 // ---- keyboard
 const go=(d:number)=>{if(!clip)return;const k=clips.findIndex(c=>c.id===clip.id)+d;if(clips[k]){setCurrent(clips[k].id);root.current?.querySelector('#cs-'+clips[k].id)?.scrollIntoView({block:'nearest',inline:'nearest'});}};
 const approve=(c:Clip)=>change(e=>({...e,pool:e.pool.map(x=>x.id===c.id?{...x,approved:!x.approved}:x)}));
 const remove=(c:Clip)=>{const k=clips.findIndex(x=>x.id===c.id);change(e=>({...e,pool:e.pool.filter(x=>x.id!==c.id)}));if(clip?.id===c.id)setCurrent((clips[k+1]||clips[k-1])?.id||'');setNotice('Clip removed. Undo brings it back.');};
 /** True when the key did something here, so the dashboard must not also act on it (its arrows and numbers switch tools). */
 const keys=useRef<(e:KeyboardEvent)=>boolean>(()=>false);keys.current=e=>{
  if(!visible||phase!=='edit'||panel)return false;const t=e.composedPath()[0] as HTMLElement,range=(t as HTMLInputElement).type==='range';if(/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)&&!range)return false;
  const k=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey;if(mod&&k==='z')e.shiftKey?redo():undo();else if(mod&&k==='y')redo();else if(mod||e.altKey)return false;
  else if(k===' '&&(t.tagName!=='BUTTON'||!!t.closest('.cs-text,.cs-clips')))preview.current?.toggle();else if(k==='j')go(1);else if(k==='k')go(-1);else if(k==='a'&&clip)approve(clip);else if(k==='arrowleft'&&!range)preview.current?.step(e.shiftKey?-1:-1/30);else if(k==='arrowright'&&!range)preview.current?.step(e.shiftKey?1:1/30);else return false;
  e.preventDefault();return true;};
 useEffect(()=>{const inside=(e:KeyboardEvent)=>{keys.current(e);e.stopPropagation();},page=(e:KeyboardEvent)=>{if(e.target===document.body&&keys.current(e))e.stopImmediatePropagation();};host.addEventListener('keydown',inside);addEventListener('keydown',page,true);return()=>{host.removeEventListener('keydown',inside);removeEventListener('keydown',page,true);};},[]);
 const tick=useRef(-1),onTick=useCallback((t:number)=>{timeline.current?.tick(t);let lo=0,hi=words.length-1;while(lo<=hi){const m=(lo+hi)>>1;if(words[m].s<=t+.03)lo=m+1;else hi=m-1;}if(hi!==tick.current){tick.current=hi;setActive(hi);}},[words]);
 const scene=useMemo(()=>clip&&info?{clip,look,words,srcW:info.width,srcH:info.height}:null,[clip,look,words,info]);
 const sentence=(side:'start'|'end',d:1|-1)=>{if(!clip)return;const S=toSentences(words);if(side==='start'){const k=S.findIndex((s:any)=>s.e>clip.start+.15),t=S[k+d];if(t&&t.s<clip.end-2)setClip(clip.id,{start:pad(words,t.s,t.e).start},'s'+performance.now());}else{let k=S.length-1;while(k>0&&S[k].s>=clip.end-.15)k--;const t=S[k+d];if(t&&t.e>clip.start+2)setClip(clip.id,{end:pad(words,t.s,t.e).end},'e'+performance.now());}};
 const stages:[Work['stage'],string][]=[['audio','Reading the sound'],['words',subs?'Using your transcript':'Writing down every word'],['moments','Choosing the best moments']],stageAt=stages.findIndex(s=>s[0]===work.stage);
 const seg=clip?segments(words,clip,look.tight) as [number,number][]:[],length=keptLength(seg),doneJobs=jobs.filter(j=>j.state==='done').length;

 return <div className="cs-root" ref={root}>
  <input ref={again} type="file" accept="video/*,.mkv" hidden onChange={e=>{const f=e.target.files?.[0];if(f)open(f);e.target.value='';}} onInput={undefined}/>
  {typeof VideoEncoder==='undefined'&&<div className="cs-banner"><TriangleAlert size={16}/>This browser can find and edit moments but cannot save videos. Use Chrome or Edge on a computer.</div>}
  {phase==='start'&&<Start {...{file,url,info,setup:{...setup,engine},setSetup,team,busy,error,recent}} subs={subs?.name||''} onFile={open} onSubs={addSubs} onWords={(name,words)=>{setError('');setSubs({name,words});}} onPlace={p=>{dash().setPlace(p);setTeam(dash().team());}} onClear={()=>{setFile(null);setUrl('');setInfo(null);setSubs(null);setError('');}} onRun={run} onOpen={openRecent} onDelete={id=>{deleteProject(id).then(listProjects).then(setRecent);}}/>}
  {phase==='work'&&<div className="cs-work"><div className="cs-work-card"><h2>Finding your best moments</h2><p className="cs-work-file">{info?.name} · {clock(info?.duration||0)}</p><ol>{stages.map(([k,t],i)=><li key={k} className={i<stageAt?'done':i===stageAt?'now':''}><span>{i<stageAt?<Check size={15}/>:i===stageAt?<LoaderCircle size={15} className="spin"/>:i+1}</span><div><strong>{t}</strong>{i===stageAt&&<><div className={'cs-bar'+(work.p<0?' wait':'')} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={work.p<0?undefined:Math.round(work.p*100)}><i style={{width:work.p<0?undefined:Math.max(2,work.p*100)+'%'}}/></div><small aria-live="polite">{work.note||(work.p<0?'Working':Math.round(work.p*100)+'%')}</small></>}</div></li>)}</ol>{engine!=='team'&&!subs&&<div className="cs-heard" aria-hidden="true">{work.text?<p>{work.text}</p>:<p className="quiet">What is said will appear here.</p>}</div>}<button type="button" className="cs-secondary" onClick={()=>{abort.current?.abort();setPhase('start');}}>Stop</button></div></div>}
  {phase==='edit'&&<div className="cs-editor">
   <div className="cs-top"><button type="button" className="cs-ghost" onClick={leave}><ArrowLeft size={17}/><span>New video</span></button><div className="cs-topfile"><strong title={info?.name}>{info?.name}</strong></div>
    <div className="cs-best"><span>Best moments</span><Count label="Moments to show" max={Math.max(1,Math.min(MAX_MOMENTS,picks))} value={Math.min(count,Math.max(1,picks))} onChange={setCount}/></div>
    <div className="cs-len">{repick&&<LoaderCircle size={16} className="spin"/>}<Pick label="Clip length" value={setup.length} onChange={v=>{if(!repick&&v!==setup.length)changeLength(v);}} options={Object.entries(LENGTHS).map(([k,v])=>[k as Length,(v as any).label])}/></div>
    <div className="cs-undo"><button type="button" className="cs-icon" aria-label="Undo" title="Undo (Ctrl Z)" disabled={!past.current.length} onClick={undo}><Undo2 size={18}/></button><button type="button" className="cs-icon" aria-label="Redo" title="Redo (Ctrl Shift Z)" disabled={!future.current.length} onClick={redo}><Redo2 size={18}/></button></div>
    <button type="button" className="cs-primary" onClick={()=>setPanel(true)}>{running?<LoaderCircle size={17} className="spin"/>:<Download size={17}/>}{running?`Exporting ${doneJobs+1} of ${jobs.length}`:approved.length?`Export ${approved.length} clip${approved.length>1?'s':''}`:'Export'}</button></div>
   <aside className="cs-clips" aria-label="Moments"><div className="cs-clips-head">{find===null?<><strong>{clips.length} moment{clips.length===1?'':'s'}</strong><button type="button" className="cs-link" onClick={()=>setFind('')}><Plus size={15}/>Add your own</button></>:<div className="cs-find"><Search size={15}/><input autoFocus value={find} placeholder="Search what was said" aria-label="Search what was said" onChange={e=>setFind(e.target.value)} onKeyDown={e=>{if(e.key==='Escape')setFind(null);}}/><button type="button" className="cs-icon" aria-label="Close search" onClick={()=>setFind(null)}><X size={16}/></button></div>}</div>
    {find!==null?<div className="cs-hits">{hits.map((s:any)=><button type="button" key={s.i} onClick={()=>addOwn(s.s+.01)}><time>{clock(s.s)}</time><span>{look.script==='roman'?romanize(s.text):s.text}</span></button>)}{!hits.length&&<p className="cs-note">{(find||'').trim().length<2?'Type a word that was said, then pick the sentence your clip should start with.':'Nobody says that in this video.'}</p>}</div>:
    <ul>{clips.map((c,i)=><li key={c.id} id={'cs-'+c.id} className={(c.id===clip?.id?'on ':'')+(c.approved?'ok':'')}><button type="button" className="cs-clip" aria-current={c.id===clip?.id} onClick={()=>setCurrent(c.id)}><span className="cs-thumb">{thumbs[c.id]&&<img src={thumbs[c.id]} alt=""/>}<b>{clock(keptLength(segments(words,c,look.tight)))}</b></span><span className="cs-meta"><strong>{c.title||'Untitled'}</strong><small>{clock(c.start)}{c.source!=='manual'&&<> · <em title="How strong this moment looks, out of 99">{c.score}</em></>}</small><span>{c.reasons[0]}</span></span></button><button type="button" className="cs-approve" aria-pressed={c.approved} aria-label={(c.approved?'Remove approval from ':'Approve ')+c.title} onClick={()=>approve(c)}><Check size={16}/></button></li>)}</ul>}
   </aside>
   {clip&&scene?<><section className="cs-stage"><Preview ref={preview} url={url} scene={scene} onTick={onTick} onFrame={(f,k)=>setFrame(f,k)} onLook={setLook}/>
     <div className="cs-trim"><div className="cs-trim-row"><div><button type="button" onClick={()=>sentence('start',-1)} aria-label="Start one sentence earlier">−</button><span>Start <b>{clock(clip.start,true)}</b></span><button type="button" onClick={()=>sentence('start',1)} aria-label="Start one sentence later">+</button></div><strong className={length>90?'long':''}>{length.toFixed(1)}s</strong><div><button type="button" onClick={()=>sentence('end',-1)} aria-label="End one sentence earlier">−</button><span>End <b>{clock(clip.end,true)}</b></span><button type="button" onClick={()=>sentence('end',1)} aria-label="End one sentence later">+</button></div></div>
      <Timeline ref={timeline} clip={clip} words={words} peaks={peaks} duration={info!.duration} tight={look.tight} onSeek={t=>preview.current?.seek(t)} onTrim={(s,e,side)=>{setClip(clip.id,{start:s,end:e},'trim-'+side);preview.current?.pause();preview.current?.seek(side==='start'?s:Math.max(s,e-.05));}}/></div>
     <div className="cs-actions"><button type="button" className={'cs-approve-big '+(clip.approved?'on':'')} aria-pressed={clip.approved} onClick={()=>approve(clip)}><CheckCircle2 size={18}/>{clip.approved?'Approved':'Approve'}</button><button type="button" className="cs-secondary" disabled={running} onClick={()=>exportAll([clip])}><Download size={16}/>Save this one</button><button type="button" className="cs-icon" aria-label="Remove clip" title="Remove clip" onClick={()=>remove(clip)}><Trash2 size={17}/></button></div></section>
    <Inspector onSpell={ai&&hindiIn(clip).length?fixSpelling:null} frame={frameAt(clip,at()) as Clip['frame']} shot={clip.frame.layout==='fill'&&(clip.shots?.length||0)>1?[shotIndex(clip.shots,at())+1,clip.shots!.length]:null} onFrame={setFrame} clip={clip} words={words} look={look} ai={ai} active={active} onClip={(x,k)=>setClip(clip.id,x,k)} onLook={setLook} onSeek={t=>preview.current?.seek(t)} onPost={writePost} onSpeaker={async()=>{const f=await findSpeaker(file!,clip,info!.width,info!.height);if(!f)throw Error('No face was found in this clip.');setClip(clip.id,{framed:true,manual:false,frame:f,shots:undefined},'speaker'+performance.now());}} onFrameAll={()=>{const frame={...frameAt(clip,at())} as Clip['frame'];delete (frame as any).t;change(e=>({...e,pool:e.pool.map(c=>({...c,framed:true,manual:true,shots:undefined,frame}))}));setNotice('Every clip now uses this framing.');}}/></>:<div className="cs-none"><p>No clips left. Undo, raise the number of best moments, or add your own.</p></div>}
  </div>}
  {panel&&<dialog className="cs-sheet" aria-label="Export clips" ref={d=>{if(d&&!d.open)d.showModal();}} onCancel={e=>{e.preventDefault();setPanel(false);}} onClick={e=>{if(e.target===e.currentTarget)setPanel(false);}}><section><header><h2>{jobs.length?(running?`Exporting ${Math.min(jobs.length,doneJobs+1)} of ${jobs.length}`:`${doneJobs} clip${doneJobs===1?'':'s'} saved`):'Export clips'}</h2><button type="button" autoFocus className="cs-icon" aria-label="Close" onClick={()=>setPanel(false)}><X size={19}/></button></header>
   {jobs.length?<><ul>{jobs.map(j=><li key={j.id} className={j.state}><span>{j.state==='done'?<Check size={15}/>:j.state==='failed'?<TriangleAlert size={15}/>:j.state==='working'?<LoaderCircle size={15} className="spin"/>:null}</span><div><strong>{j.name}</strong>{j.state==='working'&&<div className="cs-bar"><i style={{width:j.p*100+'%'}}/></div>}{j.error&&<small>{j.error}</small>}</div><em>{j.state==='working'?Math.round(j.p*100)+'%':j.state==='waiting'?'Waiting':''}</em></li>)}</ul><footer>{running?<><p>You can close this and keep editing. Leave the tab open.</p><button type="button" className="cs-secondary" onClick={()=>exporting.current?.abort()}>Stop</button></>:<button type="button" className="cs-primary" onClick={()=>{setJobs([]);setPanel(false);}}>Done</button>}</footer></>:
   <><p className="cs-export-sum">{approved.length?<><strong>{approved.length} approved</strong> of {clips.length} clips. Each is a 1080×1920 MP4, ready for Reels.</>:<>You have not approved any clips yet. You can export all {clips.length}, or go back and approve the ones you like.</>}</p><div className="cs-field"><div className="cs-label"><span>Quality</span></div><Pick label="Quality" value={quality} onChange={setQuality} options={[['best','Best'],['small','Smaller files']]}/></div><p className="cs-note">{(window as any).showDirectoryPicker?'You will choose one folder for everything.':'Your browser may ask to allow several downloads.'} Titles, hooks and captions are saved next to the videos as posts.csv.</p><footer><button type="button" className="cs-primary" disabled={!clips.length} onClick={()=>exportAll(approved.length?approved:clips)}><FolderDown size={17}/>Export {approved.length||'all '+clips.length} clip{(approved.length||clips.length)===1?'':'s'}</button></footer></>}
  </section></dialog>}
 </div>;
}
