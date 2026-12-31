import {Input,BlobSource,ALL_FORMATS,AudioBufferSink,Output,WebMOutputFormat,Mp4OutputFormat,BufferTarget,AudioBufferSource,canEncodeAudio} from 'mediabunny';
import {dash} from './bridge';
import {dedupe,findMoments,fromTimes,toSentences,LENGTHS,MAX_MOMENTS} from './logic.mjs';
import {PEAK_RATE,type Info,type Setup,type Word} from './types';

export type Progress=(stage:'audio'|'words'|'moments',done:number,note?:string,words?:Word[])=>void;
export class Stopped extends Error{constructor(){super('Stopped');}}
const check=(s:AbortSignal)=>{if(s.aborted)throw new Stopped();};
export const openInput=(file:Blob)=>new Input({formats:ALL_FORMATS,source:new BlobSource(file)});

export async function inspect(file:File):Promise<Info>{
 const input=openInput(file);
 try{
  const video=await input.getPrimaryVideoTrack().catch(()=>null);
  if(!video)throw Error('This file has no video we can read. Use an MP4, MOV or WebM file.');
  if(!await video.canDecode())throw Error(`This browser cannot read this video’s format (${video.codec||'unknown'}). Save it as a normal MP4 (H.264) and try again.`);
  const audio=await input.getPrimaryAudioTrack();
  return {name:file.name,size:file.size,modified:file.lastModified,duration:await input.computeDuration(),width:video.displayWidth,height:video.displayHeight,hasAudio:!!audio};
 }catch(e){if((e as Error).message.startsWith('This'))throw e;throw Error('This file could not be opened as a video. Use an MP4, MOV or WebM file.');}
 finally{input.dispose();}
}

/** Reads the sound straight from the file: 16 kHz mono for speech, plus a small loudness map for the timeline. */
export async function readAudio(file:File,duration:number,progress:Progress,signal:AbortSignal){
 const input=openInput(file);
 try{
  const track=await input.getPrimaryAudioTrack();if(!track)throw Error('This video has no sound, so there is nothing to find moments in.');
  if(!await track.canDecode())throw Error(`This browser cannot read this video’s sound (${track.codec||'unknown'}). Save it as a normal MP4 and try again.`);
  const pcm=new Int16Array(Math.ceil((duration+1)*16000)),peaks=new Uint8Array(Math.ceil((duration+1)*PEAK_RATE));let last=0,end=0;
  for await(const {buffer,timestamp} of new AudioBufferSink(track).buffers()){
   check(signal);
   const n=buffer.length,chs=Math.min(2,buffer.numberOfChannels),a=buffer.getChannelData(0),b=chs>1?buffer.getChannelData(1):a,step=buffer.sampleRate/16000;
   const first=Math.max(0,Math.ceil(timestamp*16000)),stop=Math.min(pcm.length,Math.ceil((timestamp+n/buffer.sampleRate)*16000));
   for(let i=first;i<stop;i++){
    const from=(i/16000-timestamp)*buffer.sampleRate;let v=0,c=0;
    if(step<=1){const j=Math.max(0,Math.floor(from)),f=Math.max(0,from-j),k=Math.min(n-1,j+1);v=((a[j]+b[j])*(1-f)+(a[k]+b[k])*f)/2;c=1;}
    else for(let j=Math.max(0,Math.floor(from)),z=Math.min(n,Math.max(j+1,Math.floor(from+step)));j<z;j++){v+=(a[j]+b[j])/2;c++;}
    const s=c?v/c:0;pcm[i]=Math.max(-1,Math.min(1,s))*32767;const q=Math.min(255,Math.abs(s)*255),p=(i/16000*PEAK_RATE)|0;if(q>peaks[p])peaks[p]=q;
   }
   end=Math.max(end,stop);
   if(performance.now()-last>120){last=performance.now();progress('audio',Math.min(1,timestamp/duration));await new Promise(r=>setTimeout(r));}
  }
  return {pcm:pcm.subarray(0,end),peaks};
 }finally{input.dispose();}
}

/** Cut long audio at the quietest point near each limit, so words are not split. */
function parts(pcm:Int16Array,most:number,search:number){
 const out:[number,number][]=[],R=16000;let a=0;
 while(a<pcm.length){
  let b=Math.min(pcm.length,a+most*R);
  if(b<pcm.length){let low=Infinity,at=b;for(let i=b-search*R;i<b;i+=R/20){let sum=0;for(let j=i;j<i+R/5&&j<pcm.length;j+=8)sum+=Math.abs(pcm[j]);if(sum<=low){low=sum;at=i+R/10;}}b=Math.floor(at);}
  out.push([a,b]);a=b;
 }
 return out;
}
const loud=(pcm:Int16Array,a:number,b:number)=>{let n=0,c=0;for(let i=a;i<b;i+=16){n+=Math.abs(pcm[i]);c++;}return c?n/c:0;};
function wav(pcm:Int16Array){const h=new DataView(new ArrayBuffer(44)),t=(o:number,s:string)=>[...s].forEach((c,i)=>h.setUint8(o+i,c.charCodeAt(0)));t(0,'RIFF');h.setUint32(4,36+pcm.byteLength,true);t(8,'WAVEfmt ');h.setUint32(16,16,true);h.setUint16(20,1,true);h.setUint16(22,1,true);h.setUint32(24,16000,true);h.setUint32(28,32000,true);h.setUint16(32,2,true);h.setUint16(34,16,true);t(36,'data');h.setUint32(40,pcm.byteLength,true);return new Blob([h.buffer,pcm.slice().buffer]);}
/** Only the sound travels to the AI, as a small file (about 15 MB an hour). */
export async function soundFile(pcm:Int16Array,signal:AbortSignal):Promise<File>{
 const can=(c:'opus'|'aac')=>canEncodeAudio(c,{numberOfChannels:1,sampleRate:16000,bitrate:32000}).catch(()=>false),codec=await can('opus')?'opus':await can('aac')?'aac':null;
 if(!codec)return new File([wav(pcm)],'sound.wav',{type:'audio/wav'});
 const out=new Output({format:codec==='opus'?new WebMOutputFormat():new Mp4OutputFormat(),target:new BufferTarget()}),src=new AudioBufferSource({codec,bitrate:32000});out.addAudioTrack(src);await out.start();
 for(let i=0;i<pcm.length;i+=160000){check(signal);const cut=pcm.subarray(i,i+160000),buf=new AudioBuffer({length:cut.length,numberOfChannels:1,sampleRate:16000}),d=buf.getChannelData(0);for(let j=0;j<cut.length;j++)d[j]=cut[j]/32768;await src.add(buf);}
 await out.finalize();return codec==='opus'?new File([out.target.buffer!],'sound.webm',{type:'audio/webm'}):new File([out.target.buffer!],'sound.m4a',{type:'audio/mp4'});
}

const MODELS={fast:'onnx-community/whisper-base_timestamped',accurate:'onnx-community/whisper-small_timestamped'};
const WORKER=`import {pipeline,env} from 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.4.0';
env.allowLocalModels=false;let run;
async function load(model){
 const files={},progress_callback=p=>{if(p.status==='progress'&&p.total){files[p.file]=[p.loaded,p.total];const v=Object.values(files),t=v.reduce((a,x)=>a+x[1],0);if(t>5e6)postMessage({load:v.reduce((a,x)=>a+x[0],0)/t});}};
 const gpu=navigator.gpu&&await navigator.gpu.requestAdapter().catch(()=>null);
 const setups=gpu?[{device:'webgpu',dtype:{encoder_model:'fp32',decoder_model_merged:'q4'}},{device:'wasm',dtype:'q8'}]:[{device:'wasm',dtype:'q8'}];
 for(const s of setups){try{const r=await pipeline('automatic-speech-recognition',model,{...s,progress_callback});await r(new Float32Array(16000),{return_timestamps:'word',language:'en'});postMessage({ready:s.device});return r;}catch(e){if(s===setups.at(-1))throw e;}}
}
onmessage=async({data})=>{try{
 if(data.model){run=await load(data.model);return;}
 const o={return_timestamps:'word'};if(data.language)o.language=data.language;
 const r=await run(data.audio,o);postMessage({id:data.id,chunks:r.chunks||[]});
}catch(e){postMessage({id:data.id,error:String(e&&e.message||e)});}};`;
export async function transcribe(pcm:Int16Array,setup:Setup,progress:Progress,signal:AbortSignal):Promise<Word[]>{
 const url=URL.createObjectURL(new Blob([WORKER],{type:'text/javascript'})),worker=new Worker(url,{type:'module'}),words:Word[]=[];
 try{
  await new Promise<void>((ok,no)=>{signal.addEventListener('abort',()=>no(new Stopped()),{once:true});worker.onerror=()=>no(Error('The speech reader could not load. Check your internet connection and try again.'));worker.onmessage=({data})=>{if(data.load!==undefined)progress('words',0,`Downloading the speech reader, first time only: ${Math.round(data.load*100)}%`);else if(data.ready){progress('words',0,data.ready==='webgpu'?'Using your graphics card':'Using your processor, this can take a while');ok();}else if(data.error)no(Error('The speech reader could not start: '+data.error.slice(0,160)));};worker.postMessage({model:MODELS[setup.engine==='accurate'?'accurate':'fast']});});
  const list=parts(pcm,28,8),language=setup.language==='english'?'english':setup.language==='auto'?undefined:'hindi';let shown=0;const began=performance.now();
  for(let k=0;k<list.length;k++){
   check(signal);const [a,b]=list[k];
   if(loud(pcm,a,b)>55){
    const audio=new Float32Array(b-a);for(let i=a;i<b;i++)audio[i-a]=pcm[i]/32768;
    const chunks:any[]=await new Promise((ok,no)=>{const stop=()=>no(new Stopped());signal.addEventListener('abort',stop,{once:true});worker.onmessage=({data})=>{if(data.id!==k)return;signal.removeEventListener('abort',stop);data.error?no(Error('The speech reader stopped: '+data.error.slice(0,160))):ok(data.chunks);};worker.postMessage({id:k,audio,language},[audio.buffer]);});
    words.push(...tidy(chunks.map(c=>({w:String(c.text).trim(),s:c.timestamp[0]+a/16000,e:(c.timestamp[1]??c.timestamp[0]+0.3)+a/16000})),a/16000,b/16000));
   }
   const done=(k+1)/list.length,left=(performance.now()-began)/(k+1)*(list.length-k-1)/1000;
   progress('words',done,k>0&&left>5?`About ${left>90?Math.round(left/60)+' min':Math.round(left)+' s'} left`:'',words.slice(shown));shown=words.length;
  }
  return words;
 }finally{worker.terminate();URL.revokeObjectURL(url);}
}
/** Drop broken timings and the loops the speech model sometimes gets stuck in. */
export function tidy(list:Word[],from:number,to:number){
 const out:Word[]=[];
 for(const x of list){if(!x.w||!Number.isFinite(x.s))continue;let s=Math.max(from,Math.min(to,x.s)),e=Math.max(s+0.04,Math.min(to+0.1,Number.isFinite(x.e)?x.e:s+0.3));const p=out.at(-1);if(p&&s<p.e){s=Math.min(p.e,e-0.02);e=Math.max(e,s+0.04);}
  const l=out.length;if(l>=5&&out.slice(-5).every(y=>y.w===x.w))continue;out.push({w:x.w,s,e});}
 return out;
}
export type Moment={start:number;end:number;score:number;reasons:string[];title:string;hook:string;source:'auto'|'ai';caption?:string;tags?:string;hooks?:string[];cut?:[number,number][]};
export type Ask={speaker:string;signal:AbortSignal;title:string;cta:string;brand:string;note:(step:number,text:string)=>void};
const want=(setup:Setup,a:Ask)=>({language:setup.language,min:LENGTHS[setup.length].min,max:LENGTHS[setup.length].max,want:setup.count,cta:a.cta,brand:a.brand,speaker:a.speaker});
/** The team's speech model writes down every word and the picked AI chooses the moments, in one job. */
export async function findWithAI(pcm:Int16Array,duration:number,setup:Setup,a:Ask,resume?:string):Promise<{words:Word[];picks:any[];note:string}>{
 const sound=resume?undefined:await soundFile(pcm,a.signal),d=await dash().job('find',{...want(setup,a),name:sound?.name},{title:a.title,sound,resume,signal:a.signal,onNote:a.note});
 return {words:tidy((d.words||[]).map((x:[number,number,string])=>({w:x[2],s:x[0],e:x[1]})),0,duration),picks:d.moments||[],note:d.warning?'The AI wrote the transcript but could not choose the moments, so they were picked by simple rules. '+d.warning:''};
}
export async function chooseWithAI(words:Word[],setup:Setup,a:Ask):Promise<any[]>{
 return (await dash().job('moments',{...want(setup,a),words:words.map(w=>[+w.s.toFixed(2),+w.e.toFixed(2),w.w])},{title:a.title,signal:a.signal,onNote:a.note})).moments||[];
}
/** The AI's picks come first when there are any; the built-in finder fills the rest so there is always enough to choose from. */
export function buildMoments(words:Word[],peaks:Uint8Array,setup:Setup,picks:any[]):Moment[]{
 const {min,max}=LENGTHS[setup.length];let loudest=1;for(const p of peaks)if(p>loudest)loudest=p;
 const auto=findMoments(words,{min,max,peaks:Float32Array.from(peaks,v=>v/loudest) as any,rate:PEAK_RATE}) as Moment[];if(!picks.length)return auto;
 const ai=dedupe(fromTimes(picks,toSentences(words),{min,max}),MAX_MOMENTS) as Moment[],floor=ai.length?ai.at(-1)!.score:99;
 return dedupe([...ai,...auto.map(m=>({...m,score:Math.min(m.score,floor)}))],MAX_MOMENTS) as Moment[];
}
