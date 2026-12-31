import {forwardRef,useEffect,useImperativeHandle,useMemo,useRef,useState} from 'react';
import {Pause,Play,Repeat,Smartphone,Volume2,VolumeX} from 'lucide-react';
import {draw,hookPlace,prepare,loadFonts,W,H,type Scene} from './draw';
import {frameAt,segments,keptLength,toOutput,toSource,clock} from './logic.mjs';
import type {Frame,Look} from './types';
export type PreviewApi={toggle:()=>void;seek:(t:number)=>void;now:()=>number;step:(d:number)=>void;pause:()=>void};
const near=(a:number,b:number,d:number)=>Math.abs(a-b)<d;
export default forwardRef<PreviewApi,{url:string;scene:Scene;onFrame:(f:Partial<Frame>,key:string)=>void;onLook:(l:Partial<Look>,key:string)=>void;onTick:(t:number)=>void}>(function Preview({url,scene,onFrame,onLook,onTick},ref){
 const canvas=useRef<HTMLCanvasElement>(null),video=useRef<HTMLVideoElement>(null),bar=useRef<HTMLInputElement>(null),label=useRef<HTMLSpanElement>(null),[playing,setPlaying]=useState(false),[muted,setMuted]=useState(false),[loop,setLoop]=useState(true),[safe,setSafe]=useState(false),[grab,setGrab]=useState('');
 const ready=useMemo(()=>prepare(scene),[scene]),segs=useMemo(()=>segments(scene.words,scene.clip,scene.look.tight) as [number,number][],[scene]),total=keptLength(segs);
 const live=useRef({scene,ready,segs,total,loop,playing,dirty:true,want:-1,onTick});Object.assign(live.current,{scene,ready,segs,total,loop,playing,onTick});live.current.dirty=true;
 const seek=(t:number)=>{const v=video.current;if(!v)return;const l=live.current;l.want=t;v.currentTime=t;l.dirty=true;};
 const now=()=>live.current.want>=0?live.current.want:video.current?.currentTime??scene.clip.start;
 function toggle(){const v=video.current,l=live.current;if(!v||!l.segs.length)return;if(!v.paused){v.pause();return;}const t=now();if(t<l.segs[0][0]-0.05||t>=l.segs.at(-1)![1]-0.08)seek(l.segs[0][0]);v.play().catch(()=>{});}
 useImperativeHandle(ref,()=>({toggle,seek,now,pause:()=>video.current?.pause(),step:d=>{video.current?.pause();seek(Math.max(scene.clip.start,Math.min(scene.clip.end-0.02,now()+d)));}}));
 useEffect(()=>{loadFonts().then(()=>{live.current.dirty=true;});},[]);
 useEffect(()=>{video.current?.pause();seek(segs[0]?.[0]??scene.clip.start);},[scene.clip.id,url]);
 useEffect(()=>{let id=0;const c=canvas.current!.getContext('2d',{alpha:false})!;
  const loopFn=()=>{id=requestAnimationFrame(loopFn);const v=video.current,l=live.current;if(!v)return;
   let t=l.want>=0?l.want:v.currentTime;
   if(!v.paused&&l.want<0&&l.segs.length){const k=l.segs.findIndex(([,b])=>t<b-0.02);if(k<0){if(l.loop)seek(l.segs[0][0]);else{v.pause();seek(l.segs[0][0]);}return;}if(t<l.segs[k][0]-0.06){seek(l.segs[k][0]);return;}l.dirty=true;}
   if(!l.dirty||v.readyState<2)return;if(l.want<0||!v.seeking)l.dirty=false;
   const out=toOutput(l.segs,t),el=canvas.current!;c.setTransform(el.width/W,0,0,el.height/H,0,0);draw(c,v,l.scene,l.ready,t,out,l.total);l.onTick(t);
   if(bar.current&&!bar.current.matches(':focus')||!v.paused)if(bar.current){bar.current.value=String(l.total?out/l.total*1000:0);bar.current.style.setProperty('--p',`${l.total?out/l.total*100:0}%`);}
   if(label.current)label.current.textContent=`${clock(out)} / ${clock(l.total)}`;
  };loopFn();return()=>cancelAnimationFrame(id);},[]);
 // Drag the picture, the captions or the hook directly on the phone.
 const zone=(y:number)=>{const l=scene.look,out=toOutput(segs,now());if(l.style!=='off'&&near(y,l.y,0.055))return 'caption';if(l.hookOn&&scene.clip.hook&&(l.hookSecs===0||out<l.hookSecs)&&near(y,hookPlace(l,scene.clip.frame),0.07))return 'hook';return scene.clip.frame.layout==='split'&&y>.5?'bottom':'top';};
 const drag=useRef<any>(null),fingers=useRef(new Map<number,[number,number]>());
 const at=(e:React.PointerEvent)=>{const r=canvas.current!.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height];};
 const zoom=(k:number,bottom:boolean)=>{const f=frameAt(scene.clip,now()) as Frame,z=Math.max(f.layout==='fit'?.5:1,Math.min(4,(bottom?f.zoom2:f.zoom)*k));onFrame(bottom?{zoom2:z}:{zoom:z},'zoom');};
 function down(e:React.PointerEvent){const [x,y]=at(e);canvas.current!.setPointerCapture(e.pointerId);fingers.current.set(e.pointerId,[e.clientX,e.clientY]);const z=zone(y),f=frameAt(scene.clip,now()) as Frame;drag.current={x,y,z,f,look:{...scene.look,hookY:hookPlace(scene.look,scene.clip.frame)},moved:false};setGrab(z);}
 function move(e:React.PointerEvent){
  const [x,y]=at(e),d=drag.current;if(!d){setGrab(zone(y));return;}
  if(fingers.current.size===2){const old=[...fingers.current.values()];fingers.current.set(e.pointerId,[e.clientX,e.clientY]);const nw=[...fingers.current.values()],len=(p:[number,number][])=>Math.hypot(p[0][0]-p[1][0],p[0][1]-p[1][1]);if(len(old)>0)zoom(len(nw)/len(old),d.z==='bottom');d.moved=true;return;}
  if(!d.moved&&Math.hypot((x-d.x)*W,(y-d.y)*H)<8)return;d.moved=true;
  if(d.z==='caption'){onLook({y:Math.max(.08,Math.min(.92,d.look.y+y-d.y))},'cap-y');return;}
  if(d.z==='hook'){onLook({hookY:Math.max(.05,Math.min(.9,d.look.hookY+y-d.y))},'hook-y');return;}
  const f:Frame=d.f,bottom=d.z==='bottom',bw=W,bh=f.layout==='split'?H/2:H,k=(f.layout==='fit'?Math.min(bw/scene.srcW,bh/scene.srcH):Math.max(bw/scene.srcW,bh/scene.srcH))*(bottom?f.zoom2:f.zoom),sx=scene.srcW*k-bw,sy=scene.srcH*k-bh;
  const nx=sx>1?Math.max(0,Math.min(1,(bottom?f.x2:f.x)-(x-d.x)*W/sx)):.5,ny=sy>1?Math.max(0,Math.min(1,(bottom?f.y2:f.y)-(y-d.y)*H/sy)):.5;
  onFrame(bottom?{x2:nx,y2:ny}:{x:nx,y:ny},'pan');
 }
 function up(e:React.PointerEvent){fingers.current.delete(e.pointerId);const d=drag.current;if(fingers.current.size===0){drag.current=null;if(d&&!d.moved&&e.type==='pointerup')toggle();}}
 useEffect(()=>{const el=canvas.current!;const wheel=(e:WheelEvent)=>{if(!e.ctrlKey&&!e.altKey&&Math.abs(e.deltaY)<2)return;e.preventDefault();const r=el.getBoundingClientRect();zoom(Math.exp(-e.deltaY*0.0012),scene.clip.frame.layout==='split'&&(e.clientY-r.top)/r.height>.5);};el.addEventListener('wheel',wheel,{passive:false});return()=>el.removeEventListener('wheel',wheel);});
 const hint=grab==='caption'?'Drag to move the captions':grab==='hook'?'Drag to move the hook':'Drag to reframe, scroll to zoom';
 return <div className="cs-preview">
  <div className="cs-phone"><canvas ref={canvas} width={720} height={1280} aria-label="Clip preview. Drag to reframe." className={'z-'+(grab==='caption'||grab==='hook'?'text':'pic')} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onPointerLeave={()=>{if(!drag.current)setGrab('');}}/>
   {safe&&<div className="cs-safe" aria-hidden="true"><span>Covered by the account name</span><i/><b>Covered by caption and buttons</b></div>}
   {!playing&&<span className="cs-bigplay" aria-hidden="true"><Play size={26} fill="currentColor"/></span>}
   <video ref={video} src={url} muted={muted} playsInline preload="auto" onPlay={()=>setPlaying(true)} onPause={()=>setPlaying(false)} onSeeked={()=>{const l=live.current;if(video.current&&near(video.current.currentTime,l.want,.15))l.want=-1;l.dirty=true;}} onLoadedData={()=>{live.current.dirty=true;}}/>
  </div>
  <div className="cs-transport"><button type="button" className="cs-icon solid" aria-label={playing?'Pause':'Play'} title="Space" onClick={toggle}>{playing?<Pause size={18} fill="currentColor"/>:<Play size={18} fill="currentColor"/>}</button><input ref={bar} className="cs-range" type="range" min={0} max={1000} defaultValue={0} aria-label="Position in clip" onInput={e=>{const v=+(e.target as HTMLInputElement).value/1000;seek(toSource(segs,Math.min(total-.03,v*total)));}} onPointerUp={e=>(e.target as HTMLElement).blur()}/><span ref={label} className="cs-time">0:00</span>
   <button type="button" className="cs-icon" aria-label={muted?'Turn sound on':'Mute'} onClick={()=>setMuted(!muted)}>{muted?<VolumeX size={18}/>:<Volume2 size={18}/>}</button><button type="button" className={'cs-icon '+(loop?'on':'')} aria-label="Repeat the clip" aria-pressed={loop} title="Repeat" onClick={()=>setLoop(!loop)}><Repeat size={17}/></button><button type="button" className={'cs-icon '+(safe?'on':'')} aria-label="Show areas Instagram covers" aria-pressed={safe} title="Show areas Instagram covers" onClick={()=>setSafe(!safe)}><Smartphone size={18}/></button></div>
  <p className="cs-hint">{hint}</p>
 </div>;
});
