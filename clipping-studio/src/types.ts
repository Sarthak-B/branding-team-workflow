import {person} from './people';
export type Word={w:string;s:number;e:number};
export type Layout='fill'|'fit'|'split';
export type Frame={layout:Layout;x:number;y:number;zoom:number;x2:number;y2:number;zoom2:number;main?:boolean};
export type Shot={main?:boolean;t:number;x:number;y:number;zoom:number};
export type Clip={id:string;start:number;end:number;score:number;reasons:string[];title:string;hook:string;source:'auto'|'ai'|'manual';approved:boolean;touched:boolean;cuts:number[];auto?:number[];edits:Record<number,string>;roman?:Record<number,string>;frame:Frame;framed?:boolean;manual?:boolean;shots?:Shot[];caption:string;tags:string;hooks?:string[]};
export type CaptionStyle='pop'|'box'|'clean'|'mega'|'off';
export type Look={style:CaptionStyle;font:'Poppins'|'Anton'|'Manrope';size:number;y:number;color:string;perLine:number;upper:boolean;script:'original'|'roman';tight:boolean;clean:boolean;punch:boolean;tag:boolean;name:string;role:string;bar:boolean;hookOn:boolean;hookSecs:number;hookY:number;hookStyle:'card'|'lime'|'plain';cta:string;handle:string};
export type Length='short'|'medium'|'long'|'mixed';
export type Setup={count:number;length:Length;language:'hinglish'|'hindi'|'english'|'auto';engine:'team'|'fast'|'accurate';chosen?:boolean};
export type Info={name:string;size:number;modified:number;duration:number;width:number;height:number;hasAudio:boolean};
export type Project={id:string;info:Info;setup:Setup;words:Word[];peaks:Uint8Array;pool:Clip[];look:Look;updated:number;handle?:FileSystemFileHandle;poster?:string};
/** Remembers which file a run belongs to, so its clips open with one click after a refresh. */
export type Draft={id:string;draft:true;name:string;handle?:FileSystemFileHandle;peaks?:Uint8Array;updated:number};
export const PEAK_RATE=20;
export const newFrame=():Frame=>({layout:'fill',x:0.5,y:0.5,zoom:1,x2:0.5,y2:0.5,zoom2:1});
export const defaultLook=():Look=>({style:'pop',font:'Poppins',size:72,y:0.7,color:'#CBF47B',perLine:4,upper:false,script:'original',tight:true,clean:true,punch:true,tag:true,name:person().name,role:person().role,bar:true,hookOn:true,hookSecs:4,hookY:0.16,hookStyle:'card',cta:'',handle:''});
