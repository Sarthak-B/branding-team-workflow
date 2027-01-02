// Everything the studio needs from the dashboard around it. index.html passes this in; nothing here knows about the dashboard itself.
import type {Word} from './types';
export type Place='cloud'|'studio'|'local';
/** `places` are the machines this device may use, `on` the one chosen (the same choice as in Settings). */
export type Team={ok:boolean;place:string;why:string;fix:string;on:Place;places:[Place,string][]};
export type JobOptions={title:string;sound?:File;resume?:string;signal:AbortSignal;onNote:(step:number,note:string)=>void};
export type Run={id:string;kind:'find'|'get';name:string;done:boolean;failed?:string;at:number;note:string;p:number;left:string};
/** What a run is saying right now, and how much of the recording it has listened to. */
export type Live={lines:string[];heard:{at:string;total:string;p:number;left:string}|null};
/** What a pasted link gave: the video, or a list to choose from (a playlist, a Drive folder). */
export type Got={id:string;here?:boolean;total?:number;video?:{name:string;size:number;dur:number;blobs?:string[];key?:string;here?:boolean};choices?:{title:string;link:string;dur:number}[]};
export type Bridge={
 getVideo:(link:string,o:{signal:AbortSignal;hevc:boolean;onNote:(t:string)=>void})=>Promise<Got>;
 bring:(g:Got)=>AsyncGenerator<Uint8Array<ArrayBuffer>>;
 got:(id:string)=>Promise<Got>;
 /** Runs of the last day, still going or finished. They outlive this page. */
 runs:()=>Run[];
 live:(name:string)=>Live;
 /** Can the picked AI do work right now, and where. */
 team:()=>Team;
 setPlace:(p:Place)=>void;
 /** A run for this video that kept going, or finished, while the page was closed or asleep. */
 earlier:(name:string)=>{id:string;done:boolean;at:number}|null;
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
