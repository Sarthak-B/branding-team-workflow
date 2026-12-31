import * as MB from 'mediabunny';
import {openInput,Stopped} from './engine';
import {draw,prepare,loadFonts,W,H,type Scene} from './draw';
import {segments,keptLength,toSource} from './logic.mjs';
const RATE=48000,FPS=30;let aac:Promise<void>|null=null;
/** Chrome on Linux and some browsers cannot write AAC sound; load a small encoder only then. */
function needAac(){return aac??=(async()=>{(globalThis as any).Mediabunny=MB;await new Promise<void>((ok,no)=>{const s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/@mediabunny/aac-encoder@1.66.8/dist/bundles/mediabunny-aac-encoder.min.js';s.onload=()=>ok();s.onerror=()=>no(Error('load'));document.head.append(s);});(globalThis as any).MediabunnyAacEncoder.registerAacEncoder();})().catch(e=>{aac=null;throw e;});}

export async function exportClip(file:File,scene:Scene,quality:'best'|'small',progress:(p:number)=>void,signal:AbortSignal):Promise<Blob>{
 if(typeof VideoEncoder==='undefined')throw Error('This browser cannot make videos. Open the studio in Chrome or Edge on a computer.');
 await loadFonts();
 const input=openInput(file);let out:MB.Output<MB.Mp4OutputFormat,MB.BufferTarget>|null=null;
 try{
  const segs:[number,number][]=segments(scene.words,scene.clip,scene.look.tight) as [number,number][],total=keptLength(segs);if(total<0.5)throw Error('Everything in this clip is cut out. Restore some words first.');
  const video=await input.getPrimaryVideoTrack(),audio=await input.getPrimaryAudioTrack();if(!video)throw Error('The video track could not be read.');
  const bitrate=quality==='best'?9_000_000:4_000_000;
  const codec=await MB.getFirstEncodableVideoCodec(['avc','vp9'],{width:W,height:H,bitrate});if(!codec)throw Error('This device cannot make 1080p videos. Try Chrome or Edge on a computer.');
  if(audio&&!await MB.canEncodeAudio('aac',{numberOfChannels:2,sampleRate:RATE,bitrate:160000}))await needAac().catch(()=>{throw Error('The sound encoder could not load. Check your internet and try again.');});
  const canvas=new OffscreenCanvas(W,H),c=canvas.getContext('2d',{alpha:false})!;
  out=new MB.Output({format:new MB.Mp4OutputFormat({fastStart:'in-memory'}),target:new MB.BufferTarget()});
  const vs=new MB.CanvasSource(canvas,{codec,bitrate,keyFrameInterval:2});out.addVideoTrack(vs,{frameRate:FPS});
  const as=audio?new MB.AudioBufferSource({codec:'aac',bitrate:160000}):null;if(as)out.addAudioTrack(as);
  await out.start();
  const mix=async()=>{if(!audio||!as)return;for(const b of await sound(audio,segs,signal)){if(signal.aborted)throw new Stopped();await as.add(b);}as.close();};
  const picture=async()=>{
   const frames=Math.max(1,Math.round(total*FPS)),first=await video.getFirstTimestamp(),ready=prepare(scene);
   const times=function*(){for(let i=0;i<frames;i++)yield Math.max(first,toSource(segs,i/FPS));};
   let i=0,held:MB.VideoSample|null=null,last=0;
   try{for await(const sample of new MB.VideoSampleSink(video).samplesAtTimestamps(times())){
    if(signal.aborted){sample?.close();throw new Stopped();}
    if(sample){held?.close();held=sample;}
    const t=i/FPS;draw(c,held?held.toCanvasImageSource():null,scene,ready,toSource(segs,t),t,total);
    await vs.add(t,1/FPS);i++;
    if(performance.now()-last>90){last=performance.now();progress(i/frames);await new Promise(r=>setTimeout(r));}
   }}finally{held?.close();}
   vs.close();
  };
  await Promise.all([picture(),mix()]);await out.finalize();progress(1);
  return new Blob([out.target.buffer!],{type:'video/mp4'});
 }catch(e){if(out&&out.state!=='finalized')await out.cancel().catch(()=>{});throw e;}
 finally{input.dispose();}
}
/** Clip sound at 48 kHz stereo, with 8 ms fades at every join so cuts do not click. */
async function sound(track:MB.InputAudioTrack,segs:[number,number][],signal:AbortSignal){
 const total=Math.max(1,Math.round(keptLength(segs)*RATE)),L=new Float32Array(total),R=new Float32Array(total),sink=new MB.AudioBufferSink(track);let at=0;
 for(const [a,b] of segs){
  const start=Math.round(at*RATE),n=Math.min(total-start,Math.round((b-a)*RATE));
  for await(const {buffer,timestamp} of sink.buffers(Math.max(0,a-0.05),b+0.05)){
   if(signal.aborted)throw new Stopped();
   const l=buffer.getChannelData(0),r=buffer.numberOfChannels>1?buffer.getChannelData(1):l,sr=buffer.sampleRate;
   for(let i=Math.max(0,Math.ceil((timestamp-a)*RATE)),z=Math.min(n,Math.ceil((timestamp+buffer.duration-a)*RATE));i<z;i++){const p=(a+i/RATE-timestamp)*sr,j=Math.max(0,Math.min(l.length-1,Math.floor(p))),k=Math.min(l.length-1,j+1),f=Math.max(0,p-j);L[start+i]=l[j]*(1-f)+l[k]*f;R[start+i]=r[j]*(1-f)+r[k]*f;}
  }
  const fade=Math.min(384,n>>1);for(let i=0;i<fade;i++){const g=i/fade;L[start+i]*=g;R[start+i]*=g;L[start+n-1-i]*=g;R[start+n-1-i]*=g;}
  at+=b-a;
 }
 // Bring quiet recordings up to a normal Reel loudness, and round off the peaks so nothing crackles.
 const loud:number[]=[];for(let i=0;i+RATE/5<total;i+=RATE/5){let e=0;for(let j=i;j<i+RATE/5;j+=4)e+=L[j]*L[j]+R[j]*R[j];loud.push(Math.sqrt(e/(RATE/10)));}
 const talk=loud.sort((a,b)=>b-a).slice(0,Math.max(1,loud.length>>1)),level=Math.sqrt(talk.reduce((n,x)=>n+x*x,0)/Math.max(1,talk.length)),gain=level>.004?Math.min(4,Math.max(.6,.14/level)):1;
 const soft=(v:number)=>{v*=gain;const a=Math.abs(v);return a<.7?v:Math.sign(v)*(.7+.25*Math.tanh((a-.7)/.25));};for(let i=0;i<total;i++){L[i]=soft(L[i]);R[i]=soft(R[i]);}
 const out:AudioBuffer[]=[];for(let i=0;i<total;i+=RATE){const len=Math.min(RATE,total-i),b=new AudioBuffer({length:len,numberOfChannels:2,sampleRate:RATE});b.copyToChannel(L.subarray(i,i+len),0);b.copyToChannel(R.subarray(i,i+len),1);out.push(b);}
 return out;
}
