import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .providers import ProviderError, get_provider
from .settings import ModelSettings, save_settings
from .store import ROOT, Store, now, uid

ENV_FILE = Path(os.getenv('PARENTCLAW_ENV_FILE', ROOT/'.env'))
load_dotenv(ENV_FILE, override=False)

class ProfileInput(BaseModel):
    name: str = Field(min_length=1,max_length=60)
    style: str = Field(min_length=1,max_length=600)
    interests: list[str] = Field(min_length=1,max_length=20)
    family_background: str = Field(max_length=3000)
    @field_validator('name','style')
    @classmethod
    def not_blank(cls,value):
        if not value.strip(): raise ValueError('不能为空')
        return value.strip()
    @field_validator('interests')
    @classmethod
    def interests_valid(cls,values):
        if any(not v.strip() or len(v)>80 for v in values): raise ValueError('兴趣不能为空或过长')
        return [v.strip() for v in values]

class SessionInput(BaseModel):
    profile_id: str

class ChatInput(SessionInput):
    session_id: str
    message: str = Field(min_length=1,max_length=4000)
    generic: bool = False
    @field_validator('message')
    @classmethod
    def not_blank(cls,v):
        if not v.strip(): raise ValueError('消息不能为空')
        return v.strip()

class MemoryInput(BaseModel):
    content: str = Field(min_length=1,max_length=2000)
    @field_validator('content')
    @classmethod
    def not_blank(cls,v):
        if not v.strip(): raise ValueError('内容不能为空')
        return v.strip()

class BridgeInput(BaseModel):
    model: str = 'parentclaw'
    messages: list[dict[str,Any]] = Field(min_length=1,max_length=200)
    stream: bool = False
    user: str | None = None


def bridge_text(value: str) -> str:
    # OpenClaw may append host/session details to the first turn itself.
    text=value.partition('\n\nRuntime: agent=')[0].strip()
    text=re.sub(r'^(?:[^\n]*⟦openclaw:ctx⟧|(?:Conversation info|Sender) \(untrusted metadata\):)'
                r'\s*```json\s*\{.*?\}\s*```\s*', '', text, flags=re.M | re.S)
    text=re.sub(r'^\[[^\]\n]*\d{4}-\d{2}-\d{2} \d{2}:\d{2}[^\]\n]*\]\s*','',text.strip())
    return text.strip()


def create_app(db_path=None,provider=None,env_file=ENV_FILE):
    store=Store(db_path or os.getenv('PARENTCLAW_DB',str(ROOT/'data/parentclaw.sqlite3')))
    settings = ModelSettings(online=False, endpoint=os.getenv('MODEL_BASE_URL', ''),
                             model=os.getenv('MODEL_NAME', ''), key=os.getenv('MODEL_API_KEY', ''))
    model = get_provider(provider)
    settings_lock = threading.Lock()
    app=FastAPI(title='ParentClaw · 陪爸妈',version='0.1.0')
    app.state.store=store
    app.state.provider=model
    locks={}
    locks_guard=threading.Lock()
    with store.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS context_resets(profile_id TEXT PRIMARY KEY, reset_at TEXT NOT NULL)')

    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver','[::1]'])

    @app.middleware('http')
    async def local_origin(request: Request,call_next):
        origin=request.headers.get('origin')
        if request.method not in ('GET','HEAD','OPTIONS') and origin:
            from urllib.parse import urlparse
            parsed=urlparse(origin)
            if parsed.scheme!='http' or parsed.hostname not in ('localhost','127.0.0.1','::1') or parsed.netloc!=request.headers.get('host'):
                return JSONResponse({'detail':'仅允许本地同源请求'},status_code=403)
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Referrer-Policy']='no-referrer'
        return response

    def profile_or_404(pid):
        profile=store.profile(pid)
        if not profile: raise HTTPException(404,'档案不存在')
        return profile

    def memory_or_404(pid,mid):
        profile_or_404(pid)
        result=next((m for m in store.memories(pid) if m['id']==mid),None)
        if not result: raise HTTPException(404,'记忆不存在')
        return result

    def reset_context(pid):
        with store.connect() as db:
            db.execute('INSERT OR REPLACE INTO context_resets VALUES(?,?)',(pid,now()))

    def profile_lock(pid):
        with locks_guard:
            return locks.setdefault(pid,threading.RLock())

    @app.get('/api/health')
    def health():
        return {'status':'ok','provider':model.name,'model':model.model,'live_model':model.live,
                'weixin_profile_id':os.getenv('WEIXIN_PROFILE_ID','lin') if os.getenv('BRIDGE_API_KEY') else None,
                'memory_store':'SQLite','version':'0.1.0'}

    @app.get('/api/settings')
    def read_settings():
        return {'online':model.live, 'model':settings.model, 'endpoint':settings.endpoint,
                'has_key':bool(settings.key.get_secret_value()), 'managed':model.name=='openclaw'}

    @app.put('/api/settings')
    def update_settings(data: ModelSettings):
        nonlocal model, settings
        with settings_lock:
            if model.name=='openclaw':
                raise HTTPException(409,'当前模型由 OpenClaw 网关管理。')
            candidate = save_settings(env_file, data, settings)
            if candidate.live:
                settings = ModelSettings(online=True, endpoint=candidate.base_url,
                                         model=candidate.model, key=candidate.key)
            model = app.state.provider = candidate
            return health()

    @app.get('/api/profiles')
    def profiles(): return store.profiles()

    @app.put('/api/profiles/{pid}')
    def save_profile(pid: str,body: ProfileInput):
        with profile_lock(pid):
            current=profile_or_404(pid)
            changes=body.model_dump()
            if current == {'id':pid, **changes}:
                return current
            updated=store.update_profile(pid,changes)
            reset_context(pid)
            return updated

    @app.post('/api/sessions')
    def new_session(body: SessionInput):
        profile_or_404(body.profile_id)
        return store.new_session(body.profile_id)

    @app.get('/api/sessions/{sid}/messages')
    def messages(sid: str, profile_id: str):
        session=store.session(sid)
        if not session or session['profile_id']!=profile_id:
            raise HTTPException(404,'会话不存在或不属于当前档案')
        return store.messages(sid)

    @app.get('/api/profiles/{pid}/memories')
    def memories(pid: str):
        profile_or_404(pid)
        return store.memories(pid)

    @app.put('/api/profiles/{pid}/memories/{mid}')
    def edit_memory(pid: str,mid: str,body: MemoryInput):
        with profile_lock(pid):
            current=memory_or_404(pid,mid)
            if current['content']==body.content:
                return current
            if any(m['content']==body.content for m in store.memories(pid)):
                raise HTTPException(409,'已有相同的记忆，请修改内容或取消。')
            result=store.edit_memory(pid,mid,body.content)
            reset_context(pid)
            return result

    @app.delete('/api/profiles/{pid}/memories/{mid}')
    def delete_memory(pid: str,mid: str):
        with profile_lock(pid):
            memory_or_404(pid,mid)
            store.delete_memory(pid,mid)
            reset_context(pid)
            return {'ok':True}

    def chat_inner(body):
        profile=profile_or_404(body.profile_id)
        session=store.session(body.session_id)
        if not session or session['profile_id']!=body.profile_id:
            raise HTTPException(404,'会话不存在或不属于当前档案')
        history=store.messages(body.session_id)
        current=store.memories(body.profile_id)
        saved=[]
        sources=[]
        active=model
        transport=active.name
        save_match=re.match(r'^请记住\s*[：:]\s*(.*)$',body.message,re.S)
        if save_match:
            content=save_match.group(1).strip()
            if not content: raise HTTPException(422,'请在“请记住：”后写下要保存的内容。')
            if len(content)>2000: raise HTTPException(422,'记忆内容最多2000字')
            transport='memory'
            user_message=store.add_message(body.session_id,'user',body.message,transport)
            entry=store.add_memory(body.profile_id,content,body.session_id,user_message['id'])
            sources=[entry]
            if entry['source_message_id']==user_message['id']:
                saved=[entry]
                reply=f'记住啦：{content.rstrip("。！!")}。以后在新的会话里也可以问我。'
            else:
                reply='这件事已经记下了，没有重复保存。'
        else:
            # Never submit old memory snapshots or facts preceding a memory/profile edit.
            with store.connect() as db:
                row=db.execute('SELECT reset_at FROM context_resets WHERE profile_id=?',(body.profile_id,)).fetchone()
            cutoff=row['reset_at'] if row else ''
            prompt_history=[{'role':m['role'],'content':m['content']} for m in history
                            if m['created_at']>cutoff and m['provider']!='memory' and not m['generic']][-12:]
            try:
                reply=active.reply(profile,[] if body.generic else current,[] if body.generic else prompt_history,body.message,generic=body.generic)
            except ProviderError as exc:
                raise HTTPException(502,str(exc)) from exc
            sources=[] if body.generic else current
            store.add_message(body.session_id,'user',body.message,transport,generic=body.generic)
        generic=body.generic and transport!='memory'
        assistant=store.add_message(body.session_id,'assistant',reply,transport,sources,generic=generic)
        return {'reply':reply,'session_id':body.session_id,'message_id':assistant['id'],'provider':transport,'generic':generic,'sources':sources,'saved_memories':saved}

    @app.post('/api/chat')
    def chat(body: ChatInput):
        with profile_lock(body.profile_id): return chat_inner(body)

    @app.post('/v1/chat/completions')
    def bridge(body: BridgeInput,request: Request):
        token=os.getenv('BRIDGE_API_KEY','')
        if not token or not hmac.compare_digest(request.headers.get('authorization',''),'Bearer '+token):
            raise HTTPException(401,'Bridge token missing or invalid')
        if model.name=='openclaw': raise HTTPException(409,'Bridge cannot point back to OpenClaw; use MODEL_PROVIDER=openai or offline')
        user_messages=[]
        for message in body.messages:
            if message.get('role')!='user': continue
            value=message.get('content','')
            if isinstance(value,list): value='\n'.join(p.get('text','') for p in value if isinstance(p,dict) and p.get('type')=='text')
            if isinstance(value,str) and not value.startswith('OpenClaw runtime context:'):
                user_messages.append(value)
        if not user_messages: raise HTTPException(422,'需要用户文本')
        clean=bridge_text(user_messages[-1])
        if not clean: raise HTTPException(422,'仅支持文本')
        if len(clean)>4000: raise HTTPException(422,'消息最多4000字')
        pid=os.getenv('WEIXIN_PROFILE_ID','lin')
        profile_or_404(pid)
        key='weixin:'+pid+':'+hashlib.sha256((body.user or 'single-demo-account').encode()).hexdigest()[:16]
        with profile_lock(pid):
            session=store.channel_session(pid,key,reset=clean in ('/new','新会话'))
            if clean in ('/new','新会话'):
                result={'reply':'已经开启新的会话，保存的长期记忆仍然可用。'}
            else:
                result=chat_inner(ChatInput(profile_id=pid,session_id=session['id'],message=clean))
        completion={'id':'chatcmpl-'+uid(),'object':'chat.completion','created':int(time.time()),'model':'parentclaw','choices':[{'index':0,'message':{'role':'assistant','content':result['reply']},'finish_reason':'stop'}]}
        if body.stream:
            def events():
                for delta,finish in [({'role':'assistant','content':result['reply']},None),({},'stop')]:
                    chunk={**completion,'object':'chat.completion.chunk','choices':[{'index':0,'delta':delta,'finish_reason':finish}]}
                    yield 'data: '+json.dumps(chunk,ensure_ascii=False)+'\n\n'
                yield 'data: [DONE]\n\n'
            return StreamingResponse(events(),media_type='text/event-stream')
        return completion

    @app.get('/')
    def index(): return FileResponse(ROOT/'app/static/index.html')
    app.mount('/static',StaticFiles(directory=ROOT/'app/static'),name='static')
    return app

app=create_app()
