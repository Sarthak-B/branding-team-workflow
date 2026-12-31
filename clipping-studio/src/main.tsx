import {createRoot} from 'react-dom/client';
import css from './studio.css';
import faces from 'virtual:fonts';
import Studio from './Studio';
import {setBridge,type Bridge} from './bridge';
/** Lives in its own shadow root, so the dashboard's styles and the studio's never touch each other. Colours come in through CSS variables. */
export function mount(host:HTMLElement,bridge:Bridge){
 setBridge(bridge);const style=document.createElement('style');style.textContent=faces;document.head.append(style);
 const root=host.attachShadow({mode:'open'}),own=document.createElement('style'),box=document.createElement('div');own.textContent=css;box.className='cs';root.append(own,box);
 const app=createRoot(box);let show=(_:boolean)=>{};
 app.render(<Studio host={host} onReady={f=>{show=f;}}/>);
 return {visible:(v:boolean)=>show(v)};
}
