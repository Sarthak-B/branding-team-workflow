import {useEffect,useRef,useState,forwardRef,useImperativeHandle} from 'react';
import {clock,segments} from './logic.mjs';
import {PEAK_RATE,type Clip,type Word} from './types';
export type TimelineApi={tick:(t:number)=>void};
/** Sound map with draggable start and end. The view stays still while dragging, then centres again. */
export default forwardRef<TimelineApi,{clip:Clip;words:Word[];peaks:Uint8Array;duration:number;tight:boolean;onTrim:(start:number,end:number,side:'start'|'end')=>void;onSeek:(t:number)=>void}>(function Timeline({clip,words,peaks,duration,tight,onTrim,onSeek},ref){
 const box=useRef<HTMLDivElement>(null),canvas=useRef<HTMLCanvasElement>(null),head=useRef<HTMLDivElement>(null),[width,setWidth]=useState(600),[hold,setHold]=useState<[number,number]|null>(null);
 const len=clip.end-clip.start,margin=Math.max(6,len*.3),view:[number,number]=hold||[Math.max(0,clip.start-margin),Math.min(duration,clip.end+margin)],px=(t:number)=>(t-view[0])/(view[1]-view[0])*width,time=(x:number)=>view[0]+x/width*(view[1]-view[0]);
 const pxr=useRef(px);pxr.current=px;
 useImperativeHandle(ref,()=>({tick:t=>{if(head.current)head.current.style.transform=`translateX(${pxr.current(t)}px)`;}}));
 useEffect(()=>{const o=new ResizeObserver(([e])=>setWidth(Math.max(200,e.contentRect.width)));o.observe(box.current!);return()=>o.disconnect();},[]);
 useEffect(()=>{const el=canvas.current!,css=getComputedStyle(el),[on,off,gone]=['--wave-on','--wave-off','--wave-cut'].map(v=>css.getPropertyValue(v).trim()),d=Math.min(2,devicePixelRatio||1),h=64;el.width=width*d;el.height=h*d;const c=el.getContext('2d')!;c.scale(d,d);c.clearRect(0,0,width,h);
  const segs=segments(words,clip,tight) as [number,number][];let top=1;for(let i=Math.floor(view[0]*PEAK_RATE);i<view[1]*PEAK_RATE;i++)top=Math.max(top,peaks[i]||0);
  for(let x=0;x<width;x+=4){const a=time(x),b=time(x+4);let p=0;for(let i=Math.floor(a*PEAK_RATE);i<=b*PEAK_RATE;i++)p=Math.max(p,peaks[i]||0);const inside=a>=clip.start&&a<=clip.end,kept=segs.some(([s,e])=>a>=s&&a<e),y=Math.max(3,p/top*(h-14));c.fillStyle=inside?(kept?on:gone):off;c.beginPath();c.roundRect(x,(h-y)/2,2.6,y,1.3);c.fill();}
 });
 const snap=(t:number,side:'start'|'end')=>{let best=t,d=.2;for(const w of words){if(w.s>t+1)break;const p=side==='start'?w.s-.06:w.e+.12;if(Math.abs(p-t)<d){d=Math.abs(p-t);best=p;}}return best;};
 const limit=(t:number,side:'start'|'end')=>side==='start'?Math.max(0,Math.max(clip.end-180,Math.min(clip.end-2,t))):Math.min(duration,Math.min(clip.start+180,Math.max(clip.start+2,t)));
 const set=(t:number,side:'start'|'end')=>{t=limit(t,side);side==='start'?onTrim(t,clip.end,side):onTrim(clip.start,t,side);};
 const handle=(side:'start'|'end')=><button type="button" role="slider" aria-label={side==='start'?'Clip start':'Clip end'} aria-valuemin={0} aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(clip[side])} aria-valuetext={clock(clip[side],true)} className={'cs-handle '+side} style={{left:px(clip[side])}}
  onPointerDown={e=>{e.stopPropagation();e.currentTarget.setPointerCapture(e.pointerId);setHold(view);}} onPointerMove={e=>{if(!hold)return;const r=box.current!.getBoundingClientRect();set(snap(time(Math.max(0,Math.min(width,e.clientX-r.left))),side),side);}} onPointerUp={()=>setHold(null)} onPointerCancel={()=>setHold(null)}
  onKeyDown={e=>{const d=e.key==='ArrowLeft'?-1:e.key==='ArrowRight'?1:0;if(d){e.preventDefault();e.stopPropagation();set(clip[side]+d*(e.shiftKey?1:.1),side);}}}><i/></button>;
 return <div className="cs-timeline"><div ref={box} className="cs-wave" onPointerDown={e=>{const r=box.current!.getBoundingClientRect();onSeek(Math.max(clip.start,Math.min(clip.end-.05,time(e.clientX-r.left))));}}><canvas ref={canvas}/><div className="cs-zone" style={{left:px(clip.start),width:Math.max(0,px(clip.end)-px(clip.start))}}/><div ref={head} className="cs-head"/>{handle('start')}{handle('end')}</div></div>;
});
