// The main speaker. The dashboard asks once which face is his; after that every video is framed on him.
// The face print is made on this device and stays in this browser. It is never sent anywhere.
const LIB='https://cdn.jsdelivr.net/npm/@vladmandic/face-api@1.7.15',KEY='clipping-studio:speaker';
export type Person={name:string;role:string;face:number[][]|null;photo:string};
export const DEFAULT:Person={name:'Saurabh Bhatnagar',role:'CEO',face:null,photo:''};
export const readPerson=():Person=>{try{return {...DEFAULT,...JSON.parse(localStorage.getItem(KEY)||'{}')};}catch{return DEFAULT;}};
let who=readPerson();
export const person=()=>who;
export function savePerson(x:Partial<Person>){who={...who,...x};try{localStorage.setItem(KEY,JSON.stringify(who));}catch{/* kept until the page closes */}return who;}
export type Box={cx:number;cy:number;w:number;h:number};
let lib:Promise<any>|null=null;
const load=()=>lib??=(async()=>{const f=await import(/* @vite-ignore */ LIB+'/dist/face-api.esm.js');if(!await f.tf.setBackend('webgl').catch(()=>false))await f.tf.setBackend('cpu');await f.tf.ready();await Promise.all([f.nets.faceLandmark68TinyNet.loadFromUri(LIB+'/model'),f.nets.faceRecognitionNet.loadFromUri(LIB+'/model')]);return f;})().catch(e=>{lib=null;throw e;});
/** Cut a square around a face, in pixels of the picture. */
export function chip(img:any,b:Box,scale:number,size:number){const c=document.createElement('canvas');c.width=c.height=size;const s=Math.max(b.w,b.h)*scale;c.getContext('2d',{willReadFrequently:true})!.drawImage(img,b.cx-s/2,b.cy-s/2,s,s,0,0,size,size);return c;}
export async function print(img:any,b:Box):Promise<number[]>{
 const f=await load(),s=Math.max(b.w,b.h)*1.25,first=chip(img,b,1.25,160),marks=await f.detectFaceLandmarksTiny(first),a=marks.align(),k=s/160,left=b.cx-s/2,top=b.cy-s/2;
 return [...await f.computeFaceDescriptor(chip(img,{cx:left+(a.x+a.width/2)*k,cy:top+(a.y+a.height/2)*k,w:a.width*k,h:a.height*k},1,150))];
}
export const distance=(a:number[],b:number[])=>Math.sqrt(a.reduce((n,x,i)=>n+(x-b[i])**2,0));
export const SAME=.5,SURE=.42;
/** Faces in this video that were not chosen: a face closer to one of them is not him. Kept only while the page is open. */
export const others:number[][]=[];
/** How far a face is from the person: the closest of the pictures that were chosen for him. */
export const closest=(mine:number[][],x:number[])=>Math.min(...mine.map(m=>distance(m,x)));
