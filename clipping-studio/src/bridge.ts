// Everything the studio needs from the dashboard around it. index.html passes this in; nothing here knows about the dashboard itself.
import type {Word} from './types';
export type Team={ok:boolean;place:string;why:string;fix:string};
export type JobOptions={title:string;sound?:File;signal:AbortSignal;onNote:(step:number,note:string)=>void};
export type Bridge={
 /** Can the picked AI do work right now, and where. */
 team:()=>Team;
 /** Runs one job with the AI picked in Build with. Rejects with a readable reason. */
 job:(action:'find'|'moments'|'post'|'spell',body:Record<string,unknown>,o:JobOptions)=>Promise<any>;
 fix:(kind:string)=>void;
 /** Finished transcripts from the Captions tool. */
 transcripts:()=>{id:string;name:string}[];
 transcript:(id:string)=>Word[];
 /** Work done in this browser also shows on the Runs page. */
 log:(title:string,stop:()=>void)=>(status:'done'|'error'|'cancelled',error?:string,made?:number)=>void;
 toast:(text:string,bad?:boolean)=>void;
 phase:(p:'start'|'work'|'edit')=>void;
};
let current!:Bridge;
export const setBridge=(b:Bridge)=>{current=b;};
export const dash=()=>current;
