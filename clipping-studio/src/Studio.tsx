import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {ArrowLeft,Check,CheckCircle2,Download,FolderDown,LoaderCircle,Plus,Redo2,Search,Trash2,Undo2,X,TriangleAlert} from 'lucide-react';
import {dash,type Got,type Live,type Run,type Team} from './bridge';
import {buildMoments,chooseWithAI,findWithAI,inspect,readAudio,transcribe,Stopped,type Ask,type Moment} from './engine';
import {exportClip} from './exporter';
import {dress,findShots,findSpeaker,people,type Somebody} from './framing';
import {others,readPerson,savePerson} from './people';
import {MAX_MOMENTS,LENGTHS,autoCuts,cleanUp,clipWords,clock,csv,displayWord,frameAt,hasHindi,hookFrom,keptLength,linkKey,pad,parseSubtitles,romanize,safeName,segments,suggestCount,shotIndex,titleFrom,toSentences} from './logic.mjs';
import {clearDrafts,deleteProject,listProjects,projectId,readDraft,sameName,saveDraft,saveProject} from './store';
import {bringVideo,dropLink,linkLabel,linksIn,playsHevc,tidyLinks} from './links';
import {defaultLook,newFrame,PEAK_RATE,type Clip,type Info,type Length,type Look,type Project,type Setup,type Word} from './types';
import Start,{Count,Pick,type Link} from './Start';
import {nextN,type Begin,type Desk,type Status} from './App';
import {lineBusy,turn} from './turns';
import Preview,{type PreviewApi} from './Preview';
import Timeline,{type TimelineApi} from './Timeline';
import Inspector from './Inspector';

const speakerLine=(l:Look)=>[l.name.trim(),l.role.trim()].filter(Boolean).join(', ');
const cap=(t:string)=>t.charAt(0).toUpperCase()+t.slice(1);
const uid=()=>Math.random().toString(36).slice(2,10);
const firstSetup=():Setup=>{try{const s=JSON.parse(localStorage.getItem('clipping-studio:setup')||'');if(s.count&&LENGTHS[s.length as Length])return s;}catch{}return {count:10,length:'medium',language:'hinglish',engine:'team'};};
const kept=(k:string)=>{try{return JSON.parse(localStorage.getItem(k)||'{}');}catch{return {};}};
const firstLook=():Look=>({...defaultLook(),...kept('clipping-studio:look'),tight:true,...kept('clipping-studio:look2')});
/** p is 0 to 1, or below 0 when there is no way to tell how far along it is. */
type Work={stage:'audio'|'words'|'moments';p:number;note:string;text:string};
type Job={id:string;name:string;state:'waiting'|'working'|'done'|'failed';p:number;error?:string};
type Edit={pool:Clip[];look:Look};

/** Runs whose clips were opened or put away: they leave the start screen. */
const taken=():string[]=>{const t=kept('clipping-studio:taken');return Array.isArray(t)?t:[];};
const take=(id:string)=>{try{localStorage.setItem('clipping-studio:taken',JSON.stringify([...taken().filter(x=>x!==id),id].slice(-40)));}catch{/* shown again next time */}};
/** Links sent together: if the page is refreshed while they are fetched, each still gets its own workspace and starts by itself. */
const batch=():string[]=>{const t=kept('clipping-studio:batch');return Array.isArray(t)?t:[];};
const setBatch=(l:string[])=>{try{localStorage.setItem('clipping-studio:batch',JSON.stringify(l.slice(-30)));}catch{/* they open by hand after a refresh */}};
const runName=(l:string)=>linkLabel(l).slice(0,66);
const setNotice=(t:string)=>{if(t)dash().toast(t);};

type Props={host:HTMLElement;on:boolean;begin?:Begin;desks?:Desk[];spawn?:(b:Begin,show:boolean)=>boolean;onShow?:(key:string)=>void;onShut?:(key:string)=>void;onStatus?:(s:Status)=>void;onHome?:()=>void;onClose?:()=>void;stopper?:(f:(()=>void)|null)=>void};
/** One video from start to export. Without `begin` it is also the start screen. */
export default function Studio({host,on:visible,begin,desks=[],spawn,onShow,onShut,onStatus,onHome,onClose,stopper}:Props){
 const [team,setTeam]=useState<Team>(()=>dash().team());
 const [phase,setPhase]=useState<'start'|'work'|'edit'>('start'),[file,setFile]=useState<File|null>(null),[url,setUrl]=useState(''),[info,setInfo]=useState<Info|null>(null),[setup,setSetup]=useState<Setup>(firstSetup),[busy,setBusy]=useState(false),[error,setError]=useState(''),[recent,setRecent]=useState<Project[]>([]),[subs,setSubs]=useState<{name:string;words:Word[]}|null>(null);
 const [work,setWork]=useState<Work>({stage:'audio',p:0,note:'',text:''}),[words,setWords]=useState<Word[]>([]),[peaks,setPeaks]=useState<Uint8Array>(new Uint8Array()),[edit,setEdit]=useState<Edit>({pool:[],look:defaultLook()}),[count,setCount]=useState(10),[current,setCurrent]=useState(''),[thumbs,setThumbs]=useState<Record<string,string>>({}),[active,setActive]=useState(-1);
 const [find,setFind]=useState<string|null>(null),[panel,setPanel]=useState(false),[jobs,setJobs]=useState<Job[]>([]),[quality,setQuality]=useState<'best'|'small'>('best'),[repick,setRepick]=useState(false);
 const abort=useRef<AbortController|null>(null),exporting=useRef<AbortController|null>(null),handle=useRef<FileSystemFileHandle|undefined>(undefined),preview=useRef<PreviewApi>(null),timeline=useRef<TimelineApi>(null),past=useRef<Edit[]>([]),future=useRef<Edit[]>([]),lastKey=useRef({key:'',at:0}),reopen=useRef<Project|null>(null),again=useRef<HTMLInputElement>(null),root=useRef<HTMLDivElement>(null);
 const [who,setWho]=useState(readPerson),[faces,setFaces]=useState<Somebody[]|null>(null),[asking,setAsking]=useState(false),[mine,setMine]=useState<number[]>([]),[redraw,setRedraw]=useState(0),asked=useRef('');
 const [live,setLive]=useState<Live>({lines:[],heard:null}),feed=useRef<HTMLDivElement>(null);
 const [runs,setRuns]=useState<Run[]>([]),wanted=useRef<Run|null>(null),stored=useRef<Uint8Array|undefined>(undefined);
 const {pool,look}=edit;
 // Until someone picks who does the work, use the AI when it is ready and this browser when it is not.
 const engine:Setup['engine']=setup.chosen?setup.engine:team.ok?'team':'fast',ai=team.ok;
 useEffect(()=>{if(begin){wanted.current=begin.resume||null;reopen.current=begin.saved||null;open(begin.file,begin.handle);return;}clearDrafts();tidyLinks();},[]);
 useEffect(()=>{if(!visible)return;if(!begin)listProjects().then(setRecent);setWho(readPerson());},[visible]);
 useEffect(()=>{if(!visible)return;const look=()=>setTeam(old=>{const t=dash().team();return JSON.stringify(t)===JSON.stringify(old)?old:t;});look();const t=setInterval(look,2500);return()=>clearInterval(t);},[visible]);
 useEffect(()=>{if(visible)dash().phase(phase);},[phase,visible]);
 // Runs that are going or finished, newest per video. Looked at every 2 seconds, so progress is live and survives a refresh.
 const hadRun=useRef<Record<string,boolean>>({}),deskList=useRef(desks),opening=useRef(new Set<string>());deskList.current=desks;
 useEffect(()=>{if(phase==='work'||begin)return;const look=()=>{const off=taken(),seen=new Set<string>(),list=dash().runs().filter(r=>!off.includes(r.id)&&!deskList.current.some(d=>d.begin.from===r.id||r.kind==='find'&&sameName(r.name,d.begin.file.name))&&!seen.has(r.name)&&!!seen.add(r.name));for(const r of list){if(r.done&&hadRun.current[r.id]===false)dash().toast(`${r.kind==='get'?'Your video is ready':'Your clips are ready'}: ${r.name}`);hadRun.current[r.id]=r.done;if(r.kind==='get'&&r.done&&batch().includes(r.name)&&!opening.current.has(r.id)){opening.current.add(r.id);openGot(r,true);}}setRuns(old=>JSON.stringify(old)===JSON.stringify(list)?old:list);};look();const t=setInterval(look,2000);return()=>clearInterval(t);},[phase]);
 useEffect(()=>{if(phase!=='work'||!info)return;const look=()=>{if(begin?.from&&dash().runs().some(r=>r.kind==='find'&&sameName(r.name,info.name)))settled();setLive(old=>{const l=dash().live(info.name);return JSON.stringify(l)===JSON.stringify(old)?old:l;});};look();const t=setInterval(look,1000);return()=>{clearInterval(t);setLive({lines:[],heard:null});};},[phase,info]);
 useEffect(()=>{const f=feed.current;if(f)f.scrollTop=f.scrollHeight;},[live.lines.length,live.lines.at(-1)]);
 // ---- videos from links: each has a card until it is opened
 const [links,setLinks_]=useState<Link[]>([]),linkList=useRef<Link[]>([]),setLinks=(fn:(l:Link[])=>Link[])=>{linkList.current=fn(linkList.current);setLinks_(linkList.current);},linkStops=useRef<Record<string,AbortController>>({}),idle=useRef(true);idle.current=phase==='start'&&!file&&!busy;
 const setLink=(key:string,x:Partial<Link>)=>setLinks(l=>l.map(y=>y.key===key?{...y,...x}:y)),dropCard=(key:string)=>{linkStops.current[key]?.abort();delete linkStops.current[key];setLinks(l=>l.filter(y=>y.key!==key));};
 async function bring(key:string,got:Got,show:boolean){
  opening.current.add(got.id);
  if(got.choices?.length){setLink(key,{state:'choose',choices:got.choices,total:got.total,note:''});take(got.id);return;}
  if(!got.video){throw Error('Nothing came back for that link. Try again.');}
  setLink(key,{run:got.id,state:'going',name:got.video.name,note:'Bringing the video in',p:0});
  const a=linkStops.current[key]||=new AbortController(),v=await bringVideo(got,p=>setLink(key,{p,note:`Bringing the video in · ${Math.round(p*100)}%`}),a.signal);
  if(a.signal.aborted)return;const me=linkList.current.find(l=>l.key===key);
  if(me?.batch){dropCard(key);if(!spawn!({file:v.file,handle:v.handle,auto:true,link:me.link,n:me.n,from:got.id,label:runName(me.link||me.name)},false)){take(got.id);setBatch(batch().filter(x=>x!==runName(me.link||me.name)));}return;}
  take(got.id);if(show&&idle.current){dropCard(key);await open(v.file,v.handle);}else{setLink(key,{state:'ready',note:'',p:1,got:v});dash().toast(`Your video is ready: ${got.video.name}`);}
 }
 async function fetchLink(link:string,show:boolean,many=false){
  const key=uid(),a=new AbortController();linkStops.current[key]=a;setLinks(l=>[...l.filter(x=>!(x.link===link&&x.state==='failed')),{key,link,name:linkLabel(link),state:'going',note:'Starting',p:-1,n:nextN(),batch:many}]);
  try{const got=await dash().getVideo(link,{signal:a.signal,hevc:await playsHevc(),onNote:t=>{const m=t.match(/(\d+)%/);setLink(key,{note:t,p:m?+m[1]/100:-1});}});await bring(key,got,show);}
  catch(e){for(const r of dash().runs())if(r.failed&&r.kind==='get'&&r.name===runName(link))take(r.id);if(!a.signal.aborted)setLink(key,{run:undefined,state:'failed',note:(e as Error).message,fix:(e as any).fix});}
 }
 function addLinks(text:string){
  const found=linksIn(text);if(!found.length){setError('That isn’t a web link. Copy the whole link, starting with https://');return false;}setError('');
  const have=new Set([...linkList.current.filter(x=>x.state!=='failed'&&x.link).map(x=>linkKey(x.link)),...deskList.current.filter(d=>d.begin.link).map(d=>linkKey(d.begin.link!))]),list=found.filter(l=>{const k=linkKey(l);return !have.has(k)&&!!have.add(k);}),extra=text.trim().split(/[\s,]+/).filter(x=>/\w\.\w.*\//.test(x)).length-list.length;
  if(extra>0)setNotice(list.length?`${extra} repeated link${extra>1?'s':''} skipped: every video is added once.`:'That video is already here.');
  const go=list.slice(0,10),many=go.length>1||several()||linkList.current.some(x=>x.state==='going');
  if(go.length&&many){setLinks(l=>l.map(x=>x.state==='going'?{...x,batch:true}:x));setBatch([...batch(),...[...linkList.current.filter(x=>x.state==='going'&&x.link).map(x=>x.link),...go].map(runName)]);}
  go.forEach(l=>fetchLink(l,!many,many));if(list.length>10)setNotice('The first 10 videos are on their way. Add the others when these are done.');return true;
 }
 async function openLink(l:Link){if(l.got){const g=l.got,own=several();dropCard(l.key);if(own){spawn!({...g,link:l.link,n:l.n},true);return;}await open(g.file,g.handle);}}
 async function openGot(r:Run,many=false){const key=r.id;linkStops.current[key]=new AbortController();setLinks(l=>[...l,{key,link:'',name:r.name,state:'going',note:'Bringing the video in',p:-1,n:nextN(),batch:many}]);try{await bring(key,await dash().got(r.id),true);}catch(e){setLink(key,{state:'failed',note:(e as Error).message});}}
 /** With several videos on the go, each one that is opened gets its own workspace. */
 const several=()=>!begin&&(deskList.current.length>0||linkList.current.some(l=>l.batch));
 const settled=()=>{if(!begin?.from)return;take(begin.from);setBatch(batch().filter(x=>x!==begin.label));};
 const fetching=links.some(l=>l.state==='going');
 async function openRun(r:Run){
  if(r.kind==='get'){await openGot(r);return;}
  wanted.current=r;const d=await readDraft(r.name),h=d?.handle as any,own=several()||runs.length>1;
  if(h)try{if(await h.queryPermission({mode:'read'})==='granted'||await h.requestPermission({mode:'read'})==='granted'){const f=await h.getFile();if(own){wanted.current=null;spawn!({file:f,handle:h,resume:r},true);}else await open(f,h);return;}}catch{/* moved or renamed: ask for it below */}
  setNotice(`Choose “${r.name}” once more. The run is safe; the studio only needs the video to show and cut it.`);again.current?.click();
 }
 useEffect(()=>{try{localStorage.setItem('clipping-studio:setup',JSON.stringify(setup));}catch{}},[setup]);
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url);},[url]);
 useEffect(()=>{if(!visible)preview.current?.pause();},[visible]);
 const running=jobs.some(j=>j.state==='working'||j.state==='waiting');
 useEffect(()=>{if(!(phase==='work'&&(engine!=='team'||work.stage==='audio'||/^Sending|^Loading|^$/.test(work.note)||team.on==='local'))&&!running&&!fetching)return;const stop=(e:BeforeUnloadEvent)=>{e.preventDefault();};addEventListener('beforeunload',stop);return()=>removeEventListener('beforeunload',stop);},[phase,running,engine,work.stage,work.note,team.on,fetching]);

 // ---- editing with undo; quick repeats of the same change are one step
 const change=useCallback((fn:(e:Edit)=>Edit,key='')=>{setEdit(old=>{const next=fn(old),now=performance.now();if(next===old)return old;if(!key||lastKey.current.key!==key||now-lastKey.current.at>900){past.current=[...past.current.slice(-79),old];future.current=[];}lastKey.current={key,at:now};return next;});},[]);
 const undo=()=>setEdit(old=>{const p=past.current.pop();if(!p)return old;future.current.push(old);lastKey.current.key='';return p;}),redo=()=>setEdit(old=>{const n=future.current.pop();if(!n)return old;past.current.push(old);lastKey.current.key='';return n;});
 const setClip=useCallback((id:string,x:Partial<Clip>,key='')=>change(e=>({...e,pool:e.pool.map(c=>c.id===id?{...c,...x,touched:true}:c)}),key&&id+key),[change]);
 const setLook=useCallback((x:Partial<Look>,key='')=>change(e=>{const look={...e.look,...x};try{const {hookY,y,...keep}=look;localStorage.setItem('clipping-studio:look2',JSON.stringify({...keep,hookY,y,script:undefined}));}catch{}return {...e,look};},'look'+key),[change]);

 // The list shows the best N, plus anything the person has worked on.
 const clips=useMemo(()=>{let n=0;return pool.filter(c=>c.source==='manual'||c.approved||c.touched||n<count?(c.source!=='manual'&&n++,true):false);},[pool,count]);
 const picks=pool.filter(c=>c.source!=='manual').length,clip=clips.find(c=>c.id===current)||clips[0],approved=clips.filter(c=>c.approved);
 useEffect(()=>{if(phase!=='edit'||!file||!info||!visible)return;const missing=clips.filter(c=>!thumbs[c.id]);if(!missing.length)return;const a=new AbortController(),t=setTimeout(()=>dress(file,missing,info.width,info.height,(id,u,frame)=>{setThumbs(x=>({...x,[id]:u}));setEdit(e=>({...e,pool:e.pool.map(c=>c.id===id&&!c.framed?{...c,framed:true,frame:frame||c.frame}:c)}));},a.signal),150);return()=>{clearTimeout(t);a.abort();};},[clips.map(c=>c.id).join(),phase,file,redraw,visible]);
 // The first time, ask which face is the main speaker. The answer is kept for every later video.
 const lookFor=async(show:boolean)=>{if(!file)return;if(show){setFaces(null);setAsking(true);}const a=new AbortController();const list=await people(file,clips,a.signal).catch(()=>[] as Somebody[]);setFaces(list);setMine([]);if(list.length)setAsking(true);else if(show){setAsking(false);dash().toast('No clear face was found in these clips.',true);}};
 useEffect(()=>{if(phase!=='edit'||!visible||who.face||!file||asked.current===projectId(file)||!clips.length||clips.some(c=>!thumbs[c.id]))return;asked.current=projectId(file);lookFor(false);},[phase,file,who.face,Object.keys(thumbs).length,visible]);
 const choose=(list:Somebody[])=>{if(!list.length)return;others.length=0;others.push(...(faces||[]).filter(p=>!list.includes(p)).flatMap(p=>p.faces));setWho(savePerson({face:list.flatMap(p=>p.faces).slice(0,24),photo:list[0].photo,name:look.name||who.name,role:look.role||who.role}));setAsking(false);setEdit(e=>({...e,pool:e.pool.map(c=>c.manual?c:{...c,framed:false,shots:undefined})}));setThumbs({});setRedraw(n=>n+1);setNotice(`Every clip is now framed on ${who.name}. You won’t be asked again.`);};
 useEffect(()=>{if(phase!=='edit'||!info||!file)return;const t=setTimeout(async()=>{const ok=await saveProject({id:projectId(file),info,setup:{...setup,count},words,peaks,pool,look,updated:Date.now(),handle:handle.current,poster:thumbs[pool[0]?.id]});if(!ok)setNotice('Your edits could not be saved in this browser. Export before you close the page.');},700);return()=>clearTimeout(t);},[edit,phase,words,count,thumbs]);

 // ---- opening
 async function open(f:File,h?:FileSystemFileHandle){if(several()){spawn!({file:f,handle:h,resume:wanted.current,saved:reopen.current},true);wanted.current=null;reopen.current=null;return;}setError('');setBusy(true);try{const i=await inspect(f);const saved=reopen.current||(begin?await listProjects():recent).find(p=>p.id===projectId(f));reopen.current=null;handle.current=h;setFile(f);setUrl(URL.createObjectURL(f));setInfo(i);const w=wanted.current;wanted.current=null;const match=w&&sameName(w.name,f.name)?w:dash().runs().find(r=>sameName(r.name,f.name)&&r.done&&!taken().includes(r.id)&&!(saved&&saved.updated>r.at));stored.current=(await readDraft(f.name).then(d=>d?.id==='draft|'+projectId(f)?d:undefined))?.peaks;if(match){setSubs(null);run(match.id,f,i);}else if(saved&&saved.id===projectId(f)){restore(saved);settled();}else{if(w)setNotice(`That is a different video. The run is for “${w.name}”.`);if(saved)setNotice('That is a different video, so it was opened as a new project.');setSubs(begin?.subs||null);if(!localStorage.getItem('clipping-studio:count'))setSetup(s=>({...s,count:Math.min(10,suggestCount(i.duration))}));if(begin?.auto)run(undefined,f,i,begin.subs||null);}}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 function restore(p:Project){past.current=[];future.current=[];setWords(p.words);setPeaks(p.peaks);setSetup(s=>({...p.setup,engine:s.engine,chosen:s.chosen}));setCount(p.setup.count);setThumbs({});const old=p.look.clean===undefined,rules=old?autoCuts(p.words):[];setEdit({pool:old?p.pool.map(c=>{const auto=cleanUp(p.words,c,rules);return {...c,auto,cuts:[...new Set([...c.cuts,...auto])],...(c.manual?{}:{framed:false,shots:undefined})};}):p.pool,look:{...defaultLook(),...p.look,...(old?{tight:true}:{})}});setCurrent(p.pool[0]?.id||'');setPhase('edit');}
 async function openRecent(p:Project){const h=p.handle as any;if(h){try{if(await h.queryPermission({mode:'read'})==='granted'||await h.requestPermission({mode:'read'})==='granted'){reopen.current=p;await open(await h.getFile(),h);return;}}catch{/* moved or renamed: ask for it below */}}reopen.current=p;setNotice(`Choose “${p.info.name}” again to continue. The video itself is never stored.`);again.current?.click();}
 async function addSubs(f:File|null){if(!f){setSubs(null);return;}const w=parseSubtitles(await f.text().catch(()=>''));if(!w.length){setError('No timed lines were found in that transcript. Use an .srt or .vtt file.');return;}setError('');setSubs({name:f.name,words:w});}
 function leave(){if(running&&!confirm('Stop exporting and close this video?'))return;if(begin){settled();abort.current?.abort();exporting.current?.abort();onClose!();return;}abort.current?.abort();exporting.current?.abort();setJobs([]);setPanel(false);setPhase('start');setFile(null);setUrl('');setInfo(null);setSubs(null);setPeaks(new Uint8Array());setWords([]);setEdit({pool:[],look:firstLook()});listProjects().then(setRecent);}

 // ---- finding moments
 const asClips=(list:Moment[],ws:Word[],roman:boolean,clean=true):Clip[]=>{const rules=autoCuts(ws);return list.map(m=>{const at=pad(ws,m.start,m.end),auto=cleanUp(ws,at,rules,m.cut);return {id:uid(),...at,auto,score:m.score,reasons:m.reasons,title:cap(roman?romanize(m.title):m.title),hook:cap(roman?romanize(m.hook):m.hook),source:m.source,approved:false,touched:false,cuts:clean?auto:[],edits:{},frame:newFrame(),caption:m.caption||'',tags:m.tags||'',hooks:m.hooks?.length?m.hooks:undefined};});};
 const setClean=(clean:boolean)=>change(e=>({look:{...e.look,clean},pool:e.pool.map(c=>{const auto=new Set(c.auto||[]);return {...c,cuts:clean?[...new Set([...c.cuts,...auto])].sort((a,b)=>a-b):c.cuts.filter(i=>!auto.has(i))};})}));
 async function run(resume?:string,file_:File|null=file,info_:Info|null=info,subs_=subs){
  const file=file_,info=info_,subs=subs_;if(!file||!info)return;
  if(several()){spawn!({file,handle:handle.current,auto:true,subs},true);setFile(null);setUrl('');setInfo(null);setSubs(null);return;}
  let free=()=>{};const a=new AbortController();abort.current=a;setError('');setWork({stage:'audio',p:0,note:'',text:''});setPhase('work');
  const progress=(stage:Work['stage'],p:number,note='',fresh?:Word[])=>setWork(w=>({stage,p,note:note||(stage===w.stage&&fresh?w.note:''),text:fresh?.length?(w.text+' '+fresh.map(x=>x.w).join(' ')).slice(-420):w.text}));
  // Work done in this browser goes on the Runs page too; AI jobs put themselves there.
  if(resume)setSubs(null);let ended=engine==='team'||resume?null:dash().log('Find moments · '+info.name,()=>{a.abort();setPhase('start');});const end=(...x:Parameters<NonNullable<typeof ended>>)=>{ended?.(...x);ended=null;};
  try{
   if(!info.hasAudio)throw Error('This video has no sound, so there is nothing to find moments in.');
   const look=firstLook(),ask:Ask={signal:a.signal,title:'Find moments · '+info.name,cta:look.cta,brand:look.handle,speaker:speakerLine(look),note:(step,text)=>{const m=text.match(/listened to ([\d:]+) of ([\d:]+)/),sec=(t:string)=>t.split(':').reduce((n,x)=>n*60+ +x,0),sent=text.match(/(\d+)%/),lines=text.match(/checked (\d+) of (\d+) lines/);progress(subs||step>=2?'moments':'words',m?sec(m[1])/sec(m[2]):sent?+sent[1]/100:lines?+lines[1]/+lines[2]:-1,text);}};
   if(!resume||!stored.current?.length){if(lineBusy())progress('audio',-1,'Waiting for the video before it');free=await turn(a.signal);}
   const sound=resume&&stored.current?.length?{pcm:new Int16Array(),peaks:stored.current}:await readAudio(file,info.duration,progress,a.signal);if(!resume&&engine==='team')await saveDraft({id:'draft|'+projectId(file),draft:true,name:info.name,handle:handle.current,peaks:sound.peaks,updated:Date.now()});
   if(engine==='team'||resume)free();
   let ws:Word[],picks:any[]=[],note='';
   if(subs&&!resume){ws=subs.words.filter(w=>w.s<info.duration);if(engine==='team'&&ws.length>=12)picks=await chooseWithAI(ws,setup,ask);}
   else if(engine==='team'||resume){progress('words',-1,resume?'Picking up the run':'Sending the sound');({words:ws,picks,note}=await findWithAI(sound.pcm,info.duration,setup,ask,resume));}
   else ws=await transcribe(sound.pcm,{...setup,engine},progress,a.signal);
   if(a.signal.aborted)throw new Stopped();
   if(ws.length<12)throw Error('Almost no speech was found. Check that the video has clear talking and that the spoken language is right.');
   progress('moments',1);const list=buildMoments(ws,sound.peaks,setup,picks);
   if(!list.length)throw Error('No moment of that length was found. Try a shorter clip length.');
   const roman=setup.language!=='hindi'&&hasHindi(ws),p=asClips(list,ws,roman,look.clean);try{localStorage.setItem('clipping-studio:count',String(setup.count));}catch{}
   past.current=[];future.current=[];setWords(ws);setPeaks(sound.peaks);setThumbs({});setCount(setup.count);setEdit({pool:p,look:{...look,script:roman?'roman':'original'}});setCurrent(p[0].id);setPhase('edit');settled();if(!shown.current)dash().toast(`Your clips are ready: ${info.name}`);if(resume)take(resume);else for(const r of dash().runs())if(r.done&&sameName(r.name,info.name))take(r.id);end('done','',Math.min(p.length,setup.count));
   if(note)dash().toast(note,true);else if(p.length<setup.count&&shown.current)setNotice(`This video has ${p.length} separate moments of that length, so that is what you get.`);
  }catch(e){const stopped=e instanceof Stopped||a.signal.aborted;end(stopped?'cancelled':'error',stopped?'Stopped by you':(e as Error).message);if(abort.current===a){setPhase('start');if(!stopped)setError((e as Error).message);}}finally{free();}
 }
 async function changeLength(length:Length){
  const a=new AbortController();abort.current=a;setRepick(true);setSetup(s=>({...s,length}));
  try{const next={...setup,length,count},picks=engine==='team'&&ai?await chooseWithAI(words,next,{signal:a.signal,title:'New picks · '+(info?.name||''),cta:look.cta,brand:look.handle,speaker:speakerLine(look),note:()=>{}}):[],list=buildMoments(words,peaks,next,picks);if(a.signal.aborted)return;const kept=pool.filter(c=>c.approved||c.touched||c.source==='manual'),fresh=asClips(list,words,look.script==='roman',look.clean).filter(m=>!kept.some(k=>Math.min(k.end,m.end)-Math.max(k.start,m.start)>.5*(m.end-m.start)));change(e=>({...e,pool:[...kept,...fresh]}));if(kept.length)setNotice(`New picks are in. ${kept.length} clip${kept.length>1?'s':''} you already worked on stayed.`);else if(fresh[0])setCurrent(fresh[0].id);}
  catch(e){if(!a.signal.aborted)dash().toast((e as Error).message,true);}finally{setRepick(false);}
 }
 function addOwn(at:number){const S=toSentences(words),k=Math.max(0,S.findIndex((s:any)=>s.e>at)),max=LENGTHS[setup.length].max;let b=k;while(S[b+1]&&S[b+1].e-S[k].s<=max)b++;if(!S[k])return;const c:Clip={...asClips([{start:S[k].s,end:S[b].e,score:0,reasons:['Added by you'],title:titleFrom(S[k].text),hook:hookFrom(S[k].text),source:'auto'}],words,look.script==='roman',look.clean)[0],source:'manual',touched:true};change(e=>({...e,pool:[c,...e.pool]}));setCurrent(c.id);setFind(null);}
 const hits=useMemo(()=>{const q=(find||'').trim().toLowerCase();if(q.length<2)return [];return toSentences(words).filter((s:any)=>s.text.toLowerCase().includes(q)||romanize(s.text).toLowerCase().includes(q)).slice(0,30);},[find,words]);

 // ---- AI wording for one clip
 // Framing changes apply to the camera shot on screen, or to the whole clip when there is only one.
 const at=()=>preview.current?.now()??clip?.start??0;
 const setFrame=(f:Partial<Clip['frame']>,k:string)=>{if(!clip)return;if(clip.frame.layout==='fill'&&clip.shots?.length&&!f.layout){const i=shotIndex(clip.shots,at());setClip(clip.id,{manual:true,shots:clip.shots.map((s,n)=>n===i?{...s,...f}:s)},k+i);}else setClip(clip.id,{framed:true,manual:true,frame:{...clip.frame,...f}},k);};
 const shotsFor=async(c:Clip,signal:AbortSignal)=>{if(!file||!info||c.manual||c.shots||c.frame.layout!=='fill')return c;const shots=await findShots(file,c,info.width,info.height,signal).catch(()=>null);if(!shots||signal.aborted)return c;setEdit(e=>({...e,pool:e.pool.map(x=>x.id===c.id&&!x.manual?{...x,shots}:x)}));if(shots.length>1){setThumbs(({[c.id]:_,...rest})=>rest);setRedraw(n=>n+1);}return {...c,shots};};
 const nextShots=clips.find(c=>c.id===clip?.id&&c.framed&&!c.manual&&!c.shots&&c.frame.layout==='fill')||clips.find(c=>c.framed&&!c.manual&&!c.shots&&c.frame.layout==='fill');
 useEffect(()=>{if(phase!=='edit'||!nextShots||running||clips.some(c=>!thumbs[c.id]))return;const a=new AbortController(),t=setTimeout(()=>shotsFor(nextShots,a.signal),250);return()=>{clearTimeout(t);a.abort();};},[nextShots?.id,phase,running,Object.keys(thumbs).length]);
 const clipText=(c:Clip)=>clipWords(words,c.start,c.end).filter((i:number)=>!c.cuts.includes(i)).map((i:number)=>displayWord(words,c,i,look.script)).join(' ');
 const askFor=(c:Clip,what:string)=>({title:what+' · '+(c.title||'clip'),signal:new AbortController().signal,onNote:()=>{}});
 async function writePost(){if(!clip)return;const d=await dash().job('post',{text:clipText(clip),language:setup.language,cta:look.cta,brand:look.handle,speaker:speakerLine(look)},askFor(clip,'Write the post'));setClip(clip.id,{caption:d.caption,tags:d.tags,hooks:d.hooks},'post'+performance.now());setNotice('Caption written. Three hook ideas are waiting in the Text tab.');}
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
  for(let i=0;i<list.length;i++){let c=list[i];if(a.signal.aborted)break;let free=()=>{};try{free=await turn(a.signal);put(c.id,{state:'working'});c=await shotsFor(c,a.signal);const b=await exportClip(file,{clip:c,look,words,srcW:info.width,srcH:info.height},quality,p=>put(c.id,{p}),a.signal);await save(b,names[i]);ok.push(i);put(c.id,{state:'done',p:1});}catch(e){if(a.signal.aborted)break;put(c.id,{state:'failed',error:(e as Error).message});}finally{free();}}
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
 const at01=live.heard&&work.stage==='words'?live.heard.p:work.p,shown=useRef(visible);shown.current=visible;
 const leaving=useRef(leave);leaving.current=leave;useEffect(()=>{stopper?.(()=>leaving.current());return()=>stopper?.(null);},[]);
 const said=live.heard&&work.stage==='words'?`Listened to ${live.heard.at} of ${live.heard.total}${live.heard.left?' · '+live.heard.left:''}`:work.note||(work.stage==='audio'?'Reading the sound':'Working');
 useEffect(()=>{if(begin)onStatus?.({name:info?.name||begin.file.name,url,duration:info?.duration||0,phase,p:phase==='work'?at01:-1,note:phase==='work'?said:'',clips:clips.length,approved:approved.length,error,busy});},[info,url,phase,at01,said,clips.length,approved.length,error,busy]);
 const stages:[Work['stage'],string][]=[['audio','Reading the sound'],['words',subs?'Using your transcript':'Writing down every word'],['moments','Choosing the best moments']],stageAt=stages.findIndex(s=>s[0]===work.stage);
 const seg=clip?segments(words,clip,look.tight) as [number,number][]:[],length=keptLength(seg),doneJobs=jobs.filter(j=>j.state==='done').length;

 return <div className="cs-root" ref={root}>
  <input ref={again} type="file" accept="video/*,.mkv" hidden onChange={e=>{const f=e.target.files?.[0];if(f)open(f);e.target.value='';}} onInput={undefined}/>
  {typeof VideoEncoder==='undefined'&&<div className="cs-banner"><TriangleAlert size={16}/>This browser can find and edit moments but cannot save videos. Use Chrome or Edge on a computer.</div>}
  {phase==='start'&&<Start {...{file,url,info,setup:{...setup,engine},setSetup,team,busy,error,recent,runs:runs.filter(r=>!links.some(l=>l.key===r.id||l.run===r.id)),links}} desk={!!begin} desks={desks} onShow={onShow} onShut={onShut} onLinks={addLinks} onLinkOpen={openLink} onLinkDrop={dropCard} onLinkRetry={l=>{dropCard(l.key);if(l.link)fetchLink(l.link,!l.batch,l.batch);}} onRunOpen={openRun} onRunHide={r=>{take(r.id);setRuns(x=>x.filter(y=>y.id!==r.id));}} subs={subs?.name||''} onFile={open} onSubs={addSubs} onWords={(name,words)=>{setError('');setSubs({name,words});}} onPlace={p=>{dash().setPlace(p);setTeam(dash().team());}} onClear={()=>{if(begin){leave();return;}setFile(null);setUrl('');setInfo(null);setSubs(null);setError('');}} onRun={()=>run()} onResume={id=>run(id)} onOpen={openRecent} onDelete={id=>{dropLink(recent.find(p=>p.id===id)?.handle);deleteProject(id).then(listProjects).then(setRecent);}}/>}
  {phase==='work'&&<div className="cs-work"><div className="cs-work-card"><h2>Finding your best moments</h2><p className="cs-work-file">{info?.name} · {clock(info?.duration||0)}</p><ol>{stages.map(([k,t],i)=><li key={k} className={i<stageAt?'done':i===stageAt?'now':''}><span>{i<stageAt?<Check size={15}/>:i===stageAt?<LoaderCircle size={15} className="spin"/>:i+1}</span><div><strong>{t}</strong>{i===stageAt&&<>{live.heard&&k==='words'&&<div className="cs-listened"><b>{live.heard.at}</b><span>of {live.heard.total} listened</span><em>{Math.round(live.heard.p*100)}%</em></div>}<div className={'cs-bar'+(at01<0?' wait':'')} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={at01<0?undefined:Math.round(at01*100)}><i style={{width:at01<0?undefined:Math.max(2,at01*100)+'%'}}/></div><small aria-live="polite">{live.heard&&k==='words'?(live.heard.left?`Listening: ${live.heard.left}. Then the AI picks the moments.`:'Listening'):work.note||(work.p<0?'Working':Math.round(work.p*100)+'%')}</small></>}</div></li>)}</ol>{live.lines.length>0&&<div className="cs-feed" ref={feed} role="log" aria-label="Live from the run" aria-live="off" tabIndex={0}>{live.lines.map((l,i)=><p key={i+l}>{l}</p>)}</div>}{engine!=='team'&&!subs&&!live.lines.length&&<div className="cs-heard" aria-hidden="true">{work.text?<p>{work.text}</p>:<p className="quiet">What is said will appear here.</p>}</div>}<button type="button" className="cs-secondary" onClick={()=>{abort.current?.abort();setPhase('start');}}>Stop</button></div></div>}
  {phase==='edit'&&<div className="cs-editor">
   <div className="cs-top"><button type="button" className="cs-ghost" onClick={begin?onHome:leave}><ArrowLeft size={17}/><span>{begin?'All videos':'New video'}</span></button><div className="cs-topfile"><strong title={info?.name}>{info?.name}</strong></div>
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
    <Inspector onClean={setClean} who={{...who,name:look.name||who.name}} onWho={()=>lookFor(true)} onSpell={ai&&hindiIn(clip).length?fixSpelling:null} frame={frameAt(clip,at()) as Clip['frame']} shot={clip.frame.layout==='fill'&&(clip.shots?.length||0)>1?[shotIndex(clip.shots,at())+1,clip.shots!.length]:null} onFrame={setFrame} clip={clip} words={words} look={look} ai={ai} active={active} onClip={(x,k)=>setClip(clip.id,x,k)} onLook={setLook} onSeek={t=>preview.current?.seek(t)} onPost={writePost} onSpeaker={async()=>{const f=await findSpeaker(file!,clip,info!.width,info!.height);if(!f)throw Error('No face was found in this clip.');setClip(clip.id,{framed:true,manual:false,frame:f,shots:undefined},'speaker'+performance.now());}} onFrameAll={()=>{const frame={...frameAt(clip,at())} as Clip['frame'];delete (frame as any).t;change(e=>({...e,pool:e.pool.map(c=>({...c,framed:true,manual:true,shots:undefined,frame}))}));setNotice('Every clip now uses this framing.');}}/></>:<div className="cs-none"><p>No clips left. Undo, raise the number of best moments, or add your own.</p></div>}
  </div>}
  {asking&&visible&&<dialog className="cs-ask" aria-label="Choose the main speaker" ref={d=>{if(d&&!d.open)d.showModal();}} onCancel={e=>{e.preventDefault();setAsking(false);}}><section><h2>Which one is {look.name||who.name}?</h2><p className="cs-note">Tap every picture of him. Every clip will be framed on him, and the studio recognises him in later videos, so you only do this once. This stays in your browser.</p>{faces?<div className="cs-faces">{faces.map((p,i)=><button type="button" key={i} aria-label={'Picture '+(i+1)} aria-pressed={mine.includes(i)} className={mine.includes(i)?'on':''} onClick={()=>setMine(m=>m.includes(i)?m.filter(x=>x!==i):[...m,i])}><img src={p.photo} alt=""/>{mine.includes(i)&&<b><Check size={15}/></b>}</button>)}</div>:<p className="cs-looking"><LoaderCircle size={18} className="spin"/>Looking for faces</p>}<div className="cs-row"><button type="button" className="cs-primary" disabled={!mine.length} onClick={()=>choose(mine.map(i=>faces![i]))}>That’s him</button><button type="button" className="cs-link" onClick={()=>setAsking(false)}>He is not in this video</button></div></section></dialog>}
  {panel&&visible&&<dialog className="cs-sheet" aria-label="Export clips" ref={d=>{if(d&&!d.open)d.showModal();}} onCancel={e=>{e.preventDefault();setPanel(false);}} onClick={e=>{if(e.target===e.currentTarget)setPanel(false);}}><section><header><h2>{jobs.length?(running?`Exporting ${Math.min(jobs.length,doneJobs+1)} of ${jobs.length}`:`${doneJobs} clip${doneJobs===1?'':'s'} saved`):'Export clips'}</h2><button type="button" autoFocus className="cs-icon" aria-label="Close" onClick={()=>setPanel(false)}><X size={19}/></button></header>
   {jobs.length?<><ul>{jobs.map(j=><li key={j.id} className={j.state}><span>{j.state==='done'?<Check size={15}/>:j.state==='failed'?<TriangleAlert size={15}/>:j.state==='working'?<LoaderCircle size={15} className="spin"/>:null}</span><div><strong>{j.name}</strong>{j.state==='working'&&<div className="cs-bar"><i style={{width:j.p*100+'%'}}/></div>}{j.error&&<small>{j.error}</small>}</div><em>{j.state==='working'?Math.round(j.p*100)+'%':j.state==='waiting'?'Waiting':''}</em></li>)}</ul><footer>{running?<><p>You can close this and keep editing. Leave the tab open.</p><button type="button" className="cs-secondary" onClick={()=>exporting.current?.abort()}>Stop</button></>:<button type="button" className="cs-primary" onClick={()=>{setJobs([]);setPanel(false);}}>Done</button>}</footer></>:
   <><p className="cs-export-sum">{approved.length?<><strong>{approved.length} approved</strong> of {clips.length} clips. Each is a 1080×1920 MP4, ready for Reels.</>:<>You have not approved any clips yet. You can export all {clips.length}, or go back and approve the ones you like.</>}</p><div className="cs-field"><div className="cs-label"><span>Quality</span></div><Pick label="Quality" value={quality} onChange={setQuality} options={[['best','Best'],['small','Smaller files']]}/></div><p className="cs-note">{(window as any).showDirectoryPicker?'You will choose one folder for everything.':'Your browser may ask to allow several downloads.'} Titles, hooks and captions are saved next to the videos as posts.csv.</p><footer><button type="button" className="cs-primary" disabled={!clips.length} onClick={()=>exportAll(approved.length?approved:clips)}><FolderDown size={17}/>Export {approved.length||'all '+clips.length} clip{(approved.length||clips.length)===1?'':'s'}</button></footer></>}
  </section></dialog>}
 </div>;
}
