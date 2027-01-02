import {Stopped} from './engine';
// Reading sound, listening in the browser and saving clips each use the whole computer: several videos take turns.
let tail:Promise<void>=Promise.resolve(),waiting=0;
export const lineBusy=()=>waiting>0;
export async function turn(signal:AbortSignal):Promise<()=>void>{
 let free=()=>{};const before=tail;tail=new Promise<void>(r=>{free=()=>{r();};});waiting++;let given=false;const done=()=>{if(!given){given=true;waiting--;free();}};
 if(signal.aborted){before.then(done);throw new Stopped();}
 await new Promise<void>((ok,no)=>{const stop=()=>{before.then(done);no(new Stopped());};signal.addEventListener('abort',stop,{once:true});before.then(()=>{signal.removeEventListener('abort',stop);if(!signal.aborted)ok();});});
 return done;
}
