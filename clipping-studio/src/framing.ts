// Finds the speaker's face in a few frames of each clip and frames the phone picture around it.
// Runs on this computer; only the face-finder itself is downloaded.
import {CanvasSink} from 'mediabunny';
import {openInput} from './engine';
import {crop,W,H} from './draw';
import {frameAt} from './logic.mjs';
import type {Clip,Frame,Shot} from './types';
const LIB='https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.5.0',MODEL='https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite';
type Face={x:number;y:number;h:number;score:number};
let finder:Promise<any>|null=null;
const load=()=>finder??=(async()=>{const m=await import(/* @vite-ignore */ LIB+'/vision_bundle.mjs'),files=await m.FilesetResolver.forVisionTasks(LIB+'/wasm');return m.FaceDetector.createFromOptions(files,{baseOptions:{modelAssetPath:MODEL},runningMode:'IMAGE',minDetectionConfidence:.55});})().catch(e=>{finder=null;throw e;});
const middle=(n:number[])=>[...n].sort((a,b)=>a-b)[n.length>>1];
/** Biggest face in the picture. Small webcam windows are found by also looking at overlapping quarters. */
function biggest(d:any,c:HTMLCanvasElement|OffscreenCanvas):Face|null{
 const w=c.width,h=c.height,part=new OffscreenCanvas(Math.round(w*.5),Math.round(h*.5)),p=part.getContext('2d')!;let best:Face|null=null;
 const look=(img:any,ox:number,oy:number)=>{for(const f of d.detect(img).detections){const b=f.boundingBox,score=f.categories[0]?.score||0,face={x:(b.originX+b.width/2+ox)/w,y:(b.originY+b.height/2+oy)/h,h:b.height/h,score};if(!best||face.h>best.h)best=face;}};
 look(c,0,0);if(!best||(best as Face).h<.16)for(const oy of [0,.25,.5])for(const ox of [0,.25,.5]){p.drawImage(c as any,ox*w,oy*h,w*.5,h*.5,0,0,part.width,part.height);look(part,ox*w,oy*h);}
 return best;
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
 const len=clip.end-clip.start,seen:Face[]=[];for(const k of [.04,.25,.5,.75,.95]){const c=await sink.getCanvas(clip.start+len*k);if(c){const f=biggest(d,c.canvas);if(f)seen.push(f);}await new Promise(r=>setTimeout(r));}
 if(!seen.length)return null;const mx=middle(seen.map(f=>f.x)),same=seen.filter(f=>Math.abs(f.x-mx)<.14);
 return frameFor({x:middle(same.map(f=>f.x)),y:middle(same.map(f=>f.y)),h:middle(same.map(f=>f.h)),score:1},sw,sh,clip.frame);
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
   last=now;before=t;const f=k%2||groups.at(-1)!.faces.length<2?biggest(d,c.canvas):null;if(f)groups.at(-1)!.faces.push(f);await new Promise(r=>setTimeout(r));
  }
  for(const [a,b,look,i] of jumps){let lo=a,hi=b;for(let n=0;n<4;n++){const m=(lo+hi)/2,c=await sink.getCanvas(m);if(!c)break;far(look,print(c.canvas))>20?hi=m:lo=m;}groups[i].from=hi;}
  if(groups.length<2)return [];
  let prev:Frame|null=null;const out:Shot[]=[];
  for(const s of groups){const fs=s.faces;if(fs.length){const x=middle(fs.map(f=>f.x)),same=fs.filter(f=>Math.abs(f.x-x)<.14),face={x:middle(same.map(f=>f.x)),y:middle(same.map(f=>f.y)),h:middle(same.map(f=>f.h)),score:1};const f=frameFor({...face,h:Math.max(face.h,.2)},sw,sh,clip.frame,true);prev=f;out.push({t:s.from,x:f.x,y:f.y,zoom:face.h<.2?Math.min(1.7,Math.max(1,f.zoom)):f.zoom});}else out.push({t:s.from,x:prev?.x??.5,y:prev?.y??.5,zoom:1});}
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
