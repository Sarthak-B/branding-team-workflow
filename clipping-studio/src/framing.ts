// Finds the speaker's face in a few frames of each clip and frames the phone picture around it.
// Runs on this computer; only the face-finder itself is downloaded.
import {CanvasSink} from 'mediabunny';
import {openInput} from './engine';
import {crop,W,H} from './draw';
import {frameAt} from './logic.mjs';
import {chip,closest,others,person,print,SAME,SURE,type Box} from './people';
import type {Clip,Frame,Shot} from './types';
const LIB='https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.5.0',MODEL='https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite';
type Face={x:number;y:number;h:number;w:number;score:number;main?:boolean;sure?:boolean};
let finder:Promise<any>|null=null;
const load=()=>finder??=(async()=>{const m=await import(/* @vite-ignore */ LIB+'/vision_bundle.mjs'),files=await m.FilesetResolver.forVisionTasks(LIB+'/wasm');return m.FaceDetector.createFromOptions(files,{baseOptions:{modelAssetPath:MODEL},runningMode:'IMAGE',minDetectionConfidence:.55});})().catch(e=>{finder=null;throw e;});
const middle=(n:number[])=>[...n].sort((a,b)=>a-b)[n.length>>1];
/** Every face in the picture, biggest first. Small webcam windows are found by also looking at overlapping quarters. */
function faces(d:any,c:HTMLCanvasElement|OffscreenCanvas,thorough=false):Face[]{
 const w=c.width,h=c.height,part=new OffscreenCanvas(Math.round(w*.5),Math.round(h*.5)),p=part.getContext('2d')!,all:Face[]=[];
 const look=(img:any,ox:number,oy:number)=>{for(const f of d.detect(img).detections){const b=f.boundingBox;all.push({x:(b.originX+b.width/2+ox)/w,y:(b.originY+b.height/2+oy)/h,h:b.height/h,w:b.width/w,score:f.categories[0]?.score||0});}};
 look(c,0,0);if(!all.some(f=>f.h>=.16)||thorough)for(const oy of [0,.25,.5])for(const ox of [0,.25,.5]){p.drawImage(c as any,ox*w,oy*h,w*.5,h*.5,0,0,part.width,part.height);look(part,ox*w,oy*h);}
 all.sort((a,b)=>b.h-a.h);const keep:Face[]=[];for(const f of all)if(!keep.some(k=>Math.abs(k.x-f.x)<k.w*.6&&Math.abs(k.y-f.y)<k.h*.6))keep.push(f);return keep;
}
const box=(f:Face,c:any):Box=>({cx:f.x*c.width,cy:f.y*c.height,w:f.w*c.width,h:f.h*c.height});
/** The main speaker's face when he is in the picture, otherwise the biggest one. `near` is where he was a moment ago in the same shot. */
async function pickFace(d:any,c:any,near?:Face,search=true):Promise<Face|null>{
 let all=faces(d,c);const mine=person().face;if(!all.length)return null;if(!mine||!mine.length)return all[0];
 if(near){const f=all.find(x=>Math.abs(x.x-near.x)<.07&&Math.abs(x.y-near.y)<.12);if(f)return {...f,main:true,sure:true};}
 if(!search)return all[0];let best:Face|null=null,low=SAME;const test=async(list:Face[])=>{for(const f of list){if(f.h*c.height<26)continue;const far=await print(c,box(f,c)).then(x=>{const v=closest(mine,x);return others.length&&closest(others,x)<v+.04?9:v;}).catch(()=>9);if(far<low){low=far;best=f;}}};
 await test(all.slice(0,3));if(!best&&all[0].h<.3){const more=faces(d,c,true).filter(f=>!all.some(o=>Math.abs(o.x-f.x)<.05));await test(more.slice(0,3));all=[...all,...more];}
 return best?{...(best as Face),main:true,sure:low<SURE}:all[0];
}
/** One place for a run of faces: only his when he shows up in it. */
function settle(list:Face[]):Face{const seen=list.filter(f=>f.main),his=seen.length>1||seen.length===list.length||seen.some(f=>f.sure)&&list.length<4?seen:[],from=his.length?his:list,mx=middle(from.map(f=>f.x)),same=from.filter(f=>Math.abs(f.x-mx)<.14);return {x:middle(same.map(f=>f.x)),y:middle(same.map(f=>f.y)),h:middle(same.map(f=>f.h)),w:.1,score:1,main:his.length>0};}
export type Somebody={faces:number[][];photo:string;count:number};
/** The people seen in the best clips, most seen first, so the main speaker can be pointed out once. */
export async function people(file:File,clips:Clip[],signal:AbortSignal):Promise<Somebody[]>{
 const input=openInput(file),found:Somebody[]=[];
 try{
  const d=await load(),track=await input.getPrimaryVideoTrack();if(!track)return [];const sink=new CanvasSink(track,{width:Math.min(1280,track.displayWidth),poolSize:1});
  for(const c of clips.slice(0,8))for(const k of [.2,.55,.85]){
   const got=await sink.getCanvas(c.start+(c.end-c.start)*k);if(signal.aborted)return [];if(!got)continue;
   for(const f of faces(d,got.canvas).slice(0,4)){if(f.h<.07)continue;const b=box(f,got.canvas),face=await print(got.canvas,b),old=found.find(p=>closest(p.faces,face)<.38);if(old){old.count++;if(old.faces.length<5)old.faces.push(face);}else found.push({faces:[face],photo:chip(got.canvas,b,1.7,144).toDataURL('image/jpeg',.8),count:1});}
   await new Promise(r=>setTimeout(r));
  }
 }finally{input.dispose();}
 return found.sort((a,b)=>b.count-a.count).slice(0,12);
}
export function frameFor(face:Face,sw:number,sh:number,base:Frame,fillOnly=false):Frame{
 const f={...base},put=(bw:number,bh:number,zoom:number,at:number)=>{const [,,w,h]=crop(sw,sh,bw,bh,0,0,zoom),c=(v:number)=>Math.max(0,Math.min(1,v));return {zoom,x:sw-w>1?c((face.x*sw-w/2)/(sw-w)):.5,y:sh-h>1?c((face.y*sh-h*at)/(sh-h)):.5};};
 if(!fillOnly&&sw/sh>1.2&&(face.x>.72||face.x<.28)&&(face.h<.2||(face.h<.3&&(face.y<.26||face.y>.7)))){const [,,,h]=crop(sw,sh,W,H/2,0,0,1);return {...f,layout:'split',...put(W,H/2,Math.max(1,Math.min(4,h/(face.h*sh/.55))),.46),x2:.5,y2:.5,zoom2:1};}
 return {...f,layout:'fill',...put(W,H,Math.max(1,Math.min(1.7,.2/face.h)),.38)};
}
export async function findSpeaker(file:File,clip:Clip,sw:number,sh:number):Promise<Frame|null>{
 const input=openInput(file);try{const d=await load(),track=await input.getPrimaryVideoTrack();if(!track)return null;return await speaker(d,new CanvasSink(track,{width:Math.min(960,sw),poolSize:1}),clip,sw,sh);}finally{input.dispose();}
}
async function speaker(d:any,sink:CanvasSink,clip:Clip,sw:number,sh:number){
 const len=clip.end-clip.start,seen:Face[]=[];let near:Face|undefined;for(const k of [.04,.25,.5,.75,.95]){const c=await sink.getCanvas(clip.start+len*k);if(c){const f=await pickFace(d,c.canvas,near);if(f){seen.push(f);if(f.sure)near=f;}}await new Promise(r=>setTimeout(r));}
 if(!seen.length)return null;const f=settle(seen);return {...frameFor(f,sw,sh,clip.frame),main:!!f.main};
}
/** Podcasts and interviews switch cameras. Find each switch and frame every shot on its own speaker. */
export async function findShots(file:File,clip:Clip,sw:number,sh:number,signal:AbortSignal):Promise<Shot[]>{
 const input=openInput(file);
 try{
  const d=await load(),track=await input.getPrimaryVideoTrack();if(!track)return [];
  const sink=new CanvasSink(track,{width:Math.min(960,sw),poolSize:1}),tiny=new OffscreenCanvas(24,14),g=tiny.getContext('2d',{willReadFrequently:true})!;
  const print=(c:any)=>{g.drawImage(c,0,0,24,14);return g.getImageData(0,0,24,14).data;},far=(a:Uint8ClampedArray,b:Uint8ClampedArray)=>{let n=0;for(let i=0;i<a.length;i++)n+=Math.abs(a[i]-b[i]);return n/a.length*4/3;};
  const times:number[]=[];for(let t=clip.start+.05;t<clip.end;t+=.5)times.push(t);
  const groups:{from:number;faces:Face[]}[]=[{from:clip.start,faces:[]}];let k=0,last:Uint8ClampedArray|null=null,before=0;const jumps:[number,number,Uint8ClampedArray,number][]=[];
  for await(const c of sink.canvasesAtTimestamps(times)){
   if(signal.aborted)return [];const t=times[k++];if(!c)continue;const now=print(c.canvas);
   if(last&&far(last,now)>20){jumps.push([before,t,last,groups.length]);groups.push({from:t,faces:[]});}
   last=now;before=t;const seen=groups.at(-1)!.faces,near=seen.findLast(x=>x.sure),f=(near?k%2:k%3===1)||seen.length<2?await pickFace(d,c.canvas,near,seen.length<3):null;if(f)groups.at(-1)!.faces.push(f);await new Promise(r=>setTimeout(r));
  }
  for(const [a,b,look,i] of jumps){let lo=a,hi=b;for(let n=0;n<4;n++){const m=(lo+hi)/2,c=await sink.getCanvas(m);if(!c)break;far(look,print(c.canvas))>20?hi=m:lo=m;}groups[i].from=hi;}
  if(groups.length<2)return [];
  let prev:Frame|null=null;const out:Shot[]=[];
  for(const s of groups){const fs=s.faces;if(fs.length){const face=settle(fs),f=frameFor({...face,h:Math.max(face.h,.2)},sw,sh,clip.frame,true);prev=f;out.push({t:s.from,main:!!face.main,x:f.x,y:f.y,zoom:face.h<.2?Math.min(1.7,Math.max(1,f.zoom)):f.zoom});}else out.push({t:s.from,main:false,x:prev?.x??.5,y:prev?.y??.5,zoom:1});}
  return out;
 }finally{input.dispose();}
}
/** Frame each new clip, then take its small picture for the list. */
export async function dress(file:File,clips:Clip[],sw:number,sh:number,each:(id:string,thumb:string,frame?:Frame)=>void,signal:AbortSignal){
 const input=openInput(file);
 try{
  const track=await input.getPrimaryVideoTrack();if(!track)return;const sink=new CanvasSink(track,{width:Math.min(960,sw),poolSize:1}),small=document.createElement('canvas');small.width=108;small.height=192;const g=small.getContext('2d')!;
  let d:any=null;if(clips.some(c=>!c.framed)&&sw>sh*.6)d=await load().catch(()=>null);
  for(const c of clips){
   if(signal.aborted)return;const frame=d&&!c.framed?await speaker(d,sink,c,sw,sh).catch(()=>null):null,f=(frame||frameAt(c,c.start+.5)) as Frame,shot=await sink.getCanvas(c.start+.5);if(!shot||signal.aborted)continue;
   const s=shot.canvas,cw=s.width,ch=s.height;if(f.layout==='split'){g.drawImage(s as any,...crop(cw,ch,W,H/2,f.x,f.y,f.zoom),0,0,108,96);g.drawImage(s as any,...crop(cw,ch,W,H/2,f.x2,f.y2,f.zoom2),0,96,108,96);}else g.drawImage(s as any,...crop(cw,ch,W,H,f.x,f.y,Math.max(1,f.zoom)),0,0,108,192);
   each(c.id,small.toDataURL('image/jpeg',.72),frame||undefined);await new Promise(r=>setTimeout(r));
  }
 }catch{/* pictures are optional */}finally{input.dispose();}
}
