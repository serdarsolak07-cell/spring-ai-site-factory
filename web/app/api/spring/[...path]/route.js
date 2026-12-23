export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
async function proxy(request, { params }) {
  const { path } = await params;
  if(!['GET','HEAD'].includes(request.method)) {
    const origin=request.headers.get('origin');
    if(origin && !(process.env.ALLOWED_ORIGINS||'').split(',').map(x=>x.trim()).filter(Boolean).includes(origin))return Response.json({error:'Cross-origin request refused'},{status:403});
    if(request.method!=='DELETE' && !(request.headers.get('content-type')||'').includes('application/json'))return Response.json({error:'JSON required'},{status:415});
  }

  const target = `${process.env.SPRING_BASE}/spring/${path.map(encodeURIComponent).join('/')}${new URL(request.url).search}`;
  const headers = { 'X-Spring-Key': process.env.SPRING_KEY, 'Accept':request.headers.get('accept') || 'application/json' };
  if(request.method !== 'GET' && request.method !== 'HEAD') headers['Content-Type']='application/json';
  let response;
  try { response=await fetch(target,{method:request.method,headers,body:['GET','HEAD'].includes(request.method)?undefined:await request.text(),cache:'no-store',signal:request.signal}); }
  catch(e){return Response.json({error:'Spring API unavailable',detail:String(e)},{status:502});}
  const type=response.headers.get('content-type') || 'application/json';
  return new Response(response.body,{status:response.status,headers:{'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Accel-Buffering':'no'}});
}
export {proxy as GET,proxy as POST,proxy as PATCH,proxy as DELETE};
