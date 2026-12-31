// One drawing function for both the live preview and the exported file, so what you see is what you get.
import {captionLines,frameAt,punch,segments,tagTime} from './logic.mjs';
import type {Clip,Frame,Look,Word} from './types';
export const W=1080,H=1920;
type Ctx=CanvasRenderingContext2D|OffscreenCanvasRenderingContext2D;
type Rect=[number,number,number,number];
export type Scene={clip:Clip;look:Look;words:Word[];srcW:number;srcH:number};
/** In the split layout the hook sits on the seam, clear of the speaker's face, until it is moved. */
export const hookPlace=(l:Look,f:Frame)=>f.layout==='split'&&l.hookY===.16?.5:l.hookY;
export type Prepared={lines:{words:{i:number;w:string;s:number;e:number}[];s:number;e:number}[];zoom:(t:number)=>number;tag:[number,number]|null};
export const prepare=(s:Scene):Prepared=>{const segs=segments(s.words,s.clip,s.look.tight) as [number,number][];return {zoom:s.look.punch?punch(segs):()=>1,tag:s.look.tag&&s.look.name.trim()?tagTime(segs,s.clip) as [number,number]|null:null,lines:s.look.style==='off'?[]:captionLines(s.words,s.clip,{perLine:s.look.style==='mega'?1:s.look.perLine,script:s.look.script})};};

/** Which part of the source fills a box, for a centre point and zoom. */
export function crop(sw:number,sh:number,bw:number,bh:number,x:number,y:number,zoom:number):Rect{
 const k=Math.max(bw/sw,bh/sh)*zoom,w=bw/k,h=bh/k;return [(sw-w)*x,(sh-h)*y,w,h];
}
function round(c:Ctx,x:number,y:number,w:number,h:number,r:number){c.beginPath();c.roundRect(x,y,w,h,Math.min(r,h/2,w/2));}
const family=(l:Look)=>l.font==='Anton'?'400 SIZEpx Anton, "Poppins", "Noto Sans Devanagari", "Nirmala UI", sans-serif':l.font==='Manrope'?'800 SIZEpx Manrope, "Poppins", "Noto Sans Devanagari", "Nirmala UI", sans-serif':'800 SIZEpx Poppins, "Noto Sans Devanagari", "Nirmala UI", sans-serif';
const font=(l:Look,size:number)=>family(l).replace('SIZE',String(Math.round(size)));
const ink=(hex:string)=>{const n=parseInt(hex.slice(1),16);return ((n>>16)*299+((n>>8)&255)*587+(n&255)*114)/1000>140?'#152012':'#fff';};
function wrap(c:Ctx,text:string,max:number){const out:string[]=[];for(const para of text.split('\n')){let line='';for(const w of para.split(/\s+/).filter(Boolean)){const t=line?line+' '+w:w;if(line&&c.measureText(t).width>max){out.push(line);line=w;}else line=t;}if(line)out.push(line);}return out;}

let soft:OffscreenCanvas|null=null;
/** `t` is the time in the source video, `out` the time in the finished clip, `total` its length. */
export function draw(c:Ctx,image:CanvasImageSource|null,scene:Scene,ready:Prepared,t:number,out:number,total:number){
 const {clip,look,srcW:sw,srcH:sh}=scene,f:Frame=frameAt(clip,t);c.save();c.fillStyle='#111611';c.fillRect(0,0,W,H);c.imageSmoothingQuality='high';
 if(image&&sw&&sh){
  if(f.layout==='fill')c.drawImage(image,...crop(sw,sh,W,H,f.x,f.y,f.zoom*ready.zoom(t)),0,0,W,H);
  else if(f.layout==='split'){const h=H/2;c.drawImage(image,...crop(sw,sh,W,h,f.x,f.y,f.zoom),0,0,W,h);c.drawImage(image,...crop(sw,sh,W,h,f.x2,f.y2,f.zoom2),0,h,W,h);c.fillStyle='#111611';c.fillRect(0,h-4,W,8);}
  else{
   // A tiny copy scaled up is a cheap, smooth blur that works in every browser.
   soft??=new OffscreenCanvas(27,48);const b=soft.getContext('2d')!;b.imageSmoothingQuality='high';b.drawImage(image,...crop(sw,sh,W,H,.5,.5,1.15),0,0,27,48);c.drawImage(soft,0,0,W,H);c.fillStyle='rgba(12,18,12,.42)';c.fillRect(0,0,W,H);
   const k=Math.min(W/sw,H/sh)*f.zoom,w=sw*k,h=sh*k;c.drawImage(image,(W-w)*(w>W?f.x:.5),(H-h)*(h>H?f.y:.5),w,h);
  }
 }
 if(look.hookOn&&clip.hook.trim()&&(look.hookSecs===0||out<look.hookSecs))hook(c,{...look,hookY:hookPlace(look,f)},clip.hook,look.hookSecs?Math.min(1,(look.hookSecs-out)/0.2):1);
 if(ready.tag&&out>=ready.tag[0]&&out<ready.tag[1])nameTag(c,look,out-ready.tag[0],ready.tag[1]-out);
 const line=ready.lines.find(l=>t>=l.s-0.04&&t<l.e);if(line)caption(c,look,line.words,t);
 if(look.handle.trim()){c.font='800 33px Manrope, Poppins, sans-serif';c.textAlign='center';c.textBaseline='middle';c.shadowColor='rgba(0,0,0,.55)';c.shadowBlur=10;c.fillStyle='rgba(255,255,255,.88)';c.fillText(look.handle.trim(),W/2,H*0.945);c.shadowBlur=0;}
 if(look.cta.trim()&&total>5&&out>total-3)cta(c,look,look.cta.trim(),Math.min(1,(out-total+3)/0.22));
 if(look.bar){c.fillStyle='rgba(255,255,255,.22)';c.fillRect(0,H-14,W,14);c.fillStyle=look.color;c.fillRect(0,H-14,W*Math.max(0,Math.min(1,out/total)),14);}
 c.restore();
}
function hook(c:Ctx,l:Look,text:string,a:number){
 c.save();c.globalAlpha=Math.max(0,a);let size=68;c.font=font({...l,font:l.font==='Anton'?'Anton':l.font},size);let lines=wrap(c,text,W-250);while(lines.length>3&&size>44){size-=4;c.font=font(l,size);lines=wrap(c,text,W-250);}
 const lh=size*1.24,h=lines.length*lh,y=Math.max(60,l.hookY*H-h/2);c.textAlign='center';c.textBaseline='middle';
 if(l.hookStyle!=='plain'){const w=Math.max(...lines.map(x=>c.measureText(x).width));c.shadowColor='rgba(0,0,0,.28)';c.shadowBlur=34;c.shadowOffsetY=10;c.fillStyle=l.hookStyle==='lime'?l.color:'#fff';round(c,W/2-w/2-44,y-28,w+88,h+56,34);c.fill();c.shadowColor='transparent';c.fillStyle=l.hookStyle==='lime'?ink(l.color):'#152012';}
 lines.forEach((x,i)=>{const ty=y+lh*(i+0.54);if(l.hookStyle==='plain'){outline(c,x,W/2,ty,size);c.fillStyle='#fff';}c.fillText(x,W/2,ty);});c.restore();
}
/** Name and title, bottom left above the captions, only while the main speaker himself is on screen. */
function nameTag(c:Ctx,l:Look,age:number,left:number){
 const ease=(x:number)=>1-(1-Math.min(1,Math.max(0,x)))**3,a=Math.min(ease(age/.35),ease(left/.25)),name=l.name.trim(),role=l.role.trim();c.save();c.globalAlpha=a;c.translate(-50*(1-a),0);c.textAlign='left';c.textBaseline='middle';
 c.font='800 46px Manrope, Poppins, sans-serif';const w1=c.measureText(name).width;c.font='800 30px Manrope, Poppins, sans-serif';const w2=role?c.measureText(role).width:0,w=Math.max(w1,w2)+84,h=role?128:88,x=56,y=Math.min(l.y*H-190,H*.62)-h/2;
 c.shadowColor='rgba(0,0,0,.35)';c.shadowBlur=26;c.shadowOffsetY=8;c.fillStyle='rgba(12,13,18,.86)';round(c,x,y,w,h,20);c.fill();c.shadowColor='transparent';c.fillStyle=l.color;round(c,x+20,y+22,8,h-44,4);c.fill();
 c.font='800 46px Manrope, Poppins, sans-serif';c.fillStyle='#fff';c.fillText(name,x+48,y+(role?46:h/2+2));if(role){c.font='800 30px Manrope, Poppins, sans-serif';c.fillStyle='rgba(255,255,255,.74)';c.fillText(role,x+48,y+92);}c.restore();
}
function outline(c:Ctx,t:string,x:number,y:number,size:number){c.lineJoin='round';c.lineWidth=size*0.2;c.strokeStyle='rgba(10,14,10,.92)';c.strokeText(t,x,y);}
function cta(c:Ctx,l:Look,text:string,a:number){
 c.save();c.globalAlpha=a;c.font=font({...l,font:l.font==='Anton'?'Poppins':l.font},52);const lines=wrap(c,text,W-300),w=Math.max(...lines.map(x=>c.measureText(x).width)),lh=66,h=lines.length*lh,y=H*0.865-h/2+(1-a)*30;c.fillStyle=l.color;c.shadowColor='rgba(0,0,0,.35)';c.shadowBlur=30;round(c,W/2-w/2-52,y-28,w+104,h+56,60);c.fill();c.shadowColor='transparent';c.fillStyle=ink(l.color);c.textAlign='center';c.textBaseline='middle';lines.forEach((x,i)=>c.fillText(x,W/2,y+lh*(i+0.54)));c.restore();
}
function caption(c:Ctx,l:Look,words:{w:string;s:number;e:number}[],t:number){
 const big=l.style==='mega',size=l.size*(big?1.6:1)*(l.font==='Anton'?1.15:1);c.save();c.font=font(l,size);c.textAlign='left';c.textBaseline='middle';
 const show=words.map((x,i)=>({...x,t:l.upper||big?x.w.toUpperCase():x.w,on:t>=x.s-0.04&&(i===words.length-1||t<words[i+1].s-0.04),past:t>=x.s-0.04}));
 const gap=size*0.3,max=W-130,rows:{items:(typeof show[number]&{w2:number})[];w:number}[]=[];
 for(const x of show){const w2=c.measureText(x.t).width,r=rows.at(-1);if(r&&r.w+gap+w2<=max){r.items.push({...x,w2});r.w+=gap+w2;}else rows.push({items:[{...x,w2}],w:w2});}
 const widest=Math.max(...rows.map(r=>r.w)),k=Math.min(1,max/widest),lh=size*1.26,h=rows.length*lh;
 c.translate(W/2,l.y*H);c.scale(k,k);let y=-h/2;
 if(l.style==='clean'){c.fillStyle='rgba(14,20,14,.78)';round(c,-widest/2-36,y-16,widest+72,h+32,26);c.fill();}
 for(const r of rows){let x=-r.w/2;const my=y+lh/2;for(const it of r.items){
   if(l.style==='box'){if(it.on){c.fillStyle=l.color;round(c,x-gap*0.55,my-size*0.6,it.w2+gap*1.1,size*1.2,size*0.22);c.fill();c.fillStyle=ink(l.color);c.fillText(it.t,x,my+size*0.04);}else{outline(c,it.t,x,my+size*0.04,size);c.fillStyle='#fff';c.fillText(it.t,x,my+size*0.04);}}
   else if(l.style==='clean'){c.fillStyle=it.past?'#fff':'rgba(255,255,255,.55)';c.fillText(it.t,x,my+size*0.04);}
   else{const age=t-it.s,s=it.on&&age<0.16?1+0.12*(1-age/0.16):1;c.save();c.translate(x+it.w2/2,my+size*0.04);c.scale(s,s);c.textAlign='center';outline(c,it.t,0,0,size);c.fillStyle=it.on?l.color:'#fff';c.fillText(it.t,0,0);c.restore();}
   x+=it.w2+gap;}y+=lh;}
 c.restore();
}
/** Canvas text silently falls back unless the fonts are loaded first. */
export const loadFonts=()=>Promise.all(['800 60px Poppins','400 60px Anton','800 60px Manrope'].flatMap(f=>[document.fonts.load(f,'Aa1'),document.fonts.load(f,'कि')])).catch(()=>{});
