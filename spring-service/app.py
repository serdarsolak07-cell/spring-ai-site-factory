"""Spring: persistent single-user chat, projects, SSE, and settings API.
The desktop-safe /spring routes require X-Spring-Key; /internal requires X-Internal-Key.
"""
import asyncio
import datetime as dt
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import shlex
import subprocess
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Header, Request, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Spring Chat", docs_url=None, redoc_url=None)
SPRING_KEY = os.environ.get("SPRING_KEY", "")
INTERNAL_KEY = os.environ.get("INTERNAL_KEY", "")
N8N_WEBHOOK = os.environ.get("N8N_WEBHOOK", "http://n8n:5678/webhook/spring-message")
DB = Path(os.environ.get("DATABASE_PATH", "/tmp/spring.sqlite3"))
SLUG = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
VALID_ENGINES = {"auto", "local", "cloud", "nvidia"}


def check_key(x_spring_key: str | None = Header(default=None)):
    if not SPRING_KEY or x_spring_key != SPRING_KEY:
        raise HTTPException(401, "Invalid Spring key")


def check_internal(x_internal_key: str | None = Header(default=None)):
    if not INTERNAL_KEY or x_internal_key != INTERNAL_KEY:
        raise HTTPException(401, "Invalid internal key")


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def new_id():
    return str(uuid.uuid4())


def normalized(s: str):
    return "".join(x for x in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(x))


@contextmanager
def conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=20, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=15000")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
          CREATE TABLE IF NOT EXISTS chat_threads(
            id TEXT PRIMARY KEY, title TEXT NOT NULL, titleSource TEXT NOT NULL DEFAULT 'auto',
            projectId TEXT, pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0,
            deletedAt TEXT, createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS chat_messages(
            id TEXT PRIMARY KEY, threadId TEXT NOT NULL REFERENCES chat_threads(id),
            role TEXT NOT NULL, content TEXT NOT NULL, engineUsed TEXT NOT NULL DEFAULT 'none',
            status TEXT NOT NULL, toolCalls TEXT, tokensIn INTEGER NOT NULL DEFAULT 0,
            tokensOut INTEGER NOT NULL DEFAULT 0, favorite INTEGER NOT NULL DEFAULT 0,
            createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL
          );
          CREATE INDEX IF NOT EXISTS ix_messages_thread ON chat_messages(threadId,createdAt);
          CREATE TABLE IF NOT EXISTS chat_message_search(
            messageId TEXT PRIMARY KEY REFERENCES chat_messages(id) ON DELETE CASCADE,
            threadId TEXT NOT NULL, contentNormalized TEXT NOT NULL, tokens TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS projects(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
            createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS providers(id TEXT PRIMARY KEY, name TEXT NOT NULL, baseUrl TEXT NOT NULL,
            apiKey TEXT NOT NULL DEFAULT '', model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS mcp_servers(id TEXT PRIMARY KEY, name TEXT NOT NULL, transport TEXT NOT NULL DEFAULT 'http',
            url TEXT NOT NULL DEFAULT '', command TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
            createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS a2a_agents(id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1, createdAt TEXT NOT NULL, updatedAt TEXT NOT NULL);
        """)
        for k, v in {"defaultEngine": "auto", "historyLimit": "40", "theme": "dark", "contextTokens": "8192", "contextThreshold": "0.8", "skillMode": "auto", "language": "tr", "enabledSkills": "[]", "activeProviderId": "", "ortakHafizaUrl": "http://host.docker.internal:8795", "ortakHafizaSifre": ""}.items():
            db.execute("INSERT OR IGNORE INTO settings (key,value) VALUES (?,?)", (k, v))


init()
try: os.chmod(DB, 0o600)
except Exception: pass


def getrow(c, sql, values=(), status=404):
    row = c.execute(sql, values).fetchone()
    if row is None:
        raise HTTPException(status, "Not found")
    return row


def obj(row):
    v = dict(row)
    for field in ("pinned", "archived", "favorite"):
        if field in v: v[field] = bool(v[field])
    if "toolCalls" in v and v["toolCalls"] is not None:
        try: v["toolCalls"] = json.loads(v["toolCalls"])
        except ValueError: v["toolCalls"] = []
    return v


def search_index(c, message_id, thread_id, content):
    s = normalized(content)
    c.execute("INSERT OR REPLACE INTO chat_message_search VALUES (?,?,?,?)",
              (message_id, thread_id, s, json.dumps(s.split()[:200], ensure_ascii=False)))


def require_thread(c, thread_id):
    return getrow(c, "SELECT * FROM chat_threads WHERE id=? AND deletedAt IS NULL", (thread_id,))


class ThreadIn(BaseModel):
    projectId: str | None = None
    title: str = Field(default="Yeni sohbet", min_length=1, max_length=120)

class ThreadPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    pinned: bool | None = None
    archived: bool | None = None

class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=24000)
    engineOverride: str = Field(default="auto", max_length=90, pattern=r"^(auto|local|cloud|nvidia|provider:[A-Za-z0-9-]+)$")
    applyConfirmed: bool = False

class CompleteIn(BaseModel):
    content: str = Field(min_length=1, max_length=500000)
    engineUsed: str = Field(default="none", max_length=90)
    toolCalls: list = Field(default_factory=list)
    tokensIn: int = Field(default=0, ge=0)
    tokensOut: int = Field(default=0, ge=0)

class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=90)
    slug: str = Field(min_length=1, max_length=64)
    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v):
        if not SLUG.fullmatch(v) or v in (".", ".."):
            raise ValueError("Use letters, numbers, dot, underscore, dash; not '.' or '..'")
        return v

class SettingsIn(BaseModel):
    defaultEngine: str | None = Field(default=None, max_length=90, pattern=r"^(auto|local|cloud|nvidia|provider:[A-Za-z0-9-]+)$")
    historyLimit: int | None = Field(default=None, ge=1, le=100)
    theme: Literal["dark", "light"] | None = None
    contextTokens: int | None = Field(default=None, ge=1024, le=262144)
    contextThreshold: float | None = Field(default=None, ge=0.3, le=0.95)
    skillMode: Literal["auto", "manual", "off"] | None = None
    language: Literal["tr", "en"] | None = None
    enabledSkills: list[str] | None = None
    activeProviderId: str | None = Field(default=None, max_length=90)
    ortakHafizaUrl: str | None = Field(default=None, max_length=300)
    ortakHafizaSifre: str | None = Field(default=None, max_length=500)


@app.get("/health")
def health():
    return {"ok": True, "service": "spring"}

@app.get("/spring/projects", dependencies=[Depends(check_key)])
def projects():
    with conn() as c:
        return [obj(x) for x in c.execute("SELECT * FROM projects ORDER BY updatedAt DESC")]

@app.post("/spring/projects", dependencies=[Depends(check_key)], status_code=201)
def create_project(body: ProjectIn):
    t, uid = now(), new_id()
    try:
        with conn() as c:
            c.execute("INSERT INTO projects VALUES (?,?,?,?,?)", (uid, body.name, body.slug, t, t))
            return obj(getrow(c, "SELECT * FROM projects WHERE id=?", (uid,)))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "This project slug exists")

@app.get("/spring/projects/{pid}", dependencies=[Depends(check_key)])
def project_by_id(pid: str):
    with conn() as c:
        return obj(getrow(c, "SELECT * FROM projects WHERE id=?", (pid,)))

@app.get("/spring/threads", dependencies=[Depends(check_key)])
def threads(limit: int = Query(50, ge=1, le=100), cursor: int = Query(0, ge=0), archived: bool = False, projectId: str | None = None):
    with conn() as c:
        sql = "SELECT * FROM chat_threads WHERE deletedAt IS NULL AND archived=?"
        vals = [int(archived)]
        if projectId:
            sql += " AND projectId=?"; vals.append(projectId)
        sql += " ORDER BY pinned DESC,updatedAt DESC LIMIT ? OFFSET ?"
        vals += [limit + 1, cursor]
        rows = c.execute(sql, vals).fetchall()
        return {"items": [obj(r) for r in rows[:limit]], "nextCursor": cursor + limit if len(rows) > limit else None}

@app.delete("/spring/threads", dependencies=[Depends(check_key)])
def threads_clear_all():
    """Tum konusma gecmisini kalici siler; projeler ve ayarlar kalir."""
    with conn() as c:
        n=c.execute("SELECT COUNT(*) FROM chat_threads").fetchone()[0]
        c.execute("DELETE FROM chat_message_search")
        c.execute("DELETE FROM chat_messages")
        c.execute("DELETE FROM chat_threads")
    return {"ok": True, "deletedThreads": n}

@app.post("/spring/threads", status_code=201, dependencies=[Depends(check_key)])
def create_thread(body: ThreadIn):
    t, uid = now(), new_id()
    with conn() as c:
        if body.projectId:
            getrow(c, "SELECT * FROM projects WHERE id=?", (body.projectId,))
        c.execute("INSERT INTO chat_threads VALUES (?,?,?,?,?,?,?,?,?)",
                  (uid, body.title, "auto" if body.title == "Yeni sohbet" else "manual", body.projectId, 0, 0, None, t, t))
        return obj(getrow(c, "SELECT * FROM chat_threads WHERE id=?", (uid,)))

@app.patch("/spring/threads/{tid}", dependencies=[Depends(check_key)])
def patch_thread(tid: str, body: ThreadPatch):
    changed = body.model_dump(exclude_unset=True, exclude_none=True)
    with conn() as c:
        require_thread(c, tid)
        for k,v in changed.items():
            if k in ("pinned", "archived"): v = int(v)
            c.execute(f"UPDATE chat_threads SET {k}=?,updatedAt=? WHERE id=?", (v, now(), tid))
            if k == "title": c.execute("UPDATE chat_threads SET titleSource='manual' WHERE id=?", (tid,))
        return obj(getrow(c, "SELECT * FROM chat_threads WHERE id=?", (tid,)))

@app.delete("/spring/threads/{tid}", dependencies=[Depends(check_key)])
def delete_thread(tid: str):
    with conn() as c:
        require_thread(c, tid)
        c.execute("UPDATE chat_threads SET deletedAt=?,updatedAt=? WHERE id=?", (now(),now(),tid))
    return {"ok": True}

@app.get("/spring/threads/{tid}/messages", dependencies=[Depends(check_key)])
def messages(tid: str, limit: int = Query(50, ge=1, le=100), cursor: int = Query(0, ge=0)):
    with conn() as c:
        require_thread(c, tid)
        rows = c.execute("SELECT * FROM chat_messages WHERE threadId=? ORDER BY createdAt DESC,id DESC LIMIT ? OFFSET ?", (tid, limit+1, cursor)).fetchall()
        return {"items": [obj(r) for r in reversed(rows[:limit])], "nextCursor": cursor+limit if len(rows)>limit else None}


def dispatch(payload, mid):
    """n8n webhook may not be ready on first boot. Retry connection, then fail visibly."""
    problem = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(N8N_WEBHOOK, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json", "X-Workflow-Key": INTERNAL_KEY}, method="POST")
            with urllib.request.urlopen(req, timeout=9) as resp:
                if resp.status >= 400: raise RuntimeError(f"n8n HTTP {resp.status}")
            with conn() as c:
                c.execute("UPDATE chat_messages SET status='streaming',updatedAt=? WHERE id=? AND status='pending'", (now(),mid))
            return
        except Exception as exc:
            problem = str(exc)
            time.sleep(1 + attempt)
    with conn() as c:
        c.execute("UPDATE chat_messages SET status='error',content=?,updatedAt=? WHERE id=? AND status IN ('pending','streaming')",
                  (f"n8n iş akışı yanıt vermedi: {problem}. n8n loglarını kontrol edin.", now(), mid))

@app.post("/spring/threads/{tid}/messages", dependencies=[Depends(check_key)])
def send_message(tid: str, body: MessageIn):
    t, uid, mid = now(), new_id(), new_id()
    with conn() as c:
        th = require_thread(c, tid)
        settings_row = c.execute("SELECT value FROM settings WHERE key='historyLimit'").fetchone()
        n = int(settings_row[0]) if settings_row else 40
        ctx_row = c.execute("SELECT value FROM settings WHERE key='contextTokens'").fetchone()
        context_tokens = int(ctx_row[0]) if ctx_row else 8192
        thr_row = c.execute("SELECT value FROM settings WHERE key='contextThreshold'").fetchone()
        context_threshold = float(thr_row[0]) if thr_row else 0.8
        _lang_row = c.execute("SELECT value FROM settings WHERE key='language'").fetchone()
        _lang = _lang_row[0] if _lang_row and _lang_row[0] in ("tr","en") else "tr"
        history = [dict(r) for r in reversed(c.execute(
            "SELECT role,content FROM chat_messages WHERE threadId=? AND status='done' AND role IN ('user','assistant') ORDER BY createdAt DESC,id DESC LIMIT ?",(tid,n)).fetchall())]
        project = obj(getrow(c,"SELECT * FROM projects WHERE id=?",(th["projectId"],))) if th["projectId"] else None
        c.execute("INSERT INTO chat_messages (id,threadId,role,content,engineUsed,status,createdAt,updatedAt) VALUES (?,?,?,?,?,?,?,?)",
                  (uid,tid,"user",body.content,"none","done",t,t))
        search_index(c,uid,tid,body.content)
        c.execute("INSERT INTO chat_messages (id,threadId,role,content,engineUsed,status,createdAt,updatedAt) VALUES (?,?,?,?,?,?,?,?)",
                  (mid,tid,"assistant","","none","pending",now(),now()))
        c.execute("UPDATE chat_threads SET updatedAt=? WHERE id=?",(now(),tid))
        if th["titleSource"] == "auto" and th["title"] == "Yeni sohbet":
            c.execute("UPDATE chat_threads SET title=? WHERE id=?",(body.content[:50].replace("\n"," "),tid))
    payload={"threadId":tid,"messageId":mid,"content":body.content,"engineOverride":body.engineOverride,
             "applyConfirmed":body.applyConfirmed,"history":history,"project":project,"contextTokens":context_tokens,"contextThreshold":context_threshold,"language":_lang}
    threading.Thread(target=dispatch,args=(payload,mid),daemon=True).start()
    return {"messageId":mid,"status":"pending","userMessageId":uid}

@app.post("/internal/messages/{mid}/complete", dependencies=[Depends(check_internal)])
def complete(mid: str, body: CompleteIn):
    with conn() as c:
        msg = getrow(c,"SELECT * FROM chat_messages WHERE id=? AND role='assistant'",(mid,))
        if msg["status"] in ("aborted", "done", "error"):
            return {"ok":True,"ignored":True,"status":msg["status"]}
        with _delta_lock: _delta_seq.pop(mid, None)
        c.execute("UPDATE chat_messages SET status='done',content=?,engineUsed=?,toolCalls=?,tokensIn=?,tokensOut=?,updatedAt=? WHERE id=?",
                  (body.content,body.engineUsed,json.dumps(body.toolCalls,ensure_ascii=False),body.tokensIn,body.tokensOut,now(),mid))
        search_index(c,mid,msg["threadId"],body.content)
    return {"ok":True}

class DeltaIn(BaseModel):
    seq: int = Field(ge=0, le=1_000_000)
    text: str = Field(min_length=1, max_length=20000)

# Incremental streaming: the model gateway appends ordered text deltas while the
# message is pending/streaming. Partial text lives in the message row, so SSE
# reconnects can resume from any offset. The final /complete call still writes
# the authoritative content.
MAX_STREAM_CHARS = 400000
_delta_lock = threading.Lock()
_delta_seq: dict = {}

@app.post("/internal/messages/{mid}/delta", dependencies=[Depends(check_internal)])
def delta(mid: str, body: DeltaIn):
    with _delta_lock:
        with conn() as c:
            msg = getrow(c, "SELECT status,length(content) AS n FROM chat_messages WHERE id=? AND role='assistant'", (mid,))
            if msg["status"] not in ("pending", "streaming"):
                _delta_seq.pop(mid, None)
                return {"ok": True, "active": False, "status": msg["status"]}
            expected = _delta_seq.get(mid, 0)
            if body.seq < expected:
                return {"ok": True, "active": True, "duplicate": True}
            if body.seq > expected:
                raise HTTPException(409, "Out-of-order delta")
            if (msg["n"] or 0) + len(body.text) > MAX_STREAM_CHARS:
                raise HTTPException(413, "Streamed content too large")
            c.execute("UPDATE chat_messages SET content=content||?,status='streaming',updatedAt=? WHERE id=? AND status IN ('pending','streaming')",
                      (body.text, now(), mid))
            _delta_seq[mid] = expected + 1
    return {"ok": True, "active": True}

@app.post("/spring/threads/{tid}/continue", dependencies=[Depends(check_key)])
def continue_thread(tid: str, body: MessageIn | None = None):
    """Devam et: son yarim kalan cevabi kaldigi yerden surdurur."""
    with conn() as c:
        th = require_thread(c, tid)
        last = c.execute("SELECT * FROM chat_messages WHERE threadId=? AND role='assistant' ORDER BY createdAt DESC,id DESC LIMIT 1",(tid,)).fetchone()
        partial = (last["content"] or "")[-4000:] if last else ""
        history = [dict(r) for r in reversed(c.execute(
            "SELECT role,content FROM chat_messages WHERE threadId=? AND status='done' AND role IN ('user','assistant') ORDER BY createdAt DESC,id DESC LIMIT 40",(tid,)).fetchall())]
        project = obj(getrow(c,"SELECT * FROM projects WHERE id=?",(th["projectId"],))) if th["projectId"] else None
        _lr = c.execute("SELECT value FROM settings WHERE key='language'").fetchone()
        _lang2 = _lr[0] if _lr and _lr[0] in ("tr","en") else "tr"
        mid = new_id()
        c.execute("INSERT INTO chat_messages (id,threadId,role,content,engineUsed,status,createdAt,updatedAt) VALUES (?,?,?,?,?,?,?,?)",
                  (mid,tid,"assistant","","none","pending",now(),now()))
        c.execute("UPDATE chat_threads SET updatedAt=? WHERE id=?",(now(),tid))
    prompt = ("Kaldigin yerden devam et. Onceki cevabin yarim kaldi, bastan baslama, tekrar etme; "
              "sadece devami yaz. Yarim kalan cevap:\n---\n" + partial + "\n---")
    payload={"threadId":tid,"messageId":mid,"content":prompt,
             "engineOverride":(body.engineOverride if body else "auto"),
             "applyConfirmed":bool(body.applyConfirmed) if body else False,
             "history":history,"project":project,"contextTokens":8192,"contextThreshold":0.8,"continueMode":True,"language":_lang2}
    threading.Thread(target=dispatch,args=(payload,mid),daemon=True).start()
    return {"messageId":mid,"status":"pending"}

@app.post("/spring/threads/{tid}/messages/{mid}/abort", dependencies=[Depends(check_key)])
def abort(tid: str, mid: str):
    with conn() as c:
        require_thread(c,tid)
        c.execute("UPDATE chat_messages SET status='aborted',content='İstek durduruldu.',updatedAt=? WHERE id=? AND threadId=? AND status IN ('pending','streaming')",(now(),mid,tid))
    return {"ok":True}

@app.get("/spring/threads/{tid}/messages/{mid}/stream", dependencies=[Depends(check_key)])
async def stream(tid: str, mid: str, request: Request):
    with conn() as c:
        require_thread(c,tid)
        getrow(c,"SELECT id FROM chat_messages WHERE id=? AND threadId=?",(mid,tid))
    async def events():
        previous=None; sent=0
        last_beat=time.monotonic(); deadline=time.monotonic()+660  # gateway limit is 600 s
        yield ": open\n\n"
        while time.monotonic()<deadline:
            if await request.is_disconnected(): break
            with conn() as c:
                row=c.execute("SELECT status,content,engineUsed,toolCalls FROM chat_messages WHERE id=? AND threadId=?",(mid,tid)).fetchone()
            if not row: break
            if row["status"] != previous:
                previous=row["status"]
                yield f"event: status\ndata: {json.dumps({'status':previous})}\n\n"
            if previous in ("done","error","aborted"):
                yield f"event: message\ndata: {json.dumps({'content':row['content'],'engineUsed':row['engineUsed'],'toolCalls':json.loads(row['toolCalls'] or '[]')},ensure_ascii=False)}\n\n"
                yield f"event: done\ndata: {json.dumps({'status':previous})}\n\n"
                break
            content=row["content"] or ""
            if len(content)<sent: sent=0  # content replaced: resend from start
            if len(content)>sent:
                # offset is in Unicode code points; the client trims its copy to it before appending.
                yield f"event: delta\ndata: {json.dumps({'offset':sent,'text':content[sent:]},ensure_ascii=False)}\n\n"
                sent=len(content); last_beat=time.monotonic()
            elif time.monotonic()-last_beat>=15:
                yield ": heartbeat\n\n"; last_beat=time.monotonic()
            await asyncio.sleep(0.15)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache,no-transform","X-Accel-Buffering":"no"})

@app.patch("/spring/threads/{tid}/messages/{mid}", dependencies=[Depends(check_key)])
def favorite(tid: str, mid: str, body: dict):
    with conn() as c:
        require_thread(c,tid)
        c.execute("UPDATE chat_messages SET favorite=? WHERE id=? AND threadId=?",(int(bool(body.get('favorite'))),mid,tid))
    return {"ok":True}

@app.get("/spring/search", dependencies=[Depends(check_key)])
def search(q: str = Query(min_length=1,max_length=180), limit: int=Query(30,ge=1,le=100)):
    # Escape SQL LIKE wildcards: search means literal words, not SQL patterns.
    term=normalized(q).replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
    with conn() as c:
        rows=c.execute("""SELECT m.* FROM chat_message_search s
          JOIN chat_messages m ON m.id=s.messageId
          JOIN chat_threads t ON t.id=s.threadId
          WHERE t.deletedAt IS NULL AND s.contentNormalized LIKE ? ESCAPE '\\'
          ORDER BY m.createdAt DESC LIMIT ?""",("%"+term+"%",limit)).fetchall()
        return [obj(r) for r in rows]

@app.get("/spring/threads/{tid}/export", dependencies=[Depends(check_key)])
def export(tid: str, format: Literal["md","json"]="md"):
    with conn() as c:
        thread=obj(require_thread(c,tid))
        rows=[obj(r) for r in c.execute("SELECT * FROM chat_messages WHERE threadId=? ORDER BY createdAt,id",(tid,))]
    if format=="json": return JSONResponse({"thread":thread,"messages":rows})
    md="# "+thread["title"]+"\n\n"+"\n\n".join(f"## {r['role']}\n\n{r['content']}" for r in rows if r['role'] in ('user','assistant'))
    return PlainTextResponse(md,media_type="text/markdown; charset=utf-8")

@app.get("/spring/settings",dependencies=[Depends(check_key)])
def settings():
    with conn() as c:
        d=dict(c.execute("SELECT key,value FROM settings").fetchall())
    try: enabled_skills=json.loads(d.get("enabledSkills") or "[]")
    except ValueError: enabled_skills=[]
    sifre=d.get("ortakHafizaSifre","")
    return {"defaultEngine":d.get("defaultEngine","auto"),"historyLimit":int(d.get("historyLimit","40")),"theme":d.get("theme","dark"),
            "contextTokens":int(d.get("contextTokens","8192")),"contextThreshold":float(d.get("contextThreshold","0.8")),
            "skillMode":d.get("skillMode","auto"),"language":d.get("language","tr"),"enabledSkills":enabled_skills,
            "activeProviderId":d.get("activeProviderId",""),"ortakHafizaUrl":d.get("ortakHafizaUrl",""),
            "ortakHafizaSifreSet":bool(sifre),"ortakHafizaSifreMasked":(("••••"+sifre[-4:]) if len(sifre)>4 else ("••••" if sifre else ""))}

@app.patch("/spring/settings",dependencies=[Depends(check_key)])
def settings_patch(body: SettingsIn):
    with conn() as c:
        for k,v in body.model_dump(exclude_none=True).items():
            if k=="enabledSkills": v=json.dumps(v)
            c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",(k,str(v)))
    return settings()


def purge_deleted():
    cutoff=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=30)).isoformat()
    with conn() as c:
        ids=[r[0] for r in c.execute("SELECT id FROM chat_threads WHERE deletedAt IS NOT NULL AND deletedAt < ?",(cutoff,))]
        for tid in ids:
            c.execute("DELETE FROM chat_message_search WHERE threadId=?",(tid,))
            c.execute("DELETE FROM chat_messages WHERE threadId=?",(tid,))
            c.execute("DELETE FROM chat_threads WHERE id=?",(tid,))
    return len(ids)

def purge_loop():
    while True:
        try: purge_deleted()
        except Exception as exc: print('Spring purge error:',exc)
        time.sleep(24*60*60)

threading.Thread(target=purge_loop,daemon=True).start()

@app.get("/spring/settings/schema",dependencies=[Depends(check_key)])
def settings_schema():
    return json.loads((Path(__file__).parent/'settings.schema.json').read_text())

# ---- Saglayici / MCP / A2A yonetimi (ayarlar) ----
def _mask(v):
    v = v or ""
    return ("••••" + v[-4:]) if len(v) > 4 else ("••••" if v else "")

def _prov_obj(r):
    d = dict(r); d["enabled"] = bool(d["enabled"])
    d["apiKeyMasked"] = _mask(d.pop("apiKey", "")); d["apiKeySet"] = bool(d["apiKeyMasked"])
    return d

def _simple_obj(r):
    d = dict(r); d["enabled"] = bool(d["enabled"]); return d

class ProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    baseUrl: str = Field(min_length=4, max_length=300)
    apiKey: str | None = Field(default=None, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    enabled: bool = True

class McpIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    transport: Literal["http", "stdio"] = "http"
    url: str = Field(default="", max_length=500)
    command: str = Field(default="", max_length=500)
    enabled: bool = True

class A2aIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=4, max_length=500)
    enabled: bool = True

@app.get("/spring/providers", dependencies=[Depends(check_key)])
def providers_list():
    with conn() as c:
        return [_prov_obj(r) for r in c.execute("SELECT * FROM providers ORDER BY createdAt")]

@app.post("/spring/providers", dependencies=[Depends(check_key)], status_code=201)
def providers_create(body: ProviderIn):
    t, uid = now(), new_id()
    with conn() as c:
        c.execute("INSERT INTO providers VALUES (?,?,?,?,?,?,?,?)",
                  (uid, body.name, body.baseUrl.rstrip("/"), body.apiKey or "", body.model, int(body.enabled), t, t))
        return _prov_obj(getrow(c, "SELECT * FROM providers WHERE id=?", (uid,)))

@app.patch("/spring/providers/{pid}", dependencies=[Depends(check_key)])
def providers_patch(pid: str, body: ProviderIn):
    with conn() as c:
        old = getrow(c, "SELECT * FROM providers WHERE id=?", (pid,))
        key = old["apiKey"] if body.apiKey is None or body.apiKey == "" else body.apiKey
        c.execute("UPDATE providers SET name=?,baseUrl=?,apiKey=?,model=?,enabled=?,updatedAt=? WHERE id=?",
                  (body.name, body.baseUrl.rstrip("/"), key, body.model, int(body.enabled), now(), pid))
        return _prov_obj(getrow(c, "SELECT * FROM providers WHERE id=?", (pid,)))

@app.delete("/spring/providers/{pid}", dependencies=[Depends(check_key)])
def providers_delete(pid: str):
    with conn() as c:
        getrow(c, "SELECT * FROM providers WHERE id=?", (pid,))
        c.execute("DELETE FROM providers WHERE id=?", (pid,))
        c.execute("UPDATE settings SET value='' WHERE key='activeProviderId' AND value=?", (pid,))
    return {"ok": True}

def _http_test(url, headers=None, data=None, method=None, timeout=8):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2000).decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "ignore")
    except Exception as e:
        return 0, str(e)[:300]

def _provider_test(base_url, api_key, model):
    base = base_url.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if api_key: headers["Authorization"] = "Bearer " + api_key
    status, text = _http_test(base + "/models", headers)
    if status and status < 400:
        return {"ok": True, "detail": f"Bağlantı başarılı (HTTP {status}, /models)"}
    payload = json.dumps({"model": model, "messages": [{"role": "user", "content": "ping"}], "max_tokens": 1}).encode()
    status2, text2 = _http_test(base + "/chat/completions", headers, payload)
    if status2 and status2 < 400:
        return {"ok": True, "detail": f"Bağlantı başarılı (HTTP {status2}, chat)"}
    return {"ok": False, "detail": f"Bağlanılamadı: /models HTTP {status}, chat HTTP {status2}. {text2[:160]}"}

@app.post("/spring/providers/test", dependencies=[Depends(check_key)])
def providers_test_draft(body: ProviderIn):
    return _provider_test(body.baseUrl, body.apiKey or "", body.model)

@app.post("/spring/providers/{pid}/test", dependencies=[Depends(check_key)])
def providers_test(pid: str):
    with conn() as c:
        r = getrow(c, "SELECT * FROM providers WHERE id=?", (pid,))
    return _provider_test(r["baseUrl"], r["apiKey"], r["model"])

@app.get("/spring/mcp-servers", dependencies=[Depends(check_key)])
def mcp_list():
    with conn() as c:
        return [_simple_obj(r) for r in c.execute("SELECT * FROM mcp_servers ORDER BY createdAt")]

@app.post("/spring/mcp-servers", dependencies=[Depends(check_key)], status_code=201)
def mcp_create(body: McpIn):
    t, uid = now(), new_id()
    with conn() as c:
        c.execute("INSERT INTO mcp_servers VALUES (?,?,?,?,?,?,?,?)",
                  (uid, body.name, body.transport, body.url, body.command, int(body.enabled), t, t))
        return _simple_obj(getrow(c, "SELECT * FROM mcp_servers WHERE id=?", (uid,)))

@app.patch("/spring/mcp-servers/{mid}", dependencies=[Depends(check_key)])
def mcp_patch(mid: str, body: McpIn):
    with conn() as c:
        getrow(c, "SELECT * FROM mcp_servers WHERE id=?", (mid,))
        c.execute("UPDATE mcp_servers SET name=?,transport=?,url=?,command=?,enabled=?,updatedAt=? WHERE id=?",
                  (body.name, body.transport, body.url, body.command, int(body.enabled), now(), mid))
        return _simple_obj(getrow(c, "SELECT * FROM mcp_servers WHERE id=?", (mid,)))

@app.delete("/spring/mcp-servers/{mid}", dependencies=[Depends(check_key)])
def mcp_delete(mid: str):
    with conn() as c:
        getrow(c, "SELECT * FROM mcp_servers WHERE id=?", (mid,))
        c.execute("DELETE FROM mcp_servers WHERE id=?", (mid,))
    return {"ok": True}

def _mcp_test(transport, url, command):
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "spring", "version": "1.0"}}}
    if transport == "http":
        if not url: return {"ok": False, "detail": "URL boş"}
        status, text = _http_test(url, {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
                                  json.dumps(init).encode())
        if status and status < 500:
            return {"ok": status < 400 or "jsonrpc" in text, "detail": f"MCP initialize yanıtı: HTTP {status} {text[:140]}"}
        return {"ok": False, "detail": f"Bağlanılamadı: {text[:200]}"}
    if not command.strip(): return {"ok": False, "detail": "Komut boş"}
    try:
        proc = subprocess.Popen(shlex.split(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        out, err = proc.communicate(json.dumps(init) + "\n", timeout=6)
        if "jsonrpc" in out or "result" in out:
            return {"ok": True, "detail": "MCP stdio initialize yanıtı alındı: " + out[:160]}
        return {"ok": False, "detail": ("Yanıt yok. " + (err or out))[:220]}
    except subprocess.TimeoutExpired:
        proc.kill(); return {"ok": False, "detail": "Komut 6 saniyede yanıt vermedi"}
    except Exception as e:
        return {"ok": False, "detail": str(e)[:220]}

@app.post("/spring/mcp-servers/test", dependencies=[Depends(check_key)])
def mcp_test_draft(body: McpIn):
    return _mcp_test(body.transport, body.url, body.command)

@app.post("/spring/mcp-servers/{mid}/test", dependencies=[Depends(check_key)])
def mcp_test(mid: str):
    with conn() as c:
        r = getrow(c, "SELECT * FROM mcp_servers WHERE id=?", (mid,))
    return _mcp_test(r["transport"], r["url"], r["command"])

@app.get("/spring/a2a-agents", dependencies=[Depends(check_key)])
def a2a_list():
    with conn() as c:
        return [_simple_obj(r) for r in c.execute("SELECT * FROM a2a_agents ORDER BY createdAt")]

@app.post("/spring/a2a-agents", dependencies=[Depends(check_key)], status_code=201)
def a2a_create(body: A2aIn):
    t, uid = now(), new_id()
    with conn() as c:
        c.execute("INSERT INTO a2a_agents VALUES (?,?,?,?,?,?)",
                  (uid, body.name, body.url.rstrip("/"), int(body.enabled), t, t))
        return _simple_obj(getrow(c, "SELECT * FROM a2a_agents WHERE id=?", (uid,)))

@app.patch("/spring/a2a-agents/{aid}", dependencies=[Depends(check_key)])
def a2a_patch(aid: str, body: A2aIn):
    with conn() as c:
        getrow(c, "SELECT * FROM a2a_agents WHERE id=?", (aid,))
        c.execute("UPDATE a2a_agents SET name=?,url=?,enabled=?,updatedAt=? WHERE id=?",
                  (body.name, body.url.rstrip("/"), int(body.enabled), now(), aid))
        return _simple_obj(getrow(c, "SELECT * FROM a2a_agents WHERE id=?", (aid,)))

@app.delete("/spring/a2a-agents/{aid}", dependencies=[Depends(check_key)])
def a2a_delete(aid: str):
    with conn() as c:
        getrow(c, "SELECT * FROM a2a_agents WHERE id=?", (aid,))
        c.execute("DELETE FROM a2a_agents WHERE id=?", (aid,))
    return {"ok": True}

def _a2a_test(url):
    base = url.rstrip("/")
    for path in ("/.well-known/agent-card.json", "/.well-known/agent.json", "/agent-card.json", ""):
        status, text = _http_test(base + path, {"Accept": "application/json"})
        if status and status < 400:
            return {"ok": True, "detail": f"A2A agent card bulundu: {path or '/'} (HTTP {status}) {text[:120]}"}
    return {"ok": False, "detail": "Agent card bulunamadı (.well-known/agent-card.json)"}

@app.post("/spring/a2a-agents/test", dependencies=[Depends(check_key)])
def a2a_test_draft(body: A2aIn):
    return _a2a_test(body.url)

@app.post("/spring/a2a-agents/{aid}/test", dependencies=[Depends(check_key)])
def a2a_test(aid: str):
    with conn() as c:
        r = getrow(c, "SELECT * FROM a2a_agents WHERE id=?", (aid,))
    return _a2a_test(r["url"])

SKILL_NAMES = {"web-tasarim": "Web tasarımı", "cok-dosyali-proje": "Çok dosyalı proje",
               "hata-duzeltme": "Hata düzeltme", "kod-inceleme": "Kod inceleme",
               "seo-erisilebilirlik": "SEO / erişilebilirlik", "python-uygulama": "Python uygulama",
               "veri-paneli": "Veri paneli"}

@app.get("/spring/skills", dependencies=[Depends(check_key)])
def skills_list():
    slugs = list(SKILL_NAMES)
    try:
        status, text = _http_test(os.environ.get("GATEWAY_BASE", "http://model-gateway:8000") + "/health", timeout=3)
        if status == 200:
            found = json.loads(text).get("skills") or []
            if found: slugs = found
    except Exception:
        pass
    return [{"slug": s, "name": SKILL_NAMES.get(s, s)} for s in slugs]

@app.get("/internal/config", dependencies=[Depends(check_internal)])
def internal_config():
    with conn() as c:
        d = dict(c.execute("SELECT key,value FROM settings").fetchall())
        provs = [dict(r) for r in c.execute("SELECT * FROM providers WHERE enabled=1")]
        mcps = [_simple_obj(r) for r in c.execute("SELECT * FROM mcp_servers WHERE enabled=1")]
        a2as = [_simple_obj(r) for r in c.execute("SELECT * FROM a2a_agents WHERE enabled=1")]
    try: enabled_skills = json.loads(d.get("enabledSkills") or "[]")
    except ValueError: enabled_skills = []
    return {"providers": provs, "activeProviderId": d.get("activeProviderId", ""),
            "contextTokens": int(d.get("contextTokens", "8192")),
            "contextThreshold": float(d.get("contextThreshold", "0.8")),
            "skillMode": d.get("skillMode", "auto"), "enabledSkills": enabled_skills,
            "ortakHafizaUrl": d.get("ortakHafizaUrl", ""), "ortakHafizaSifre": d.get("ortakHafizaSifre", ""),
            "mcpServers": mcps, "a2aAgents": a2as}
