export const runtime='nodejs';export const dynamic='force-dynamic';
async function proxy(request,{params}) {
  const {path}=await params;
  if(!['GET','HEAD'].includes(request.method)) {
    const origin=request.headers.get('origin');
    if(origin && !(process.env.ALLOWED_ORIGINS||'').split(',').map(x=>x.trim()).filter(Boolean).includes(origin))return Response.json({error:'Cross-origin request refused'},{status:403});
    if(!(request.headers.get('content-type')||'').includes('application/json'))return Response.json({error:'JSON required'},{status:415});
  }

  // Only the allowlisted Router endpoints are reachable from the UI.
  const dest=path.join('/');
  if(!['tools','tools/log','execute'].includes(dest))return Response.json({error:'Not found'},{status:404});
  const headers={'X-Router-Key':process.env.ROUTER_KEY};
  if(request.method==='POST')headers['Content-Type']='application/json';
  try {
    const r=await fetch(`${process.env.ROUTER_BASE}/${dest}${new URL(request.url).search}`,{method:request.method,headers,body:request.method==='POST'?await request.text():undefined,cache:'no-store'});
    return new Response(r.body,{status:r.status,headers:{'Content-Type':'application/json','Cache-Control':'no-store'}});
  }catch(e){return Response.json({error:'Router unavailable',detail:String(e)},{status:502});}
}
export {proxy as GET,proxy as POST};
