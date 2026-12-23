import Fastify from 'fastify';
import Ajv from 'ajv';
import addFormats from 'ajv-formats';
import { appendFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { randomUUID, timingSafeEqual } from 'node:crypto';

const ajv = new Ajv({ allErrors: true, strict: false });
addFormats(ajv);
const config = {
  routerKey: process.env.ROUTER_KEY || '',
  toolsToken: process.env.TOOLS_TOKEN || '',
  toolsBase: process.env.TOOLS_BASE || 'http://tools:7070',
  logPath: process.env.LOG_PATH || '/tmp/tool-calls.jsonl',
};
const eq = (a,b) => Boolean(a && b) && Buffer.byteLength(a) === Buffer.byteLength(b) && timingSafeEqual(Buffer.from(a),Buffer.from(b));
const currentTime = () => new Date().toISOString();
const schema = {type:'object',required:['calls'],additionalProperties:false,properties:{
  calls:{type:'array',maxItems:15,items:{type:'object',required:['tool','params'],additionalProperties:false,properties:{
    tool:{type:'string',minLength:1,maxLength:128},params:{type:'object'}
  }}},source:{type:'string',maxLength:100}
}};
const validateBatch = ajv.compile(schema);
const storeLogs = async rows => {
  await mkdir(dirname(config.logPath),{recursive:true});
  await appendFile(config.logPath,rows.map(x=>JSON.stringify(x)).join('\n')+'\n');
};
async function getManifests() {
  const response=await fetch(`${config.toolsBase}/manifests`,{headers:{authorization:`Bearer ${config.toolsToken}`},signal:AbortSignal.timeout(7000)});
  if(!response.ok) throw new Error(`Tool manifest service HTTP ${response.status}`);
  const list=await response.json();
  return new Map(list.map(x=>[x.name,x]));
}
function redact(params) {
  // Do not log full generated source code or any API credentials.
  return Object.fromEntries(Object.entries(params || {}).map(([k,v])=>[
    k, /token|secret|password|key/i.test(k) ? '[redacted]' :
       typeof v==='string' && v.length>240 ? `${v.slice(0,240)}…` :
       Array.isArray(v) ? `[${v.length} item(s)]` : v
  ]));
}
export function createApp(options={}) {
  const app=Fastify({logger:false,bodyLimit:2*1024*1024});
  const manifests=options.getManifests || getManifests;
  const invoke=options.invoke || (async (name,params)=> {
    const r=await fetch(`${config.toolsBase}/execute`,{
      method:'POST',headers:{'Content-Type':'application/json',authorization:`Bearer ${config.toolsToken}`},
      body:JSON.stringify({tool:name,params}),signal:AbortSignal.timeout(45000)
    });
    const value=await r.json().catch(()=>({error:'Invalid tools JSON'}));
    if(!r.ok) throw new Error(value.detail || value.error || `Tool HTTP ${r.status}`);
    return value;
  });
  const writeLogs=options.writeLogs || storeLogs;
  app.get('/health',async()=>({ok:true,service:'tool-router'}));
  app.addHook('preHandler',async (req,reply)=> {
    if(req.url.split('?')[0]==='/health') return;
    if(!eq(req.headers['x-router-key'],config.routerKey)) return reply.code(401).send({error:'unauthorized'});
  });
  app.get('/tools',async(req,reply)=>{
    try {return [...(await manifests()).values()];}
    catch(e){return reply.code(503).send({error:e.message});}
  });
  app.get('/tools/log',async(req)=>{
    const limit=Math.max(1,Math.min(200,Number(req.query.limit)||50));
    const since=Date.now()-30*86400000;
    let logs=[];
    try { logs=(await readFile(config.logPath,'utf8')).trim().split('\n').filter(Boolean).map(x=>JSON.parse(x)); }
    catch(e){if(e.code!=='ENOENT')throw e;}
    return {items:logs.filter(x=>Date.parse(x.timestamp)>=since).slice(-limit).reverse()};
  });
  app.post('/execute',async (req,reply)=> {
    if(!validateBatch(req.body))return reply.code(400).send({error:'bad_json',details:validateBatch.errors});
    let registry;
    try {registry=await manifests();}catch(e){return reply.code(503).send({error:'registry_unavailable',details:String(e)});}
    const source=req.body.source || 'unknown';
    const results=[]; for(const [i,call] of req.body.calls.entries()){ results.push(await Promise.allSettled([ (async()=>{
      const started=Date.now(),m=registry.get(call.tool);
      let status='ok',error=null,result=null;
      if(!m){status='not_allowed';error='Tool not registered';}
      else {
        const validate=ajv.compile(m.parameters);
        if(!validate(call.params)){status='schema_invalid';error=JSON.stringify(validate.errors);}
        else {try {result=await invoke(call.tool,call.params);}catch(e){status='error';error=String(e.message||e);}}
      }
      return {index:i,tool:call.tool,status,result,error,durationMs:Date.now()-started,
              log:{id:randomUUID(),timestamp:currentTime(),source,tool:call.tool,params:redact(call.params),status,durationMs:Date.now()-started,error}};
    })() ]).then(x=>x[0])); }
    const rows=results.map((r,i)=>r.status==='fulfilled'?r.value:{index:i,tool:req.body.calls[i].tool,status:'error',result:null,error:String(r.reason),durationMs:0,
      log:{id:randomUUID(),timestamp:currentTime(),source,tool:req.body.calls[i].tool,status:'error',error:String(r.reason),params:{},durationMs:0}});
    if(rows.length) await writeLogs(rows.map(x=>x.log)).catch(()=>{});
    return {results:rows.map(({log,...x})=>x),ok:rows.every(x=>x.status==='ok')};
  });
  return app;
}
if (process.argv[1] && new URL(import.meta.url).pathname===process.argv[1]) {
  const app=createApp();
  const logRotate=async()=>{
    try {const path=config.logPath,content=await readFile(path,'utf8'),since=Date.now()-30*86400000;
      const filtered=content.split('\n').filter(x=>{try{return Date.parse(JSON.parse(x).timestamp)>=since;}catch{return false;}}).join('\n');
      await writeFile(path,filtered+(filtered?'\n':''));
    }catch(e){if(e.code!=='ENOENT')console.error('Log purge:',e.message);}
  };
  await logRotate();setInterval(logRotate,24*3600*1000).unref();
  app.listen({host:'0.0.0.0',port:7071}).catch(e=>{console.error(e);process.exit(1);});
}
