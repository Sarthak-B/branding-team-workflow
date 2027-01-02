// Videos fetched from a link live in this browser's private file space, so a project made from one opens again with one click.
import {dash,type Got} from './bridge';
const KEEP=14*864e5;
const space=async(create=true)=>{const d=await navigator.storage.getDirectory();return d.getDirectoryHandle('links',{create});};
const size=async(h:FileSystemFileHandle)=>(await h.getFile()).size;
/** Old fetched videos go by themselves: they can always be fetched again. */
export async function tidyLinks(){try{const d:any=await space(false);for await(const [n,h] of d.entries()){let t=0;for await(const f of h.values())t=Math.max(t,(await f.getFile()).lastModified);if(Date.now()-t>KEEP)await d.removeEntry(n,{recursive:true});}}catch{/* nothing kept, or not supported here */}}
export async function dropLink(handle?:FileSystemFileHandle){if(!handle)return;try{const d:any=await space(false);for await(const [n,h] of d.entries())for await(const f of h.values())if(await f.isSameEntry(handle)){await d.removeEntry(n,{recursive:true});return;}}catch{/* a file on the computer: never touched */}}
/** The fetched video as a file. Kept on disk when the browser can, in memory when it can't. */
export async function bringVideo(got:Got,onP:(p:number)=>void,signal:AbortSignal):Promise<{file:File;handle?:FileSystemFileHandle}>{
 const v=got.video!,type=/\.webm$/i.test(v.name)?'video/webm':/\.mov$/i.test(v.name)?'video/quicktime':'video/mp4';
 let handle:FileSystemFileHandle|undefined,out:FileSystemWritableFileStream|undefined;
 try{const dir=await (await space()).getDirectoryHandle(got.id,{create:true});handle=await dir.getFileHandle(v.name,{create:true});if(await size(handle)===v.size)return {file:await handle.getFile(),handle};
  const room=await navigator.storage.estimate();if((room.quota||0)-(room.usage||0)<v.size*1.1)throw Error('full');out=await handle.createWritable();}catch{handle=undefined;out=undefined;}
 const parts:Blob[]=[];let n=0;
 try{for await(const b of dash().bring(got)){if(signal.aborted)throw Error('Stopped');if(out)await out.write(b);else parts.push(new Blob([b]));n+=b.length;onP(n/v.size);}
  if(n!==v.size)throw Error('The video didn’t arrive complete. Try again.');
  if(out&&handle){await out.close();return {file:await handle.getFile(),handle};}
 }catch(e){await out?.abort().catch(()=>{});throw e;}
 return {file:new File(parts,v.name,{type,lastModified:1})};
}
let hevc:Promise<boolean>|undefined;
export const playsHevc=()=>hevc??=(async()=>{try{return !!(await VideoDecoder.isConfigSupported({codec:'hvc1.1.6.L120.90',codedWidth:1920,codedHeight:1080})).supported;}catch{return false;}})();
/** Every link in what was pasted: one per line, or several in a row. */
export const linksIn=(t:string)=>[...new Set(t.split(/[\s,]+/).map(x=>x.replace(/^[<"'(]+|[>"')]+$/g,'')).filter(Boolean).map(x=>/^[\w-]+(\.[\w-]+)+\//.test(x)?'https://'+x:x).filter(x=>/^https?:\/\/[^/]+\.[^/]+/i.test(x)))];
export const linkLabel=(l:string)=>l.replace(/^https?:\/\/(www\.)?/i,'');
