// Lightweight, no-dependency DTCG token export. Custom $extensions.modes emits CSS variable overrides.
// Use Style Dictionary v4 if you need advanced Figma transforms or plugins; the source is DTCG-like.
import {readFile,writeFile} from 'node:fs/promises';
const tokens=JSON.parse(await readFile(new URL('./tokens.json',import.meta.url),'utf8'));
const vars=[];
function flatten(root,parts=[]){
 for(const [key,value] of Object.entries(root)){
  if(key.startsWith('$'))continue;
  if(value&&typeof value==='object'&&'$value' in value)vars.push([`--token-${[...parts,key].join('-')}`,value.$value,value.$type]);
  else if(value&&typeof value==='object')flatten(value,[...parts,key]);
 }
}
flatten(Object.fromEntries(Object.entries(tokens).filter(([k])=>!['info'].includes(k))));
const cssval=(v,type)=>Array.isArray(v)?type==='fontFamily'?v.join(', '):type==='cubicBezier'?`cubic-bezier(${v.join(',')})`:v.join(' '):String(v);
let out='/* Generated from tokens/tokens.json. Do not edit manually. */\n:root {\n'+vars.map(([n,v,t])=>`  ${n}: ${cssval(v,t)};`).join('\n')+'\n}\n';
for(const [mode,overrides] of Object.entries(tokens.$extensions?.modes||{})){
 out+=`:root[data-theme="${mode}"] {\n`+Object.entries(overrides).map(([k,v])=>`  --token-${k.replaceAll('.','-')}: ${v};`).join('\n')+'\n}\n';
}
out+='@media (prefers-reduced-motion: reduce) { :root { --token-motion-short: 0ms; } }\n';
await writeFile(new URL('../web/app/tokens.generated.css',import.meta.url),out);
console.log(`Wrote CSS tokens: ${vars.length}`);
