// Projects are kept in this browser only (IndexedDB): transcript, picks and edits, never the video itself.
import type {Draft,Project} from './types';
let db:Promise<IDBDatabase>|null=null;
const open=()=>db??=new Promise((ok,no)=>{const r=indexedDB.open('creator-clipping-studio',1);r.onupgradeneeded=()=>r.result.createObjectStore('projects',{keyPath:'id'});r.onsuccess=()=>ok(r.result);r.onerror=()=>{db=null;no(r.error);};});
async function run<T>(mode:IDBTransactionMode,act:(s:IDBObjectStore)=>IDBRequest<T>):Promise<T>{const d=await open();return new Promise((ok,no)=>{const q=act(d.transaction('projects',mode).objectStore('projects'));q.onsuccess=()=>ok(q.result);q.onerror=()=>no(q.error);});}
export const listProjects=async()=>{try{return (await run<Project[]>('readonly',s=>s.getAll())).filter(p=>!(p as any).draft).sort((a,b)=>b.updated-a.updated);}catch{return [];}};
/** Saving must never interrupt editing, so it reports failure instead of throwing. */
export const saveProject=async(p:Project)=>{try{await run('readwrite',s=>s.put(p));return true;}catch{try{const {handle,...rest}=p;await run('readwrite',s=>s.put(rest));return true;}catch{return false;}}};
/** A run's title is cut at 80 characters on its way, "Find moments · " included, so long file names are compared by their start. */
export const sameName=(a:string,b:string)=>a.slice(0,65)===b.slice(0,65);
export const saveDraft=async(d:Draft)=>{try{await run('readwrite',s=>s.put(d));}catch{try{const {handle,...rest}=d;await run('readwrite',s=>s.put(rest));}catch{/* the run still opens by choosing the video */}}};
export const readDraft=async(name:string):Promise<Draft|undefined>=>{try{return (await run<any[]>('readonly',s=>s.getAll())).filter(d=>d.draft&&sameName(d.name,name)).sort((a,b)=>b.updated-a.updated)[0];}catch{return undefined;}};
export const clearDrafts=async()=>{try{for(const d of await run<any[]>('readonly',s=>s.getAll()))if(d.draft&&Date.now()-d.updated>2*864e5)await run('readwrite',s=>s.delete(d.id));}catch{/* next time */}};
export const deleteProject=async(id:string)=>{try{await run('readwrite',s=>s.delete(id));}catch{/* nothing to remove */}};
export const projectId=(f:File)=>[f.name,f.size,f.lastModified].join('|');
