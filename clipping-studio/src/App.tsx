import {useCallback,useEffect,useRef,useState} from 'react';
import {CircleAlert,LayoutGrid,LoaderCircle,X} from 'lucide-react';
import Studio from './Studio';
import {dash,type Run} from './bridge';
import type {Project,Word} from './types';
/** What a workspace starts from. auto: find the moments right away. from/label: the link run that brought the video, until its own run is safe. */
export type Begin={file:File;handle?:FileSystemFileHandle;auto?:boolean;resume?:Run|null;saved?:Project|null;subs?:{name:string;words:Word[]}|null;link?:string;n?:number;from?:string;label?:string};
export type Status={name:string;url:string;duration:number;phase:'start'|'work'|'edit';p:number;note:string;clips:number;approved:number;error:string;busy:boolean};
export type Desk={key:string;n:number;begin:Begin;s?:Status};
let count=0;
export const nextN=()=>++count;
/** The start screen, plus one workspace per video when there are several. Every workspace stays alive while another one is open. */
export default function App({host,onReady}:{host:HTMLElement;onReady:(show:(v:boolean)=>void)=>void}){
 const [visible,setVisible]=useState(true),[desks,setDesks]=useState<Desk[]>([]),[active,setActive]=useState(''),all=useRef<Desk[]>([]);
 const put=(fn:(d:Desk[])=>Desk[])=>{all.current=fn(all.current);setDesks(all.current);};
 useEffect(()=>onReady(setVisible),[]);
 const spawn=useCallback((begin:Begin,show:boolean)=>{
  const same=all.current.find(d=>d.begin.file.size===begin.file.size);   // the same bytes: another link, or another name, for a video that is already here
  if(same){if(show)setActive(same.key);else dash().toast(`“${begin.file.name}” is the same video as “${same.begin.file.name}”, so it is not added twice.`);return false;}
  const key='d'+nextN();put(l=>[...l,{key,n:begin.n||nextN(),begin}].sort((a,b)=>a.n-b.n));if(show)setActive(key);return true;
 },[]);
 const close=useCallback((key:string)=>{put(l=>l.filter(d=>d.key!==key));setActive(a=>a===key?'':a);},[]);
 const status=useCallback((key:string,s:Status)=>put(l=>l.map(d=>d.key===key?{...d,s}:d)),[]);
 const shut=(d:Desk)=>{if(d.s?.phase==='work'&&!confirm(`Stop finding moments in “${d.s.name}” and close it?`))return;stop.current[d.key]?.();};
 const stop=useRef<Record<string,()=>void>>({});
 return <div className={desks.length?'cs-many':''}>
  {desks.length>0&&<nav className="cs-videos" aria-label="Your videos"><button type="button" aria-current={!active} onClick={()=>setActive('')}><LayoutGrid size={16}/>All videos</button>{desks.map(d=><span key={d.key} className={active===d.key?'on':''}><button type="button" aria-current={active===d.key} title={d.begin.file.name} onClick={()=>setActive(d.key)}>{d.s?.error?<CircleAlert size={15}/>:d.s?.phase==='work'||d.s?.busy?<LoaderCircle size={15} className="spin"/>:<i className={d.s?.phase==='edit'?'ok':''}/>}<b>{d.begin.file.name.replace(/\.\w+$/,'')}</b>{d.s?.phase==='work'&&d.s.p>=0&&<em>{Math.round(d.s.p*100)}%</em>}</button><button type="button" className="x" aria-label={'Close '+d.begin.file.name} onClick={()=>shut(d)}><X size={14}/></button></span>)}</nav>}
  <div hidden={!!active}><Studio host={host} on={visible&&!active} desks={desks} spawn={spawn} onShow={setActive} onShut={k=>{const d=all.current.find(x=>x.key===k);if(d)shut(d);}}/></div>
  {desks.map(d=><div key={d.key} hidden={active!==d.key}><Studio host={host} on={visible&&active===d.key} begin={d.begin} onStatus={s=>status(d.key,s)} onHome={()=>setActive('')} onClose={()=>close(d.key)} stopper={f=>{if(f)stop.current[d.key]=f;else delete stop.current[d.key];}}/></div>)}
 </div>;
}
