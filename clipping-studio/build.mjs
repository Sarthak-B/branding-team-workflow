// Builds src/ into app.js, the one file the dashboard loads when Clipping Studio is first opened: code, styles and fonts together.
import {readFileSync,writeFileSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from 'esbuild';
const here=dirname(fileURLToPath(import.meta.url));
const face=(name,weight,file,range)=>`@font-face{font-family:'${name}';font-weight:${weight};font-display:swap;src:url(data:font/woff2;base64,${readFileSync(join(here,'node_modules/@fontsource',file)).toString('base64')}) format('woff2');unicode-range:${range}}`;
const latin='U+0000-00FF,U+2000-206F,U+20AC,U+2122',hindi='U+0900-097F,U+1CD0-1CF9,U+200C-200D,U+20B9,U+25CC,U+A830-A839,U+A8E0-A8FF';
const faces=face('Poppins',800,'poppins/files/poppins-latin-800-normal.woff2',latin)+face('Poppins',800,'poppins/files/poppins-devanagari-800-normal.woff2',hindi)+face('Anton',400,'anton/files/anton-latin-400-normal.woff2',latin)+face('Manrope',800,'manrope/files/manrope-latin-800-normal.woff2',latin);
const fonts={name:'fonts',setup(b){b.onResolve({filter:/^virtual:fonts$/},()=>({path:'fonts',namespace:'fonts'}));b.onLoad({filter:/.*/,namespace:'fonts'},()=>({contents:faces,loader:'text'}));}};
const r=await build({absWorkingDir:here,entryPoints:['src/main.tsx'],bundle:true,write:false,minify:true,format:'iife',globalName:'ClippingStudio',platform:'browser',jsx:'automatic',charset:'utf8',legalComments:'none',define:{'process.env.NODE_ENV':'"production"'},loader:{'.css':'text'},plugins:[fonts]});
const code='/* Built from clipping-studio/src by build.mjs. Do not edit by hand. */\n'+r.outputFiles[0].text+'\nwindow.ClippingStudio=ClippingStudio;\n';
writeFileSync(join(here,'app.js'),code);console.log(`app.js · ${(Buffer.byteLength(code)/1024).toFixed(0)} KB`);
