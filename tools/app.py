"""Manifest-discovered sandboxed local tool execution; use only on trusted localhost."""
import asyncio
import datetime as dt
import importlib.util
import ipaddress
import json
import mimetypes
import os
import re
import socket
import threading
import time
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import requests
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from playwright.async_api import async_playwright

app = FastAPI(title='Local Tool Service', docs_url=None,redoc_url=None)
ROOT=Path(os.getenv('SITE_ROOT','/tmp/ai-sites')).resolve()
TOKEN=os.getenv('TOOLS_TOKEN','')
SLUG=re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
MANIFESTS={}
HANDLERS={}
for f in sorted((Path(__file__).parent/'handlers').glob('*/tool.json')):
    handler=f.parent/'handler.py'
    if not handler.exists():continue
    spec=importlib.util.spec_from_file_location(f'spring_handler_{f.parent.name}',handler)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    m=json.loads(f.read_text());MANIFESTS[m['name']]=m;HANDLERS[m['name']]=module
LAST_HOST={};RATE_LOCK=threading.Lock()


def authorized(authorization):
    import hmac
    if not TOKEN or not authorization or not hmac.compare_digest(authorization,f'Bearer {TOKEN}'):
        raise HTTPException(401,'Invalid tools credential')


def valid_project(s):
    if not SLUG.fullmatch(s) or s in ('.','..'):
        raise HTTPException(400,'Invalid projectName')
    return s


def scoped(project, relative=None):
    """Resolve path and reject absolute traversal, symlinks escaping ROOT and escapes."""
    project=valid_project(project)
    p=(ROOT/project).resolve()
    if not p.is_relative_to(ROOT) or p == ROOT:
        raise HTTPException(400,'Project path escapes allowed root')
    if relative is None:return p
    if '\\' in relative or '\x00' in relative or relative.startswith('/'):
        raise HTTPException(400,'Invalid relative path')
    pure=PurePosixPath(relative)
    if not pure.parts or any(x in ('.','..') for x in pure.parts):
        raise HTTPException(400,'Path traversal refused')
    dest=(p/relative).resolve()
    if not dest.is_relative_to(p) or dest == p:
        raise HTTPException(400,'File outside project')
    return dest


@app.get('/health')
def health():return {'ok':True,'service':'tools','tools':len(MANIFESTS)}

@app.get('/manifests')
def manifests(request:Request):
    authorized(request.headers.get('authorization'))
    return list(MANIFESTS.values())

class Invocation(BaseModel):
    tool: str = Field(min_length=1,max_length=128)
    params: dict

@app.post('/execute')
async def execute(call:Invocation,request:Request):
    authorized(request.headers.get('authorization'))
    if call.tool not in MANIFESTS:raise HTTPException(403,'Tool not allowed')
    # Ajv validates schemas in the separate router. Tools enforce critical limits again.
    try:return await HANDLERS[call.tool].run(call.params,globals())
    except HTTPException:raise
    except Exception as e:raise HTTPException(502,str(e)[:300])

async def create_folder(p):
    path=scoped(p['projectName'])
    path.mkdir(parents=True,exist_ok=True)
    return {'ok':True,'projectName':p['projectName'],'path':f'/data/ai-sites/{p["projectName"]}'}

async def write_files(p):
    files=p.get('files',[])
    if not isinstance(files,list) or not 0<len(files)<=40:raise HTTPException(400,'1-40 files required')
    total=0;validated=[]
    for f in files:
        if not isinstance(f,dict) or not isinstance(f.get('content'),str) or not isinstance(f.get('path'),str):raise HTTPException(400,'Invalid file')
        total+=len(f['content'].encode('utf8'))
        validated.append((scoped(p['projectName'],f['path']),f['content']))
    if total>1000000:raise HTTPException(413,'Generated project exceeds 1MB')
    written=[]
    for file,content in validated:
        file.parent.mkdir(parents=True,exist_ok=True)
        # Prevent writing through symlink or overwriting existing symlink at destination.
        if file.is_symlink():raise HTTPException(400,'Symlinks refused')
        if file.exists():
            yedek=scoped(p['projectName'],'.spring-backup/'+dt.datetime.now().strftime('%Y%m%d-%H%M%S')+'/'+str(file.relative_to(scoped(p['projectName']))))
            yedek.parent.mkdir(parents=True,exist_ok=True); yedek.write_bytes(file.read_bytes())
        file.write_text(content,encoding='utf8');written.append(str(file.relative_to(ROOT)))
    return {'ok':True,'written':written,'count':len(written)}

async def preview_browser(project,steps=None):
    folder=scoped(project)
    if not (folder/'index.html').exists():raise HTTPException(404,'Generate index.html first')
    url=f'http://127.0.0.1:7070/preview/{project}/index.html'
    errors=[]
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(headless=True,args=['--no-sandbox'])
        try:
            page=await browser.new_page(viewport={'width':1440,'height':900})
            page.on('pageerror',lambda err:errors.append(str(err)[:300]))
            page.on('console',lambda m: errors.append('console: '+m.text[:250]) if m.type=='error' else None)
            page.on('requestfailed',lambda r: errors.append('istek basarisiz: '+r.url[:180]))
            page.on('response',lambda r: errors.append(f'HTTP {r.status}: '+r.url[:180]) if r.status>=400 else None)
            res=await page.goto(url,wait_until='domcontentloaded',timeout=20000)
            for step in steps or []:
                action=step.get('action');sel=step.get('selector','')
                if action in ('click','fill') and (not sel or len(sel)>200):raise HTTPException(400,'Valid selector required')
                if action=='click':await page.locator(sel).first.click(timeout=3000)
                if action=='fill':await page.locator(sel).first.fill(str(step.get('value',''))[:2000],timeout=3000)
                if action=='wait':await page.wait_for_timeout(min(int(step.get('value') or 500),5000))
                if action=='press':await page.keyboard.press(str(step.get('value') or 'Enter')[:30])
                if action=='select':await page.locator(sel).first.select_option(str(step.get('value',''))[:200],timeout=3000)
                if action=='scroll':await page.mouse.wheel(0,int(step.get('value') or 600))
                if action=='assert-text':
                    govde=await page.locator('body').inner_text(timeout=3000)
                    if str(step.get('value','')) not in govde:errors.append('assert-text bulunamadi: '+str(step.get('value',''))[:120])
                if action=='screenshot':
                    dest=scoped(project,'screenshots/browser.png');dest.parent.mkdir(exist_ok=True)
                    await page.screenshot(path=str(dest),full_page=True)
            title=await page.title();heading=await page.locator('h1').first.text_content(timeout=2000) if await page.locator('h1').count() else ''
            kirik=await page.evaluate("Array.from(document.images).filter(i=>i.complete&&i.naturalWidth===0).length")
            if kirik:errors.append(f'{kirik} kirik gorsel')
            mobil=await browser.new_page(viewport={'width':390,'height':844})
            await mobil.goto(url,wait_until='domcontentloaded',timeout=20000)
            tasma=await mobil.evaluate('document.documentElement.scrollWidth>document.documentElement.clientWidth+2')
            if tasma:errors.append('mobilde yatay tasma var')
            return {'ok':bool(res and res.ok and not errors),'status':res.status if res else None,'title':title,'h1':heading,'errors':errors[:15],'brokenImages':kirik,'mobileOverflow':bool(tasma),'url':f'/preview/{project}/index.html'}
        finally:await browser.close()

async def browser_run(p):return await preview_browser(p['projectName'],p.get('steps',[]))
async def test_site(p):return await preview_browser(p['projectName'])

class TextExtract(HTMLParser):
    def __init__(self):super().__init__();self.words=[];self.skip=0;self.title='';self.in_title=False
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if tag=='title':self.in_title=True
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript'):self.skip=max(0,self.skip-1)
        if tag=='title':self.in_title=False
    def handle_data(self,data):
        if self.in_title:self.title+=data
        if not self.skip and data.strip():self.words.append(data.strip())


def network_safe_host(host):
    if not host or host.lower()=='localhost' or host.lower().endswith(('.local','.internal','.lan','.home')):raise HTTPException(403,'Private/reserved host rejected')
    try: infos=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    except socket.gaierror:raise HTTPException(400,'Unable to resolve public host')
    for address in {x[4][0] for x in infos}:
        addr=ipaddress.ip_address(address)
        if not addr.is_global:raise HTTPException(403,'Private/reserved IP rejected')


def scrape_sync(url):
    # Izin listesi yok: her genel site acik. Ozel/yerel IP korumasi her adimda uygulanir.
    current=url
    for _hop in range(6):
        u=urlsplit(current)
        if u.scheme not in ('http','https') or u.username or u.password or u.port not in (None,80,443):raise HTTPException(400,'Only standard HTTP/HTTPS URLs supported')
        host=(u.hostname or '').lower();network_safe_host(host)
        with RATE_LOCK:
            seconds=time.monotonic()-LAST_HOST.get(host,0)
            if seconds<1:raise HTTPException(429,'Rate limited; retry later')
            LAST_HOST[host]=time.monotonic()
        clean=f'{u.scheme}://{host}{u.path or "/"}'
        if u.query:clean+='?'+u.query
        try:
            r=requests.get(clean,timeout=15,allow_redirects=False,headers={'User-Agent':'Mozilla/5.0 SpringAI-SiteFactory/2.5'},stream=True)
            if 300<=r.status_code<400 and r.headers.get('location'):
                from urllib.parse import urljoin
                current=urljoin(clean,r.headers['location']);continue
            r.raise_for_status()
            if 'text/html' not in r.headers.get('content-type',''):raise HTTPException(415,'Only HTML allowed')
            data=b''
            for chunk in r.iter_content(16384):
                data+=chunk
                if len(data)>2_000_000:raise HTTPException(413,'Page too large')
        except requests.RequestException as e:raise HTTPException(502,str(e)[:200])
        p=TextExtract();p.feed(data.decode('utf8',errors='replace'))
        return {'ok':True,'url':clean,'title':p.title[:200],'text':' '.join(p.words)[:12000]}
    raise HTTPException(400,'Too many redirects')

async def scrape(p):
    return await asyncio.to_thread(scrape_sync,p['url'])


# ---- Ek araclar: listele/oku/ara/sil/kod-kontrol/zip ----
import shutil as _shutil, zipfile as _zipfile
_TEXT_EXT={'.html','.htm','.css','.js','.mjs','.json','.md','.txt','.py','.svg','.xml','.csv','.yml','.yaml','.toml','.sh','.bat','.ps1'}
def _proje_dosyalari(project):
    folder=scoped(project)
    if not folder.exists(): raise HTTPException(404,'Proje bulunamadi')
    cikti=[]
    for f in sorted(folder.rglob('*')):
        if f.is_symlink() or not f.is_file(): continue
        rel=f.relative_to(folder)
        if any(p.startswith('.spring-') for p in rel.parts): continue
        cikti.append((rel,f))
        if len(cikti)>=500: break
    return folder,cikti
async def list_files(p):
    folder,files=_proje_dosyalari(p['projectName'])
    return {'ok':True,'projectName':p['projectName'],'count':len(files),
            'files':[{'path':str(r),'bytes':f.stat().st_size} for r,f in files],
            'totalBytes':sum(f.stat().st_size for _,f in files)}
async def read_file(p):
    f=scoped(p['projectName'],p['path'])
    if not f.is_file(): raise HTTPException(404,'Dosya bulunamadi')
    if f.suffix.lower() not in _TEXT_EXT: raise HTTPException(415,'Sadece metin dosyalari okunur')
    data=f.read_bytes()[:120000]
    return {'ok':True,'path':p['path'],'bytes':f.stat().st_size,'truncated':f.stat().st_size>len(data),
            'content':data.decode('utf8',errors='replace')}
async def search_text(p):
    folder,files=_proje_dosyalari(p['projectName'])
    q=str(p.get('query',''))[:200]
    if not q: raise HTTPException(400,'query gerekli')
    sonuclar=[]
    for rel,f in files:
        if f.suffix.lower() not in _TEXT_EXT or f.stat().st_size>500000: continue
        for i,satir in enumerate(f.read_text(encoding='utf8',errors='replace').splitlines(),1):
            if q.lower() in satir.lower():
                sonuclar.append({'path':str(rel),'line':i,'text':satir.strip()[:220]})
                if len(sonuclar)>=60: break
        if len(sonuclar)>=60: break
    return {'ok':True,'query':q,'count':len(sonuclar),'matches':sonuclar}
async def delete_file(p):
    # Kalici silme yok: .spring-trash altina tasinir, geri alinabilir.
    f=scoped(p['projectName'],p['path'])
    if not f.is_file(): raise HTTPException(404,'Dosya bulunamadi')
    folder=scoped(p['projectName'])
    damga=dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    hedef=folder/'.spring-trash'/damga/p['path']
    hedef.parent.mkdir(parents=True,exist_ok=True)
    _shutil.move(str(f),str(hedef))
    return {'ok':True,'deleted':p['path'],'trash':str(hedef.relative_to(folder)),'note':'Kalici silinmedi, cop klasorune tasindi'}
async def check_project(p):
    folder,files=_proje_dosyalari(p['projectName'])
    sorunlar=[]; uyarilar=[]
    yollar={str(r) for r,_ in files}
    if 'index.html' not in yollar: uyarilar.append('index.html yok (web sitesi degilse normal)')
    for rel,f in files:
        ext=f.suffix.lower()
        if f.stat().st_size>600000: continue
        metin=f.read_text(encoding='utf8',errors='replace') if ext in _TEXT_EXT else ''
        if ext in ('.html','.htm'):
            for ref in re.findall(r'(?:src|href)="([^"]+)"',metin)+re.findall(r"(?:src|href)='([^']+)'",metin):
                if ref.startswith(('http://','https://','//','#','mailto:','tel:','data:','javascript:')): continue
                hedef=str((rel.parent/ref.split('#')[0].split('?')[0]).as_posix())
                hedef=re.sub(r'^\\./','',hedef)
                if hedef and hedef not in yollar and (hedef+'/index.html') not in yollar:
                    sorunlar.append(f'{rel}: kirik baglanti -> {ref}')
            if '<title' not in metin.lower(): uyarilar.append(f'{rel}: title yok')
            if 'viewport' not in metin.lower(): uyarilar.append(f'{rel}: viewport meta yok (mobil)')
            if '<html' in metin.lower() and 'lang=' not in metin.lower(): uyarilar.append(f'{rel}: html lang yok')
        elif ext=='.css':
            if metin.count('{')!=metin.count('}'): sorunlar.append(f'{rel}: CSS suslu parantez dengesi bozuk')
        elif ext in ('.js','.mjs'):
            for a,b in (('{','}'),('(',')'),('[',']')):
                if metin.count(a)!=metin.count(b): sorunlar.append(f'{rel}: JS {a}{b} dengesi bozuk'); break
        elif ext=='.json':
            try: json.loads(metin)
            except ValueError as e: sorunlar.append(f'{rel}: JSON hatasi {e}')
        elif ext=='.py':
            try: compile(metin,str(rel),'exec')
            except SyntaxError as e: sorunlar.append(f'{rel}: Python sozdizimi hatasi satir {e.lineno}')
    return {'ok':not sorunlar,'projectName':p['projectName'],'fileCount':len(files),
            'problems':sorunlar[:40],'warnings':uyarilar[:20]}
async def export_zip(p):
    folder,files=_proje_dosyalari(p['projectName'])
    hedef=folder/'spring-export.zip'
    with _zipfile.ZipFile(hedef,'w',_zipfile.ZIP_DEFLATED) as z:
        for rel,f in files:
            if rel.name=='spring-export.zip': continue
            z.write(f,str(rel))
    return {'ok':True,'zip':'spring-export.zip','bytes':hedef.stat().st_size,'fileCount':len(files),
            'download':f"/preview/{p['projectName']}/spring-export.zip"}

@app.get('/preview/{project}/{rel:path}')
def preview(project:str,rel:str):
    if not rel:rel='index.html'
    file=scoped(project,rel)
    if not file.is_file():raise HTTPException(404,'Preview file not found')
    if file.suffix.lower() not in {'.html','.htm','.css','.js','.json','.svg','.png','.jpg','.jpeg','.gif','.webp','.ico','.woff','.woff2','.txt','.md','.zip','.pdf'} or any(part.startswith('.') for part in file.relative_to(scoped(project)).parts):
        raise HTTPException(403,'This file type is not previewable')
    # Local preview lives on port 7070, different origin from UI; does not use credentials.
    return FileResponse(file,media_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream',headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})

@app.get('/preview/{project}')
def preview_root(project:str):
    return preview(project,'index.html')
