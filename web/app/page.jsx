'use client';
import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Sparkles,PanelLeft,Plus,Search,FolderKanban,MessageSquare,Settings,ScrollText,Send,ArrowUpRight,Pin,Archive,Trash2,Square,Copy,Heart,CheckCircle2,AlertTriangle,LoaderCircle,Monitor,ExternalLink,Globe,RefreshCcw,Play,ChevronDown,Menu,X,Download,ShieldCheck,Layers,ChevronRight,Mic,MicOff,Volume2,VolumeX} from 'lucide-react';

const api=async(path,options={})=>{
 const r=await fetch(path,{...options,headers:{...(options.body?{'Content-Type':'application/json'}:{}),...(options.headers||{})},cache:'no-store'});
 let data;try{data=await r.json()}catch{data={error:'Unexpected non-JSON response'}};
 if(!r.ok)throw Error(data.detail?.message||data.detail||data.error||`HTTP ${r.status}`);
 return data;
};
const spring=(path,opts)=>api('/api/spring/'+path,opts);
const router=(path,opts)=>api('/api/router/'+path,opts);
const fmt=(str)=>{const d=new Date(str);return Number.isNaN(d.getTime())?'':new Intl.DateTimeFormat('tr-TR',{hour:'2-digit',minute:'2-digit'}).format(d)};
const dayOf=(str)=>{const today=new Date(),d=new Date(str);if(d.toDateString()===today.toDateString())return 'Bugün';today.setDate(today.getDate()-1);return d.toDateString()===today.toDateString()?'Dün':'Önceki';};
const slugify=s=>s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[ı]/g,'i').replace(/[^a-z0-9._-]+/g,'-').replace(/^-+|-+$/g,'').slice(0,45)||'proje';
const TEMPLATES=[
 {name:'NVIDIA',baseUrl:'https://integrate.api.nvidia.com/v1',model:'nvidia/nemotron-3-ultra-550b-a55b'},
 {name:'DeepSeek',baseUrl:'https://api.deepseek.com',model:'deepseek-chat'},
 {name:'OpenAI uyumlu',baseUrl:'https://api.openai.com/v1',model:'gpt-4o-mini'},
 {name:'Ollama (yerel)',baseUrl:'http://host.docker.internal:11434/v1',model:'llama3.1'},
 {name:'Unsloth (yerel)',baseUrl:'http://host.docker.internal:8000/v1',model:'unsloth-local'}];

const I18N={tr:{newChat:'Yeni sohbet',workspace:'ÇALIŞMA ALANI',projects:'Projeler',logs:'Araç kayıtları',settings:'Ayarlar',recent:'SON SOHBETLER',archived:'ARŞİVLENENLER',search:'Sohbetlerde ara',noChat:'Henüz sohbet yok',localWs:'Yerel çalışma alanı',singleUser:'Tek kullanıcı • Güvenli bağlantı',localServer:'Yerel sunucu',start:'Spring ile üretmeye başla',tagline:'Fikirlerinizi koda dönüştüren yaratıcı çalışma alanınız.',today:'Bugün ne',create:'oluşturuyoruz?',welcomeSub:'Bir web sitesi fikrini anlatın, kod üzerine konuşun veya bir proje başlatın.',you:'Siz',continue:'Devam et',placeholder:'Spring’e bir şey sor veya bir fikir anlat…',auto:'Otomatik',localDemo:'Yerel / Demo',note:'Spring hata yapabilir. Oluşturulan kodu ve araç sonuçlarını kontrol edin.',myProjects:'Projelerim',newProject:'Yeni proje',settingsSub:'Model sağlayıcıları, MCP, A2A ve çalışma alanı davranışı.',providers:'Model sağlayıcıları',history:'Konuşma geçmişi',clearHistory:'Geçmişi temizle',workspaceSettings:'Çalışma alanı ayarları',voice:'Ses',speak:'Sesli oku',stopSpeaking:'Sesi durdur',speaking:'Okunuyor…',mic:'Mikrofonla yaz',micStop:'Dinlemeyi durdur',listening:'Dinleniyor… konuşun',micUnsupported:'Bu tarayıcı konuşmayı yazıya çevirmeyi desteklemiyor. Chrome veya Edge deneyin.',micDenied:'Mikrofon izni verilmedi. Tarayıcı ayarlarından mikrofona izin verin.',autoRead:'Cevapları otomatik sesli oku',voiceSelect:'Okuma sesi',voiceDefault:'Varsayılan ses',rate:'Konuşma hızı',pitch:'Ses perdesi',micLang:'Mikrofon dili',micLangNote:'Arayüz diliyle (TR/EN) senkron çalışır.',testVoice:'Sesi dene',voiceNote:'Sesler tarayıcınızın/işletim sisteminizin sesleridir; tercihler bu tarayıcıda saklanır.'},
en:{newChat:'New chat',workspace:'WORKSPACE',projects:'Projects',logs:'Tool logs',settings:'Settings',recent:'RECENT CHATS',archived:'ARCHIVED',search:'Search chats',noChat:'No chats yet',localWs:'Local workspace',singleUser:'Single user • Secure connection',localServer:'Local server',start:'Start building with Spring',tagline:'Your creative workspace that turns ideas into code.',today:'What are we',create:'creating today?',welcomeSub:'Describe a website idea, talk about code, or start a project.',you:'You',continue:'Continue',placeholder:'Ask Spring something or describe an idea…',auto:'Automatic',localDemo:'Local / Demo',note:'Spring can make mistakes. Check generated code and tool results.',myProjects:'My projects',newProject:'New project',settingsSub:'Model providers, MCP, A2A and workspace behaviour.',providers:'Model providers',history:'Conversation history',clearHistory:'Clear history',workspaceSettings:'Workspace settings',voice:'Voice',speak:'Read aloud',stopSpeaking:'Stop speaking',speaking:'Reading aloud…',mic:'Dictate with microphone',micStop:'Stop listening',listening:'Listening… speak now',micUnsupported:'This browser does not support speech-to-text. Try Chrome or Edge.',micDenied:'Microphone permission was denied. Allow microphone access in your browser settings.',autoRead:'Read answers aloud automatically',voiceSelect:'Reading voice',voiceDefault:'Default voice',rate:'Speech rate',pitch:'Voice pitch',micLang:'Microphone language',micLangNote:'Stays in sync with the interface language (TR/EN).',testVoice:'Test voice',voiceNote:'Voices come from your browser/operating system; preferences are stored in this browser.'}};
const emptyProv={id:null,name:'',baseUrl:'',model:'',apiKey:'',enabled:true};
const emptyMcp={id:null,name:'',transport:'http',url:'',command:'',enabled:true};
const emptyA2a={id:null,name:'',url:'',enabled:true};
const Notice=({message,onDismiss})=>message?<div className="notice" role="alert"><AlertTriangle size={17}/><span>{message}</span><button onClick={onDismiss} aria-label="Kapat"><X size={16}/></button></div>:null;
const MarkdownText=({children})=>{
 // Text-only markdown emphasis; never HTML-inject AI content.
 const pieces=String(children||'').split(/(\*\*[^*]+\*\*)/g);
 return <div className="answer-text">{pieces.map((p,i)=>p.startsWith('**')&&p.endsWith('**')?<strong key={i}>{p.slice(2,-2)}</strong>:<span key={i}>{p}</span>)}</div>;
};
const ToolCard=({item})=><div className={'toolcall '+(item.status==='ok'?'tool-ok':'tool-error')}><div className="tool-top"><span>{item.status==='ok'?<CheckCircle2 size={15}/>:<AlertTriangle size={15}/>}</span><b>{item.tool}</b><small>{item.durationMs} ms</small></div><div className="tool-desc">{item.status==='ok'?(item.result?.written?.join(', ')||item.result?.url||'İşlem tamamlandı'):item.error||'Araç çalıştırılamadı'}</div></div>;

export default function App(){
 const [tab,setTab]=useState('spring'),[threads,setThreads]=useState([]),[projects,setProjects]=useState([]),[threadId,setThreadId]=useState(null),[projectId,setProjectId]=useState(null);
 const [msgs,setMsgs]=useState([]),[draft,setDraft]=useState(''),[engine,setEngine]=useState('auto'),[apply,setApply]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [search,setSearch]=useState(''),[showArchived,setShowArchived]=useState(false),[settings,setSettings]=useState({defaultEngine:'auto',historyLimit:10,theme:'dark'}),[settingSchema,setSettingSchema]=useState({fields:[]}),[logs,setLogs]=useState([]),[availableTools,setAvailableTools]=useState([]);
 const [name,setName]=useState(''),[slug,setSlug]=useState(''),[showCreate,setShowCreate]=useState(false),[mobileNav,setMobileNav]=useState(false),[previewKey,setPreviewKey]=useState(0),[testResult,setTestResult]=useState(null),[testing,setTesting]=useState(false);
 const [providers,setProviders]=useState([]),[mcpServers,setMcpServers]=useState([]),[a2aAgents,setA2aAgents]=useState([]),[skills,setSkills]=useState([]);
 const [provForm,setProvForm]=useState(emptyProv),[mcpForm,setMcpForm]=useState(emptyMcp),[a2aForm,setA2aForm]=useState(emptyA2a);
 const [ortakForm,setOrtakForm]=useState({url:'',sifre:''}),[testResults,setTestResults]=useState({}),[testBusy,setTestBusy]=useState('');
 const source=useRef(null),end=useRef(null),activeId=useRef(null);
 const [listening,setListening]=useState(false),[speakingId,setSpeakingId]=useState(null),[voices,setVoices]=useState([]);
 const [voicePrefs,setVoicePrefs]=useState(()=>{try{return {voiceURI:'',rate:1,pitch:1,autoRead:false,...JSON.parse(localStorage.getItem('spring-voice')||'{}')}}catch{return {voiceURI:'',rate:1,pitch:1,autoRead:false}}});
 const recogRef=useRef(null),prevStatusRef=useRef({}),voicePrefsRef=useRef(voicePrefs);voicePrefsRef.current=voicePrefs;
 const updateVoicePrefs=next=>{const v={...voicePrefsRef.current,...next};setVoicePrefs(v);try{localStorage.setItem('spring-voice',JSON.stringify(v))}catch{}};
 const lang=settings.language==='en'?'en':'tr';const tt=k=>I18N[lang][k]||I18N.tr[k]||k;
 const selectedProject=projects.find(p=>p.id===projectId),selectedThread=threads.find(t=>t.id===threadId);
 const fetchThreads=useCallback(async()=>{const [a,b]=await Promise.all([spring('threads?limit=100'),spring('threads?limit=100&archived=true')]);setThreads([...a.items,...b.items])},[]);
 const fetchProjects=useCallback(async()=>setProjects(await spring('projects')),[]);
 const loadMsgs=useCallback(async(id)=>{if(!id){setMsgs([]);return;}const x=await spring(`threads/${id}/messages?limit=100`);setMsgs(x.items);},[]);
 const fetchProviders=useCallback(async()=>setProviders(await spring('providers')),[]);
 const fetchSettingsAll=useCallback(async()=>{const [p,m,a,sk,st]=await Promise.all([spring('providers'),spring('mcp-servers'),spring('a2a-agents'),spring('skills'),spring('settings')]);setProviders(p);setMcpServers(m);setA2aAgents(a);setSkills(sk);setSettings(st);setOrtakForm({url:st.ortakHafizaUrl||'',sifre:''})},[]);
 const fetchLogs=useCallback(async()=>{const [l,t]=await Promise.all([router('tools/log?limit=100'),router('tools')]);setLogs(l.items);setAvailableTools(t)},[]);
 const closeStream=()=>{if(source.current){source.current.close();source.current=null;}};
 const listen=useCallback((tid,mid)=>{
   closeStream();activeId.current=mid;const es=new EventSource(`/api/spring/threads/${tid}/messages/${mid}/stream`);source.current=es;setBusy(true);
   es.addEventListener('status',ev=>{try{const d=JSON.parse(ev.data);setMsgs(old=>old.map(m=>m.id===mid?{...m,status:d.status}:m))}catch{}});
   es.addEventListener('delta',ev=>{try{const d=JSON.parse(ev.data);if(typeof d.text!=='string'||!Number.isInteger(d.offset))return;setMsgs(old=>old.map(m=>{if(m.id!==mid||['done','error','aborted'].includes(m.status))return m;const base=d.offset>0?Array.from(String(m.content||'')).slice(0,d.offset).join(''):'';return {...m,status:'streaming',content:base+d.text}}))}catch{}});
   es.addEventListener('message',ev=>{try{const d=JSON.parse(ev.data);setMsgs(old=>old.map(m=>m.id===mid?{...m,content:d.content,engineUsed:d.engineUsed,toolCalls:d.toolCalls}:m))}catch{}});
   es.addEventListener('done',()=>{es.close();if(source.current===es)source.current=null;activeId.current=null;setBusy(false);fetchThreads().catch(()=>{});loadMsgs(tid).catch(()=>{});});
   es.onerror=()=>{es.close();if(source.current===es)source.current=null;setBusy(false);setError('Akış bağlantısı kesildi. Sohbeti yenileyerek tekrar bağlanabilirsiniz.');};
 },[fetchThreads,loadMsgs]);
 useEffect(()=>{Promise.all([fetchThreads(),fetchProjects(),spring('settings'),spring('settings/schema'),fetchProviders()]).then(([a,b,c,d])=>{setSettingSchema(d);setSettings(c);setEngine(c.defaultEngine);document.documentElement.dataset.theme=c.theme}).catch(e=>setError(String(e.message)));return closeStream},[fetchThreads,fetchProjects]);
 useEffect(()=>{closeStream();if(!threadId){setMsgs([]);return;}loadMsgs(threadId).then(()=>{}).catch(e=>setError(String(e.message)));},[threadId,loadMsgs]);
 useEffect(()=>{if(!threadId||busy)return;const m=msgs.findLast(x=>x.role==='assistant'&&['pending','streaming'].includes(x.status));if(m&&activeId.current!==m.id)listen(threadId,m.id);},[msgs,threadId,busy,listen]);
 useEffect(()=>{end.current?.scrollIntoView({behavior:'smooth',block:'end'});},[msgs]);
 useEffect(()=>{if(tab==='settings')fetchSettingsAll().catch(e=>setError(e.message))},[tab,fetchSettingsAll]);
 useEffect(()=>{if(tab==='logs')fetchLogs().catch(e=>setError(e.message))},[tab,fetchLogs]);
 useEffect(()=>{if(!('speechSynthesis'in window))return;const load=()=>setVoices(window.speechSynthesis.getVoices());load();window.speechSynthesis.addEventListener('voiceschanged',load);return()=>window.speechSynthesis.removeEventListener('voiceschanged',load)},[]);
 useEffect(()=>()=>{try{window.speechSynthesis?.cancel()}catch{}try{recogRef.current?.abort()}catch{}},[]);
 useEffect(()=>{const prev=prevStatusRef.current;for(const m of msgs){const was=prev[m.id];prev[m.id]=m.status;
   if(m.role==='assistant'&&m.status==='done'&&was&&was!=='done'&&voicePrefsRef.current.autoRead&&m.content)speakText(m.content,m.id)}},[msgs]);
 const createThread=async(pid=projectId)=>{const t=await spring('threads',{method:'POST',body:JSON.stringify({projectId:pid||null})});await fetchThreads();setProjectId(pid);setThreadId(t.id);setTab('spring');setMobileNav(false);return t.id};
 const openProject=(p)=>{setProjectId(p.id);setThreadId(null);setTab('projects');setMobileNav(false);setTestResult(null)};
 const switchThread=(t)=>{setThreadId(t.id);setProjectId(t.projectId||null);setTab('spring');setMobileNav(false);};
 const createProject=async(ev)=>{ev.preventDefault();try{const p=await spring('projects',{method:'POST',body:JSON.stringify({name,slug:slug||slugify(name)})});await fetchProjects();setName('');setSlug('');setShowCreate(false);openProject(p);}catch(e){setError(e.message)}};
 const send=async(ev)=>{ev?.preventDefault();const text=draft.trim();if(!text||busy)return;setError('');setDraft('');setBusy(true);
   try {let tid=threadId;if(!tid||selectedThread?.projectId!==(projectId||null))tid=await createThread();
     const user={id:'temp-'+Date.now(),role:'user',content:text,status:'done',createdAt:new Date().toISOString()};setMsgs(old=>[...old,user]);
     const resp=await spring(`threads/${tid}/messages`,{method:'POST',body:JSON.stringify({content:text,engineOverride:engine,applyConfirmed:apply})});
     setMsgs(old=>[...old,{id:resp.messageId,role:'assistant',content:'',status:'pending',engineUsed:'none'}]);listen(tid,resp.messageId);
   }catch(e){setBusy(false);setError(e.message)}
 };
 const patchThread=async(t,field,value)=>{try{await spring(`threads/${t.id}`,{method:'PATCH',body:JSON.stringify({[field]:value})});await fetchThreads()}catch(e){setError(e.message)}};
 const deleteThread=async(t)=>{if(!confirm('Bu sohbeti arşiv yerine silmek istiyor musunuz?'))return;try{await spring(`threads/${t.id}`,{method:'DELETE',body:'{}'});if(threadId===t.id)setThreadId(null);await fetchThreads()}catch(e){setError(e.message)}};
 const patchMessage=async(m)=>{try{await spring(`threads/${threadId}/messages/${m.id}`,{method:'PATCH',body:JSON.stringify({favorite:!m.favorite})});await loadMsgs(threadId)}catch(e){setError(e.message)}};
 const continueChat=async()=>{if(!threadId||busy)return;setError('');setBusy(true);
   try{const resp=await spring(`threads/${threadId}/continue`,{method:'POST',body:JSON.stringify({content:'devam',engineOverride:engine,applyConfirmed:apply})});
     setMsgs(old=>[...old,{id:resp.messageId,role:'assistant',content:'',status:'pending',engineUsed:'none'}]);listen(threadId,resp.messageId);
   }catch(e){setBusy(false);setError(e.message)}};
 const abort=async()=>{const m=msgs.findLast(x=>x.role==='assistant'&&['pending','streaming'].includes(x.status));if(!m)return;try{await spring(`threads/${threadId}/messages/${m.id}/abort`,{method:'POST',body:'{}'});closeStream();setBusy(false);await loadMsgs(threadId)}catch(e){setError(e.message)}};
 const saveSettings=async(next)=>{try{const x=await spring('settings',{method:'PATCH',body:JSON.stringify(next)});setSettings(x);document.documentElement.dataset.theme=x.theme;if('defaultEngine'in next)setEngine(x.defaultEngine);}catch(e){setError(e.message)}};
 const stopSpeaking=()=>{try{window.speechSynthesis?.cancel()}catch{}setSpeakingId(null)};
 const speakText=(text,id='manual')=>{if(!('speechSynthesis'in window)){setError(lang==='en'?'This browser does not support text-to-speech.':'Bu tarayıcı metni sese çevirmeyi desteklemiyor.');return;}
   const clean=String(text||'').replace(/```[\s\S]*?```/g,' ').replace(/[*_`#>]/g,'').replace(/\s+/g,' ').trim();if(!clean)return;
   stopSpeaking();const prefs=voicePrefsRef.current;const chunks=clean.match(/[^.!?…]+[.!?…]*/g)||[clean];const parts=[];let buf='';
   for(const c of chunks){if((buf+c).length>220&&buf){parts.push(buf);buf=c}else buf+=c}if(buf)parts.push(buf);
   setSpeakingId(id);parts.forEach((part,i)=>{const u=new SpeechSynthesisUtterance(part);u.lang=lang==='en'?'en-US':'tr-TR';u.rate=prefs.rate;u.pitch=prefs.pitch;
     const v=voices.find(x=>x.voiceURI===prefs.voiceURI);if(v)u.voice=v;
     if(i===parts.length-1){u.onend=()=>setSpeakingId(cur=>cur===id?null:cur);u.onerror=()=>setSpeakingId(cur=>cur===id?null:cur)}
     window.speechSynthesis.speak(u)});};
 const toggleMic=()=>{if(listening){recogRef.current?.stop();return;}
   const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
   if(!SR){setError(tt('micUnsupported'));return;}
   const rec=new SR();rec.lang=lang==='en'?'en-US':'tr-TR';rec.interimResults=true;rec.continuous=true;
   rec.onresult=ev=>{let finalText='';for(let i=ev.resultIndex;i<ev.results.length;i++){if(ev.results[i].isFinal)finalText+=ev.results[i][0].transcript}
     if(finalText.trim())setDraft(d=>(d?d.replace(/\s+$/,'')+' ':'')+finalText.trim())};
   rec.onerror=ev=>{setListening(false);if(ev.error==='not-allowed'||ev.error==='service-not-allowed')setError(tt('micDenied'));else if(ev.error!=='aborted')setError((lang==='en'?'Microphone error: ':'Mikrofon hatası: ')+ev.error)};
   rec.onend=()=>setListening(false);recogRef.current=rec;
   try{rec.start();setListening(true)}catch(e){setError(String(e.message||e))}};
 const refreshKind=async(kind)=>{if(kind==='providers')await fetchProviders();else if(kind==='mcp-servers')setMcpServers(await spring('mcp-servers'));else setA2aAgents(await spring('a2a-agents'))};
 const saveItem=async(kind,form,reset)=>{try{const {id,...body}=form;await spring(id?`${kind}/${id}`:kind,{method:id?'PATCH':'POST',body:JSON.stringify(body)});reset();await refreshKind(kind)}catch(e){setError(e.message)}};
 const saveProvider=ev=>{ev.preventDefault();saveItem('providers',provForm,()=>setProvForm(emptyProv))};
 const saveMcp=ev=>{ev.preventDefault();saveItem('mcp-servers',mcpForm,()=>setMcpForm(emptyMcp))};
 const saveA2a=ev=>{ev.preventDefault();saveItem('a2a-agents',a2aForm,()=>setA2aForm(emptyA2a))};
 const toggleItem=async(kind,item,enabled)=>{try{const {id,apiKeyMasked,apiKeySet,createdAt,updatedAt,...body}=item;await spring(`${kind}/${id}`,{method:'PATCH',body:JSON.stringify({...body,enabled,...(kind==='providers'?{apiKey:null}:{})})});await refreshKind(kind)}catch(e){setError(e.message)}};
 const deleteItem=async(kind,item)=>{if(!confirm(item.name+' silinsin mi?'))return;try{await spring(`${kind}/${item.id}`,{method:'DELETE',body:'{}'});await refreshKind(kind)}catch(e){setError(e.message)}};
 const testItem=async(kind,item)=>{setTestBusy(item.id);try{const r=await spring(`${kind}/${item.id}/test`,{method:'POST',body:'{}'});setTestResults(x=>({...x,[item.id]:r}))}catch(e){setTestResults(x=>({...x,[item.id]:{ok:false,detail:e.message}}))}finally{setTestBusy('')}};
 const testDraft=async(kind,form)=>{const key=kind==='providers'?'draft-prov':'draft-'+kind;setTestBusy(key);try{const {id,...body}=form;const r=await spring(`${kind}/test`,{method:'POST',body:JSON.stringify(body)});setTestResults(x=>({...x,[key]:r}))}catch(e){setTestResults(x=>({...x,[key]:{ok:false,detail:e.message}}))}finally{setTestBusy('')}};
 const clearHistory=async()=>{if(!confirm('Tüm konuşma geçmişi kalıcı silinsin mi? Projeler kalacak.'))return;try{const r=await spring('threads',{method:'DELETE',body:'{}'});setThreadId(null);setMsgs([]);await fetchThreads();alert(r.deletedThreads+' sohbet silindi')}catch(e){setError(e.message)}};
 const saveOrtak=async ev=>{ev.preventDefault();const next={ortakHafizaUrl:ortakForm.url};if(ortakForm.sifre)next.ortakHafizaSifre=ortakForm.sifre;await saveSettings(next);setOrtakForm({...ortakForm,sifre:''})};
 const engineLabel=v=>v==='nvidia'?'NVIDIA':v==='cloud'?'Bulut':v==='local'?'Yerel':v&&v.startsWith('provider:')?(providers.find(p=>'provider:'+p.id===v)?.name||'Sağlayıcı'):'Otomatik';
 const testSite=async()=>{if(!selectedProject)return;setTesting(true);setTestResult(null);try{const r=await router('execute',{method:'POST',body:JSON.stringify({calls:[{tool:'browser.test-site',params:{projectName:selectedProject.slug}}],source:'web-ui'})});setTestResult(r.results[0]);}catch(e){setError(e.message)}finally{setTesting(false)}};
 const visibleThreads=threads.filter(t=>t.archived===showArchived&&t.title.toLowerCase().includes(search.toLowerCase()));
 const headings=['Bugün','Dün','Önceki'];
 return <div className="shell">
  <aside className={'sidebar '+(mobileNav?'mobile-open':'')}>
    <div className="brand"><div className="brand-icon"><Sparkles size={22} strokeWidth={2.3}/></div><div><strong>spring<span className="brand-period">.</span></strong><small>AI SITE FACTORY</small></div><button className="nav-mobile-close" onClick={()=>setMobileNav(false)}><X/></button></div>
    <button className="create-chat" onClick={()=>createThread().catch(e=>setError(e.message))}><Plus size={19}/> {tt('newChat')} <span>⌘ K</span></button>
    <div className="sidebar-title">{tt('workspace')}</div>
    <nav className="main-nav" aria-label="Ana menü">
      <button className={tab==='spring'?'selected':''} onClick={()=>{setTab('spring');setMobileNav(false)}}><MessageSquare size={18}/> Spring <ChevronRight size={14}/></button>
      <button className={tab==='projects'?'selected':''} onClick={()=>{setTab('projects');setMobileNav(false)}}><FolderKanban size={18}/> {tt('projects')} <span>{projects.length}</span></button>
      <button className={tab==='logs'?'selected':''} onClick={()=>{setTab('logs');setMobileNav(false)}}><ScrollText size={18}/> {tt('logs')}</button>
      <button className={tab==='settings'?'selected':''} onClick={()=>{setTab('settings');setMobileNav(false)}}><Settings size={18}/> {tt('settings')}</button>
    </nav>
    <div className="sidebar-subtitle"><span>{showArchived?tt('archived'):tt('recent')}</span><button onClick={()=>setShowArchived(x=>!x)} title={showArchived?'Aktif sohbetler':'Arşivlenmiş sohbetler'} aria-label="Arşiv görünümünü değiştir"><Archive size={16}/></button></div>
    <div className="searchbox"><Search size={15}/><input aria-label="Sohbet ara" placeholder={tt('search')} value={search} onChange={e=>setSearch(e.target.value)}/></div>
    <div className="conversation-list">
      {headings.map(h=>{const entries=visibleThreads.filter(t=>dayOf(t.updatedAt)===h);return entries.length?<div className="date-group" key={h}><div className="date-label">{h}</div>{entries.map(t=><div className={'thread '+(threadId===t.id?'thread-active':'')} key={t.id}>
        <button className="thread-main" onClick={()=>switchThread(t)} title={t.title}><MessageSquare size={15}/><span>{t.title}</span>{t.pinned&&<Pin size={12}/>}</button>
        <div className="thread-tools"><button title={t.pinned?'Sabiti kaldır':'Sabitle'} onClick={()=>patchThread(t,'pinned',!t.pinned)}><Pin size={13}/></button><button title={t.archived?"Arşivden çıkar":"Arşivle"} onClick={()=>patchThread(t,'archived',!t.archived)}><Archive size={13}/></button><button title="Sil" onClick={()=>deleteThread(t)}><Trash2 size={13}/></button></div></div>)}</div>:null})}
      {visibleThreads.length===0&&<div className="empty-list">{tt('noChat')}</div>}
    </div>
    <div className="sidebar-bottom"><div className="local-dot"/><div><b>{tt('localWs')}</b><small>{tt('singleUser')}</small></div><ShieldCheck size={17}/></div>
  </aside>
  <div className="main-space">
    <header className="topbar"><div className="crumb"><button className="mobile-toggle" onClick={()=>setMobileNav(true)} aria-label="Menüyü aç"><Menu/></button><span>Workspace</span><ChevronRight size={15}/><strong>{tab==='spring'?'Spring':tab==='projects'?'Projeler':tab==='logs'?'Araç kayıtları':'Ayarlar'}</strong></div><div className="header-right"><div className="lang-switch" role="group" aria-label="Dil / Language"><button type="button" className={lang==='tr'?'active':''} aria-pressed={lang==='tr'} onClick={()=>saveSettings({language:'tr'})}>TR</button><button type="button" className={lang==='en'?'active':''} aria-pressed={lang==='en'} onClick={()=>saveSettings({language:'en'})}>EN</button></div><span className="status-dot"/> {tt('localServer')} <div className="avatar">S</div></div></header>
    <Notice message={error} onDismiss={()=>setError('')}/>
    {tab==='spring'&&<div className="chat-page">
      <div className="conversation-heading"><div><span className="eyebrow"><Sparkles size={14}/> AI ASSISTANT</span><h2>{selectedThread?.title||tt('start')}</h2><p>{selectedProject?`Proje: ${selectedProject.name}`:tt('tagline')}</p></div><div className="engine-tag"><span className="status-dot"/> {engineLabel(engine)}</div></div>
      <div className="chat-scroll"><div className="messages-wrap">{msgs.length===0?<div className="welcome"><div className="welcome-symbol"><Sparkles size={28}/></div><span>HAYAL ET. TASARLA. ÜRET.</span><h1>{tt('today')} <em>{tt('create')}</em></h1><p>{tt('welcomeSub')}</p><div className="suggestions">{['Minimal portfolyo sitesi tasarla','Modern restoran sitesi oluştur','SaaS landing page planla'].map(s=><button key={s} onClick={()=>setDraft(s)}><Layers size={17}/>{s}<ArrowUpRight size={14}/></button>)}</div></div>:msgs.filter(m=>m.role!=='system'&&m.role!=='tool').map(m=><div key={m.id} className={'msg-row '+(m.role==='user'?'user-row':'assistant-row')}><div className="msg-avatar">{m.role==='user'?'U':<Sparkles size={17}/>}</div><div className="msg-main"><div className="msg-meta"><b>{m.role==='user'?tt('you'):'Spring'}</b><span>{fmt(m.createdAt)}</span>{m.engineUsed&&m.engineUsed!=='none'&&<i>{engineLabel(m.engineUsed)}</i>}{(m.tokensIn||m.tokensOut)?<span title="Token kullanımı (giriş/çıkış)">{m.tokensIn||0}→{m.tokensOut||0} token</span>:null}{(m.tokensIn||m.tokensOut)?<span title="Token kullanımı (giriş/çıkış)">{m.tokensIn||0}→{m.tokensOut||0} token</span>:null}</div><div className={'msg-content '+(m.role==='user'?'user-content':'')}>
                      {m.content?<MarkdownText>{m.content}</MarkdownText>:<span className="pending"><LoaderCircle size={16} className="spin"/> Yanıt hazırlanıyor…</span>}
                      {(m.toolCalls||[]).map((x,i)=><ToolCard key={i} item={x}/>)}
                    </div>{m.role==='assistant'&&m.status==='done'&&<div className="message-actions"><button onClick={()=>navigator.clipboard.writeText(m.content)} title="Kopyala"><Copy size={14}/></button>{speakingId===m.id?<button onClick={stopSpeaking} title={tt('stopSpeaking')}><VolumeX size={14}/> {tt('stopSpeaking')}</button>:<button onClick={()=>speakText(m.content,m.id)} title={tt('speak')}><Volume2 size={14}/></button>}<button onClick={()=>patchMessage(m)} title="Favori"><Heart size={14} fill={m.favorite?'currentColor':'none'}/></button><button title="Yeniden üret" onClick={()=>{const ix=msgs.findIndex(x=>x.id===m.id);const prior=msgs.slice(0,ix).findLast(x=>x.role==='user');if(prior)setDraft(prior.content)}}><RefreshCcw size={14}/></button><button disabled={busy} title="Kaldığı yerden devam et" onClick={continueChat}><Play size={14}/> {tt('continue')}</button><button disabled={!selectedProject} title={selectedProject?'Projeye uygulamak için tekrar onaylayın':'Önce proje seçin'} onClick={()=>{const ix=msgs.findIndex(x=>x.id===m.id);const prior=msgs.slice(0,ix).findLast(x=>x.role==='user');setDraft(prior?.content||m.content);setApply(true)}}><FolderKanban size={14}/> Projeye uygula</button></div>}</div></div>)}<div ref={end}/></div></div>
      {msgs.some(m=>m.role==='assistant')&&!busy&&<div className="continue-row"><button className="outlined-btn" onClick={continueChat}><Play size={15}/> {tt('continue')}</button></div>}
      {speakingId&&<div className="speaking-bar" role="status"><Volume2 size={16}/><span>{tt('speaking')}</span><button type="button" className="speaking-stop" onClick={stopSpeaking}><Square size={14}/> {tt('stopSpeaking')}</button></div>}
      <div className="compose-wrap"><form onSubmit={send} className="composer"><textarea value={draft} onChange={e=>setDraft(e.target.value)} placeholder={selectedProject?'Projeniz için ne oluşturalım?':tt('placeholder')} rows={2} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send(e)}}} aria-label="Spring mesajı"/>
        <div className="compose-controls"><div className="compose-left"><label className="engine-select"><Sparkles size={15}/><select aria-label="Model motoru" value={engine} onChange={e=>setEngine(e.target.value)}><option value="auto">{tt('auto')}</option><option value="local">{tt('localDemo')}</option><option value="cloud">DeepSeek</option><option value="nvidia">NVIDIA Nemotron</option>{providers.filter(p=>p.enabled).map(p=><option key={p.id} value={"provider:"+p.id}>{p.name} • {p.model}</option>)}</select><ChevronDown size={14}/></label>{selectedProject&&<label className="apply-check"><input type="checkbox" checked={apply} onChange={e=>setApply(e.target.checked)}/><span>Dosyaları projeye yaz</span></label>}</div><div className="compose-right"><button type="button" className={'mic-button '+(listening?'listening':'')} onClick={toggleMic} title={listening?tt('micStop'):tt('mic')} aria-label={listening?tt('micStop'):tt('mic')} aria-pressed={listening}>{listening?<MicOff size={19}/>:<Mic size={19}/>}</button>{listening&&<span className="listening-label">{tt('listening')}</span>}{busy?<button className="send-button stop" onClick={abort} type="button" title="Durdur"><Square size={18}/></button>:<button className="send-button" disabled={!draft.trim()} type="submit" title="Gönder"><ArrowUpRight size={23}/></button>}</div></div></form><p className="compose-note">{tt('note')}</p></div>
    </div>}
    {tab==='projects'&&<div className="inner-page"><div className="page-title-row"><div><span className="eyebrow"><FolderKanban size={14}/> WORKSPACE</span><h1>{tt('myProjects')}<span className="accent">.</span></h1><p>Fikirlerinizin gerçeğe dönüştüğü yer.</p></div><button className="primary-btn" onClick={()=>setShowCreate(true)}><Plus size={17}/> {tt('newProject')}</button></div>
      {showCreate&&<form className="create-project-panel" onSubmit={createProject}><div className="field"><label>Proje adı</label><input autoFocus required placeholder="Örn. Studio Portfolio" value={name} onChange={e=>{setName(e.target.value);setSlug(slugify(e.target.value))}}/></div><div className="field"><label>Klasör adı</label><input required pattern="[a-zA-Z0-9][a-zA-Z0-9._-]*" value={slug} onChange={e=>setSlug(e.target.value)}/></div><button className="primary-btn" type="submit">Oluştur</button><button type="button" className="ghost-btn" onClick={()=>setShowCreate(false)}>Vazgeç</button></form>}
      {projects.length===0?<div className="no-projects"><FolderKanban size={38}/><h2>İlk projenizi oluşturun</h2><p>Web sitelerinizi düzenli bir çalışma alanında üretin ve test edin.</p><button onClick={()=>setShowCreate(true)}>+ Proje oluştur</button></div>:<div className="projects-grid">{projects.map(p=><button key={p.id} onClick={()=>openProject(p)} className={'project-card '+(projectId===p.id?'active-project':'')}><div className="project-art"><Globe size={38}/><span><ArrowUpRight size={19}/></span></div><div className="project-data"><h3>{p.name}</h3><p>/{p.slug}</p><div><span><span className="status-dot"/> Yerel proje</span><span>{new Date(p.updatedAt).toLocaleDateString('tr-TR')}</span></div></div></button>)}</div>}
      {selectedProject&&<section className="project-details"><div className="project-detail-head"><div><span>AKTİF PROJE</span><h2>{selectedProject.name}</h2><p>/data/ai-sites/{selectedProject.slug}/</p></div><button className="primary-btn" onClick={()=>createThread(selectedProject.id).catch(e=>setError(e.message))}><MessageSquare size={16}/> Spring ile oluştur</button></div><div className="preview-bar"><div><Monitor size={17}/> Canlı önizleme <span>localhost:7070</span></div><div><button onClick={()=>{setPreviewKey(n=>n+1);setTestResult(null)}}><RefreshCcw size={15}/> Yenile</button><button disabled={testing} onClick={testSite}>{testing?<LoaderCircle className="spin" size={16}/>:<Play size={16}/>} Siteyi test et</button><a target="_blank" rel="noreferrer" href={`http://localhost:7070/preview/${selectedProject.slug}/index.html`}><ExternalLink size={16}/> Yeni sekme</a></div></div><div className="preview-frame"><iframe title="Proje önizlemesi" key={`${selectedProject.id}-${previewKey}`} sandbox="allow-scripts" src={`http://localhost:7070/preview/${selectedProject.slug}/index.html`}/></div>{testResult&&<div className={'test-result '+(testResult.status==='ok'&&testResult.result?.ok?'pass':'fail')}><b>{testResult.status==='ok'&&testResult.result?.ok?'Tarayıcı testi başarılı':'Tarayıcı testi sorun bildirdi'}</b><code>{JSON.stringify(testResult.result||testResult.error,null,2)}</code></div>}</section>}
    </div>}
    {tab==='logs'&&<div className="inner-page"><div className="page-title-row"><div><span className="eyebrow"><ScrollText size={14}/> OBSERVABILITY</span><h1>Araç kayıtları<span className="accent">.</span></h1><p>Son 30 günlük işlemleri ve araç durumlarını inceleyin.</p></div><button className="outlined-btn" onClick={()=>fetchLogs().catch(e=>setError(e.message))}><RefreshCcw size={16}/> Yenile</button></div><div className="metric-row"><div><span>Kaydedilen çağrılar</span><b>{logs.length}</b></div><div><span>Başarılı işlemler</span><b>{logs.filter(l=>l.status==='ok').length}</b></div><div><span>Kayıtlı araçlar</span><b>{availableTools.length}</b></div></div><div className="panel"><h3>İşlem geçmişi</h3><div className="table-overflow"><table><thead><tr><th>Tarih</th><th>Araç</th><th>Kaynak</th><th>Durum</th><th>Süre</th></tr></thead><tbody>{logs.map(l=><tr key={l.id}><td>{new Date(l.timestamp).toLocaleString('tr-TR')}</td><td><code>{l.tool}</code></td><td>{l.source}</td><td><span className={'small-badge '+(l.status==='ok'?'badge-good':'badge-bad')}>{l.status}</span></td><td>{l.durationMs} ms</td></tr>)}{!logs.length&&<tr><td colSpan="5">Henüz araç kaydı bulunamadı.</td></tr>}</tbody></table></div></div><div className="panel"><h3>Yüklü araçlar</h3><div className="tools-grid">{availableTools.map(t=><div key={t.name}><b>{t.name}</b><p>{t.description}</p></div>)}</div></div></div>}
    {tab==='settings'&&<div className="inner-page settings-page"><div className="page-title-row"><div><span className="eyebrow"><Settings size={14}/> PREFERENCES</span><h1>{tt('settings')}<span className="accent">.</span></h1><p>{tt('settingsSub')}</p></div></div>
    <div className="panel"><h3>{tt('providers')}</h3>
      <div className="template-row">{TEMPLATES.map(t=><button key={t.name} className="outlined-btn" onClick={()=>setProvForm({...t,id:null,apiKey:'',enabled:true})}>+ {t.name}</button>)}</div>
      {providers.map(p=><div className="provider-card" key={p.id}><div className="provider-main"><b>{p.name}</b>{settings.activeProviderId===p.id&&<span className="small-badge badge-good">aktif model</span>}<span className={'small-badge '+(p.enabled?'badge-good':'badge-bad')}>{p.enabled?'açık':'pasif'}</span>
        <p>{p.model} • {p.baseUrl}</p><p>Anahtar: {p.apiKeySet?p.apiKeyMasked:'yok'}</p></div>
        <div className="provider-actions">
          <label className="switch-label"><input type="checkbox" checked={p.enabled} onChange={e=>toggleItem('providers',p,e.target.checked)}/> Aktif</label>
          <button className="outlined-btn" onClick={()=>{saveSettings({activeProviderId:p.id});setEngine('provider:'+p.id)}}>Aktif yap</button>
          <button className="outlined-btn" disabled={testBusy===p.id} onClick={()=>testItem('providers',p)}>Test et</button>
          <button className="outlined-btn" onClick={()=>setProvForm({id:p.id,name:p.name,baseUrl:p.baseUrl,model:p.model,apiKey:'',enabled:p.enabled})}>Düzenle</button>
          <button className="outlined-btn danger" onClick={()=>deleteItem('providers',p)}>Sil</button>
        </div>{testResults[p.id]&&<p className={'test-line '+(testResults[p.id].ok?'ok':'bad')}>{testResults[p.id].detail}</p>}</div>)}
      {providers.length===0&&<p className="muted-note">Henüz sağlayıcı yok. Yukarıdan hazır şablon seç veya formu doldur.</p>}
      <form className="provider-form" onSubmit={saveProvider}>
        <div className="field"><label>Ad</label><input required value={provForm.name} onChange={e=>setProvForm({...provForm,name:e.target.value})} placeholder="Örn. NVIDIA"/></div>
        <div className="field"><label>Base URL</label><input required value={provForm.baseUrl} onChange={e=>setProvForm({...provForm,baseUrl:e.target.value})} placeholder="https://integrate.api.nvidia.com/v1"/></div>
        <div className="field"><label>Model adı</label><input required value={provForm.model} onChange={e=>setProvForm({...provForm,model:e.target.value})} placeholder="nvidia/nemotron-3-ultra-550b-a55b"/></div>
        <div className="field"><label>API anahtarı {provForm.id?'(boş bırakırsan eski kalır)':''}</label><input type="password" autoComplete="off" value={provForm.apiKey} onChange={e=>setProvForm({...provForm,apiKey:e.target.value})} placeholder="••••••••"/></div>
        <label className="switch-label"><input type="checkbox" checked={provForm.enabled} onChange={e=>setProvForm({...provForm,enabled:e.target.checked})}/> Aktif</label>
        <button className="primary-btn" type="submit">{provForm.id?'Kaydet':'Sağlayıcı ekle'}</button>
        <button className="outlined-btn" type="button" disabled={testBusy==='draft-prov'} onClick={()=>testDraft('providers',provForm)}>Bağlantıyı test et</button>
        {provForm.id&&<button className="ghost-btn" type="button" onClick={()=>setProvForm(emptyProv)}>Vazgeç</button>}
      </form>{testResults['draft-prov']&&<p className={'test-line '+(testResults['draft-prov'].ok?'ok':'bad')}>{testResults['draft-prov'].detail}</p>}
    </div>
    <div className="panel"><h3>MCP sunucuları</h3>
      {mcpServers.map(p=><div className="provider-card" key={p.id}><div className="provider-main"><b>{p.name}</b><span className={'small-badge '+(p.enabled?'badge-good':'badge-bad')}>{p.enabled?'aktif':'pasif'}</span>
        <p>{p.transport==='http'?p.url:p.command}</p></div>
        <div className="provider-actions"><label className="switch-label"><input type="checkbox" checked={p.enabled} onChange={e=>toggleItem('mcp-servers',p,e.target.checked)}/> Aktif</label>
        <button className="outlined-btn" disabled={testBusy===p.id} onClick={()=>testItem('mcp-servers',p)}>Test et</button>
        <button className="outlined-btn" onClick={()=>setMcpForm({...p})}>Düzenle</button>
        <button className="outlined-btn danger" onClick={()=>deleteItem('mcp-servers',p)}>Sil</button></div>
        {testResults[p.id]&&<p className={'test-line '+(testResults[p.id].ok?'ok':'bad')}>{testResults[p.id].detail}</p>}</div>)}
      {mcpServers.length===0&&<p className="muted-note">Henüz MCP sunucusu yok.</p>}
      <form className="provider-form" onSubmit={saveMcp}>
        <div className="field"><label>Ad</label><input required value={mcpForm.name} onChange={e=>setMcpForm({...mcpForm,name:e.target.value})}/></div>
        <div className="field"><label>Tür</label><select value={mcpForm.transport} onChange={e=>setMcpForm({...mcpForm,transport:e.target.value})}><option value="http">HTTP (URL)</option><option value="stdio">stdio (komut)</option></select></div>
        {mcpForm.transport==='http'
          ?<div className="field"><label>URL</label><input required value={mcpForm.url} onChange={e=>setMcpForm({...mcpForm,url:e.target.value})} placeholder="http://127.0.0.1:8795/mcp"/></div>
          :<div className="field"><label>Komut</label><input required value={mcpForm.command} onChange={e=>setMcpForm({...mcpForm,command:e.target.value})} placeholder="npx -y @modelcontextprotocol/server-..."/></div>}
        <label className="switch-label"><input type="checkbox" checked={mcpForm.enabled} onChange={e=>setMcpForm({...mcpForm,enabled:e.target.checked})}/> Aktif</label>
        <button className="primary-btn" type="submit">{mcpForm.id?'Kaydet':'MCP ekle'}</button>
        <button className="outlined-btn" type="button" onClick={()=>testDraft('mcp-servers',mcpForm)}>Test et</button>
        {mcpForm.id&&<button className="ghost-btn" type="button" onClick={()=>setMcpForm(emptyMcp)}>Vazgeç</button>}
      </form>{testResults['draft-mcp-servers']&&<p className={'test-line '+(testResults['draft-mcp-servers'].ok?'ok':'bad')}>{testResults['draft-mcp-servers'].detail}</p>}
    </div>
    <div className="panel"><h3>A2A ajanları</h3>
      {a2aAgents.map(p=><div className="provider-card" key={p.id}><div className="provider-main"><b>{p.name}</b><span className={'small-badge '+(p.enabled?'badge-good':'badge-bad')}>{p.enabled?'aktif':'pasif'}</span>
        <p>{p.url}</p></div>
        <div className="provider-actions"><label className="switch-label"><input type="checkbox" checked={p.enabled} onChange={e=>toggleItem('a2a-agents',p,e.target.checked)}/> Aktif</label>
        <button className="outlined-btn" disabled={testBusy===p.id} onClick={()=>testItem('a2a-agents',p)}>Test et</button>
        <button className="outlined-btn" onClick={()=>setA2aForm({...p})}>Düzenle</button>
        <button className="outlined-btn danger" onClick={()=>deleteItem('a2a-agents',p)}>Sil</button></div>
        {testResults[p.id]&&<p className={'test-line '+(testResults[p.id].ok?'ok':'bad')}>{testResults[p.id].detail}</p>}</div>)}
      {a2aAgents.length===0&&<p className="muted-note">Henüz A2A ajanı yok.</p>}
      <form className="provider-form" onSubmit={saveA2a}>
        <div className="field"><label>Ad</label><input required value={a2aForm.name} onChange={e=>setA2aForm({...a2aForm,name:e.target.value})}/></div>
        <div className="field"><label>URL</label><input required value={a2aForm.url} onChange={e=>setA2aForm({...a2aForm,url:e.target.value})} placeholder="http://127.0.0.1:9000"/></div>
        <label className="switch-label"><input type="checkbox" checked={a2aForm.enabled} onChange={e=>setA2aForm({...a2aForm,enabled:e.target.checked})}/> Aktif</label>
        <button className="primary-btn" type="submit">{a2aForm.id?'Kaydet':'A2A ajanı ekle'}</button>
        <button className="outlined-btn" type="button" onClick={()=>testDraft('a2a-agents',a2aForm)}>Test et</button>
        {a2aForm.id&&<button className="ghost-btn" type="button" onClick={()=>setA2aForm(emptyA2a)}>Vazgeç</button>}
      </form>{testResults['draft-a2a-agents']&&<p className={'test-line '+(testResults['draft-a2a-agents'].ok?'ok':'bad')}>{testResults['draft-a2a-agents'].detail}</p>}
    </div>
    <div className="panel"><h3>{tt('workspaceSettings')}</h3>{settingSchema.fields.map(field=><div className="setting-row" key={field.key}><div><b>{field.label}</b><p>{field.description}</p></div><select aria-label={field.label} value={settings[field.key]} onChange={e=>saveSettings({[field.key]:(field.type==='integer'||field.type==='float')?Number(e.target.value):e.target.value})}>{field.options.map(opt=><option key={opt.value} value={opt.value}>{opt.label}</option>)}</select></div>)}
      <div className="setting-row"><div><b>Skill'ler</b><p>Manuel modda sadece işaretlediklerin kullanılır.</p></div>
      <div className="skill-checks">{skills.map(sk=><label key={sk.slug} className="switch-label"><input type="checkbox" checked={(settings.enabledSkills||[]).includes(sk.slug)} onChange={e=>{const cur=settings.enabledSkills||[];saveSettings({enabledSkills:e.target.checked?[...cur,sk.slug]:cur.filter(x=>x!==sk.slug)})}}/> {sk.name}</label>)}</div></div>
    </div>
    <div className="panel"><h3>{tt('voice')}</h3>
      <div className="setting-row"><div><b>{tt('voiceSelect')}</b><p>{tt('voiceNote')}</p></div>
        <select aria-label={tt('voiceSelect')} value={voicePrefs.voiceURI} onChange={e=>updateVoicePrefs({voiceURI:e.target.value})}>
          <option value="">{tt('voiceDefault')}</option>
          {[...voices].sort((a,b)=>((b.lang||'').startsWith(lang)?1:0)-((a.lang||'').startsWith(lang)?1:0)).map(v=><option key={v.voiceURI} value={v.voiceURI}>{v.name} ({v.lang})</option>)}
        </select></div>
      <div className="setting-row"><div><b>{tt('rate')}</b><p>{voicePrefs.rate.toFixed(1)}x</p></div>
        <input type="range" min="0.5" max="2" step="0.1" aria-label={tt('rate')} value={voicePrefs.rate} onChange={e=>updateVoicePrefs({rate:Number(e.target.value)})}/></div>
      <div className="setting-row"><div><b>{tt('pitch')}</b><p>{voicePrefs.pitch.toFixed(1)}</p></div>
        <input type="range" min="0" max="2" step="0.1" aria-label={tt('pitch')} value={voicePrefs.pitch} onChange={e=>updateVoicePrefs({pitch:Number(e.target.value)})}/></div>
      <div className="setting-row"><div><b>{tt('autoRead')}</b></div>
        <label className="switch-label"><input type="checkbox" checked={voicePrefs.autoRead} onChange={e=>updateVoicePrefs({autoRead:e.target.checked})}/> {tt('autoRead')}</label></div>
      <div className="setting-row"><div><b>{tt('micLang')}</b><p>{tt('micLangNote')}</p></div>
        <div className="lang-switch" role="group" aria-label={tt('micLang')}><button type="button" className={lang==='tr'?'active':''} aria-pressed={lang==='tr'} onClick={()=>saveSettings({language:'tr'})}>TR</button><button type="button" className={lang==='en'?'active':''} aria-pressed={lang==='en'} onClick={()=>saveSettings({language:'en'})}>EN</button></div></div>
      <div className="voice-test-row"><button type="button" className="outlined-btn" onClick={()=>speakText(lang==='en'?'Hello, this is the Spring voice test.':'Merhaba, bu Spring ses denemesidir.','test')}><Volume2 size={15}/> {tt('testVoice')}</button>
      {speakingId&&<button type="button" className="outlined-btn danger" onClick={stopSpeaking}><Square size={14}/> {tt('stopSpeaking')}</button>}</div>
    </div>
    <div className="panel"><h3>Ortak Hafıza</h3>
      <form className="provider-form" onSubmit={saveOrtak}>
        <div className="field"><label>Adres</label><input value={ortakForm.url} onChange={e=>setOrtakForm({...ortakForm,url:e.target.value})} placeholder="http://host.docker.internal:8795"/></div>
        <div className="field"><label>Panel şifresi {settings.ortakHafizaSifreSet?`(kayıtlı: ${settings.ortakHafizaSifreMasked}, boş bırakırsan kalır)`:''}</label><input type="password" autoComplete="off" value={ortakForm.sifre} onChange={e=>setOrtakForm({...ortakForm,sifre:e.target.value})} placeholder="••••••••"/></div>
        <button className="primary-btn" type="submit">Kaydet</button>
      </form>
    </div>
    <div className="panel"><h3>{tt('history')}</h3><p className="muted-note">Eski sohbetler kalıcı silinir; projeler ve ai-sites kalır.</p><button className="outlined-btn danger" onClick={clearHistory}><Trash2 size={15}/> {tt('clearHistory')}</button></div>
    <div className="panel safety-panel"><ShieldCheck size={24}/><div><b>Yerel öncelikli mimari</b><p>API anahtarları yalnızca sunucuda, maskeli gösterilir ve git'e girmez. Bulut modeli seçilirse veri o sağlayıcıya gönderilir. Servisler yalnızca 127.0.0.1 üzerinde dinler.</p></div></div></div>}
  </div>
 </div>
}
