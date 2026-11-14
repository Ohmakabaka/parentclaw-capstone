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
from .store import ROOT, Store, now, uid

load_dotenv(ROOT/'.env',override=False)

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


def create_app(db_path=None,provider=None):
    store=Store(db_path or os.getenv('PARENTCLAW_DB',str(ROOT/'data/parentclaw.sqlite3')))
    model=get_provider(provider)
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
        return {'status':'ok','provider':model.name,'model':model.model,'live_model':model.live,'weixin_status':os.getenv('WEIXIN_STATUS','not_connected'),'memory_store':'SQLite','version':'0.1.0'}

    @app.get('/api/profiles')
    def profiles(): return store.profiles()

    @app.put('/api/profiles/{pid}')
    def save_profile(pid: str,body: ProfileInput):
        profile_or_404(pid)
        with profile_lock(pid):
            updated=store.update_profile(pid,body.model_dump())
            reset_context(pid)
            return updated

    @app.post('/api/sessions')
    def new_session(body: SessionInput):
        profile_or_404(body.profile_id)
        return store.new_session(body.profile_id)

    @app.get('/api/sessions/{sid}/messages')
    def messages(sid: str):
        if not store.session(sid): raise HTTPException(404,'会话不存在')
        return store.messages(sid)

    @app.get('/api/profiles/{pid}/memories')
    def memories(pid: str):
        profile_or_404(pid)
        return store.memories(pid)

    @app.put('/api/profiles/{pid}/memories/{mid}')
    def edit_memory(pid: str,mid: str,body: MemoryInput):
        with profile_lock(pid):
            memory_or_404(pid,mid)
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
        transport=model.name
        save_match=re.match(r'^请记住\s*[：:]\s*(.+)$',body.message,re.S)
        recall_plant=bool(re.search(r'(盆栽|盆花).*(?:名字|取名|叫(?:什么|啥))|(?:名字|取名).*(?:盆栽|盆花)',body.message))
        if save_match:
            content=save_match.group(1).strip()
            if len(content)>2000: raise HTTPException(422,'记忆内容最多2000字')
            user_message=store.add_message(body.session_id,'user',body.message,'memory')
            # A new name for the same demo object replaces its active fact instead of keeping contradictions.
            if re.search(r'盆栽.*(?:叫|取名)',content):
                for old in current:
                    if re.search(r'盆栽.*(?:叫|取名)',old['content']): store.delete_memory(body.profile_id,old['id'])
                reset_context(body.profile_id)
            saved=[store.add_memory(body.profile_id,content,body.session_id,user_message['id'])]
            reply=f'记住啦：{content.rstrip("。！!")}。以后在新的会话里也可以问我。'
            sources=saved
            transport='memory'
        elif recall_plant and not body.generic:
            sources=[m for m in current if '盆栽' in m['content']]
            if sources:
                names=[]
                for m in sources:
                    match=re.search(r'(?:叫|名字(?:是|为)|取名(?:为|叫)?)\s*[“「\"\']?([^。！!？?，,\s”」\"\']+)',m['content'])
                    if match: names.append(match.group(1))
                reply=f'您给新种的盆栽取名叫“{names[-1]}”。这是您让我保存的记忆。' if names else '您保存的信息是：'+sources[-1]['content']
            else:
                reply='目前没有保存这盆植物的名字。您可以告诉我，并用“请记住：”开头保存。'
            transport='memory'
            store.add_message(body.session_id,'user',body.message,transport)
        else:
            # Never submit old memory snapshots or facts preceding a memory/profile edit.
            with store.connect() as db:
                row=db.execute('SELECT reset_at FROM context_resets WHERE profile_id=?',(body.profile_id,)).fetchone()
            cutoff=row['reset_at'] if row else ''
            prompt_history=[{'role':m['role'],'content':m['content']} for m in history if m['created_at']>cutoff and m['provider']!='memory'][-12:]
            try:
                reply=model.reply(profile,[] if body.generic else current,[] if body.generic else prompt_history,body.message,generic=body.generic)
            except ProviderError as exc:
                raise HTTPException(502,str(exc)) from exc
            sources=[] if body.generic else current
            store.add_message(body.session_id,'user',body.message,transport)
        assistant=store.add_message(body.session_id,'assistant',reply,transport,sources)
        return {'reply':reply,'session_id':body.session_id,'message_id':assistant['id'],'provider':transport,'sources':sources,'saved_memories':saved}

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
        value=user_messages[-1]
        if not isinstance(value,str) or not value.strip(): raise HTTPException(422,'仅支持文本')
        # Tencent channel wraps user text in metadata; use the configured sole demo identity.
        clean=re.sub(r'```(?:json)?\s*\{.*?\}\s*```','',value,flags=re.S).strip()
        for marker in ['请记住：','我给新种的盆栽取了什么名字？']:
            if marker in clean: clean=clean[clean.rfind(marker):].strip()
        pid=os.getenv('WEIXIN_PROFILE_ID','lin')
        profile_or_404(pid)
        key='weixin:'+pid+':'+hashlib.sha256((body.user or 'single-demo-account').encode()).hexdigest()[:16]
        with profile_lock(pid):
            session=store.channel_session(pid,key,reset=clean in ('/new','新会话'))
            if clean in ('/new','新会话'):
                result={'reply':'已经开启新的会话，保存的长期记忆仍然可用。'}
            else:
                result=chat_inner(ChatInput(profile_id=pid,session_id=session['id'],message=clean[-4000:]))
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
    app.mount('/demo-assets',StaticFiles(directory=ROOT/'demo_assets'),name='demo_assets')
    return app

app=create_app()
