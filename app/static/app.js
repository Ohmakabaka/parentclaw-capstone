'use strict';
const $ = selector => document.querySelector(selector);
const $$ = selector => Array.from(document.querySelectorAll(selector));
const state = { profiles: [], current: null, session: null, memories: [], busy: false, view: 'chat', health: null };
let toastTimer;
function el(tag, className, text) { const item = document.createElement(tag); if (className) item.className = className; if (text !== undefined) item.textContent = text; return item; }
function storageGet(key) { try { return localStorage.getItem(key); } catch { return null; } }
function storageSet(key, value) { try { localStorage.setItem(key, value); } catch { /* The app remains usable without browser storage. */ } }
function showError(error) { $('#global-error').textContent = error.message || String(error); $('#global-error').classList.remove('hidden'); }
function clearError() { $('#global-error').classList.add('hidden'); }
function toast(message) { clearTimeout(toastTimer); $('#toast').textContent = message; $('#toast').classList.remove('hidden'); toastTimer = setTimeout(() => $('#toast').classList.add('hidden'), 4000); }
async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
  let body; try { body = await response.json(); } catch { body = {}; }
  if (!response.ok) { const detail = typeof body.detail === 'string' ? body.detail : body.error; throw new Error(detail || `操作未完成（${response.status}），请稍后重试。`); }
  return body;
}
function dateText(value) { if (!value) return '刚刚'; const parsed = new Date(value); return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }); }
function shortId(value) { return value ? String(value).slice(0, 8) : '—'; }
function setBusy(value) { state.busy = value; $('#send-message').disabled = value; $('#new-session').disabled = value; $('#message-input').disabled = value; $$('.profile-button, .quick-prompts button').forEach(button => button.disabled = value); $('#generic-mode').disabled = value; }
function showView(view) {
  state.view = view;
  $$('.view').forEach(section => section.classList.toggle('hidden', section.id !== `view-${view}`));
  $$('.nav-button').forEach(button => { const active = button.dataset.view === view; button.classList.toggle('active', active); if (active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current'); });
  const copy = {chat:['陪伴，从记得开始。','聊聊生活的小事，也记住值得留下的心意。'],profile:['多了解一点，陪伴近一点。','从家人熟悉的称呼、兴趣和日常开始。'],memories:['把小事，记在心里。','每一条记忆都看得见，也由你来决定去留。']}[view];
  $('#page-title').textContent = copy[0]; $('#page-subtitle').textContent = copy[1];
}
function renderProfiles() {
  const list = $('#profiles-list'); list.replaceChildren();
  state.profiles.forEach((profile, index) => {
    const button = el('button', `profile-button${state.current?.id === profile.id ? ' selected' : ''}`); button.type = 'button'; button.dataset.profileId = profile.id;
    button.setAttribute('aria-label', `切换到${profile.name}`); button.setAttribute('aria-pressed', String(state.current?.id === profile.id));
    button.append(el('span', `avatar tone-${index}`, profile.name.slice(0,1)));
    const text = el('span'); text.append(el('strong', '', profile.name), el('small', '', (profile.interests || []).slice(0,2).join(' · '))); button.append(text);
    if (state.current?.id === profile.id) button.append(el('span', 'selected-mark', '✓'));
    button.disabled = state.busy; button.addEventListener('click', () => { if (!state.busy && profile.id !== state.current?.id) selectProfile(profile.id).catch(showError); }); list.append(button);
  });
}
function renderProfile() {
  const p = state.current; if (!p) return;
  $('#chat-name').textContent = p.name; $('#chat-avatar').textContent = p.name.slice(0,1); $('#chat-avatar').className = `avatar large tone-${state.profiles.findIndex(x => x.id === p.id)}`;
  $('#chat-interests').textContent = (p.interests || []).join(' · '); $('#preview-name').textContent = p.name; $('#preview-style').textContent = p.style;
  $('#preview-background').textContent = p.family_background; $('#preview-interests').replaceChildren(...(p.interests || []).map(interest => el('span','interest-tag',interest)));
  $('#profile-name').value = p.name; $('#profile-style').value = p.style; $('#profile-interests').value = (p.interests || []).join('、'); $('#profile-background').value = p.family_background;
  $('#memory-owner').textContent = p.name; $('#profile-save-status').textContent = '资料已从本地加载';
}
function renderWelcome() {
  const welcome = el('div','chat-welcome'); welcome.append(el('span','welcome-icon','✧'), el('h3','',`${state.current?.name || '您好'}，今天想聊点什么？`), el('p','', '一段空闲时光，一盆新种的绿植，或是今天想分享的小事。陪爸妈在这里，慢慢听您说。')); $('#chat-messages').replaceChildren(welcome);
}
function appendMessage(message) {
  const container = $('#chat-messages'); container.querySelector('.chat-welcome')?.remove();
  const row = el('div',`message ${message.role === 'user' ? 'user' : 'assistant'}`); row.dataset.role = message.role;
  row.append(el('span','message-avatar',message.role === 'user' ? (state.current?.name || '您').slice(0,1) : '陪'));
  const content = el('div','message-content'); content.append(el('div','message-name',message.role === 'user' ? state.current?.name || '您' : '陪爸妈'), el('div','message-bubble',message.content || message.reply || ''));
  if (message.role !== 'user') {
    if (message.provider) content.append(el('div','message-meta', message.provider === 'memory' ? '本地记忆服务' : ['mock','offline','demo','deterministic'].includes(message.provider) ? '离线演示 · 规则回复' : `模型回复 · ${message.provider}`));
    if (message.saved_memories?.length) content.append(el('div','saved-note',`✓ 已保存 ${message.saved_memories.length} 条长期记忆`));
    if (message.sources?.length) {
      const details = el('details','source-details'); details.append(el('summary','',message.provider === 'memory' ? `记忆依据 · ${message.sources.length} 条 · 查看来源` : `本次提供的记忆来源 · ${message.sources.length} 条`));
      const sourceBody = el('div','source-body'); message.sources.forEach(source => { const sourceItem = el('div','source-item',source.content || '记忆信息'); sourceItem.append(el('small','',`记忆 ${shortId(source.id)} · 来源会话 ${shortId(source.source_session_id)} · 更新 ${dateText(source.updated_at)}`)); sourceBody.append(sourceItem); }); details.append(sourceBody); content.append(details);
    }
  }
  row.append(content); container.append(row); container.scrollTop = container.scrollHeight;
}
async function newSession(announce = true) {
  state.session = await api('/api/sessions', {method:'POST',body:JSON.stringify({profile_id:state.current.id})});
  storageSet(`parentclaw.session.${state.current.id}`,state.session.id); $('#session-label').textContent = `新会话 · ${shortId(state.session.id)}`; renderWelcome(); if (announce) toast('新会话已开启，已保存的长期记忆仍可使用。');
}
async function selectProfile(id) {
  clearError(); setBusy(true);
  try {
    state.current = state.profiles.find(profile => profile.id === id) || state.profiles[0]; if (!state.current) throw new Error('未找到家庭档案，请检查服务是否已启动。');
    storageSet('parentclaw.profile',state.current.id); renderProfiles(); renderProfile(); $('#generic-mode').checked = false;
    const prior = storageGet(`parentclaw.session.${state.current.id}`);
    if (prior) {
      try { const messages = await api(`/api/sessions/${encodeURIComponent(prior)}/messages`); state.session = {id:prior,profile_id:state.current.id}; $('#session-label').textContent = `当前会话 · ${shortId(prior)}`; renderWelcome(); messages.forEach(appendMessage); }
      catch { await newSession(false); }
    } else await newSession(false);
    await loadMemories();
  } finally { setBusy(false); }
}
async function loadMemories() { state.memories = await api(`/api/profiles/${encodeURIComponent(state.current.id)}/memories`); renderMemories(); }
function memoryEmpty(compact) { const empty = el('div','memory-empty'); empty.append(el('span','empty-symbol','♡'),el('span','',compact ? '还没有记忆。聊聊想记住的小事吧。' : '这里还没有长期记忆。聊天时说“请记住：…”就可以留下一件小事。')); return empty; }
function renderMemories() {
  $('#memory-count').textContent = state.memories.length; $('#nav-memory-count').textContent = state.memories.length;
  const preview = $('#memory-preview-list'), full = $('#memory-full-list'); preview.replaceChildren(); full.replaceChildren();
  if (!state.memories.length) { preview.append(memoryEmpty(true)); full.append(memoryEmpty(false)); return; }
  state.memories.slice(0,3).forEach(memory => { const item = el('div','memory-item'); item.append(el('p','',memory.content),el('small','',`已保存 · ${dateText(memory.updated_at || memory.created_at)}`)); preview.append(item); });
  state.memories.forEach(memory => {
    const item = el('article','memory-item'); item.dataset.memoryId = memory.id;
    const top = el('div','memory-item-top'); const content = el('p','',memory.content); top.append(content);
    const actions = el('div','memory-actions'); const edit = el('button','','修改'); edit.type='button'; edit.setAttribute('aria-label',`修改记忆：${memory.content}`); const remove = el('button','delete-button','移除'); remove.type='button'; remove.setAttribute('aria-label',`移除记忆：${memory.content}`); actions.append(edit,remove); top.append(actions); item.append(top);
    item.append(el('div','memory-provenance',`记忆 ID：${memory.id}  ·  来源会话：${memory.source_session_id || '手动记录'}\n来源消息：${memory.source_message_id || '—'}  ·  最近更新：${dateText(memory.updated_at || memory.created_at)}`));
    edit.addEventListener('click', () => {
      if (item.querySelector('.memory-editor')) return;
      edit.disabled = true;
      const form = el('form','memory-editor'), field = el('textarea'); field.value = memory.content; field.required = true; field.maxLength = 2000; field.rows = 3; field.setAttribute('aria-label','修改记忆内容');
      const controls = el('div','memory-actions'); const cancel = el('button','','取消'); cancel.type='button'; const save = el('button','','保存修改'); save.type='submit'; controls.append(cancel,save); form.append(field,controls); item.append(form); field.focus();
      cancel.addEventListener('click',()=>{form.remove();edit.disabled=false;});
      form.addEventListener('submit', async event => {event.preventDefault(); if (!field.value.trim()) return; save.disabled=true; clearError(); try { await api(`/api/profiles/${encodeURIComponent(state.current.id)}/memories/${encodeURIComponent(memory.id)}`,{method:'PUT',body:JSON.stringify({content:field.value.trim()})}); await loadMemories(); toast('记忆已更新，新会话会使用修改后的信息。'); } catch(error){showError(error);save.disabled=false;} });
    });
    remove.addEventListener('click', async () => {
      if (remove.dataset.confirm !== 'true') { remove.dataset.confirm='true'; remove.textContent='确认移除'; setTimeout(()=>{remove.dataset.confirm='false';remove.textContent='移除';},5000); return; }
      remove.disabled=true; clearError(); try { await api(`/api/profiles/${encodeURIComponent(state.current.id)}/memories/${encodeURIComponent(memory.id)}`,{method:'DELETE'}); await loadMemories(); toast('记忆已移除，不会再用于新会话。'); } catch(error){showError(error);remove.disabled=false;}
    });
    full.append(item);
  });
}
async function sendMessage(event) {
  event.preventDefault(); const field = $('#message-input'); const message = field.value.trim(); if (!message || state.busy || !state.session) return;
  clearError(); setBusy(true); appendMessage({role:'user',content:message}); field.value='';
  const pending = el('div','typing-indicator','陪爸妈正在想一想…'); $('#chat-messages').append(pending); $('#chat-messages').scrollTop = $('#chat-messages').scrollHeight;
  try {
    const result = await api('/api/chat',{method:'POST',body:JSON.stringify({profile_id:state.current.id,session_id:state.session.id,message,generic:$('#generic-mode').checked})});
    pending.remove(); appendMessage({role:'assistant',content:result.reply,provider:result.provider,sources:result.sources,saved_memories:result.saved_memories}); $('#session-label').textContent = `当前会话 · ${shortId(result.session_id || state.session.id)}`; await loadMemories();
  } catch(error) { pending.remove(); showError(error); field.value=message; }
  finally {setBusy(false);field.focus();}
}
async function saveProfile(event) {
  event.preventDefault(); const button=$('#save-profile'); button.disabled=true; clearError();
  const profile={name:$('#profile-name').value.trim(),style:$('#profile-style').value.trim(),interests:$('#profile-interests').value.split(/[、,，;；\n]/).map(v=>v.trim()).filter(Boolean),family_background:$('#profile-background').value.trim()};
  try { const saved=await api(`/api/profiles/${encodeURIComponent(state.current.id)}`,{method:'PUT',body:JSON.stringify(profile)}); state.current=saved; state.profiles=state.profiles.map(p=>p.id===saved.id?saved:p); renderProfiles(); renderProfile(); $('#profile-save-status').textContent=`✓ 已保存 · ${new Date().toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})}`; toast('家庭档案已保存，接下来的回复将使用新配置。'); } catch(error){showError(error);} finally{button.disabled=false;}
}
async function start() {
  $$('.nav-button').forEach(button=>button.addEventListener('click',()=>showView(button.dataset.view)));
  $$('[data-open-view]').forEach(button=>button.addEventListener('click',()=>showView(button.dataset.openView)));
  $$('.quick-prompts button').forEach(button=>button.addEventListener('click',()=>{$('#message-input').value=button.dataset.prompt;$('#message-input').focus();}));
  $('#chat-form').addEventListener('submit',sendMessage); $('#profile-form').addEventListener('submit',saveProfile);
  $('#profile-form').addEventListener('input',()=>{$('#profile-save-status').textContent='有未保存的修改';});
  $('#message-input').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();$('#chat-form').requestSubmit();}});
  $('#new-session').addEventListener('click',async()=>{if(state.busy)return;clearError();setBusy(true);try{await newSession();}catch(error){showError(error);}finally{setBusy(false);}});
  $('#generic-mode').addEventListener('change',()=>toast($('#generic-mode').checked?'通用对照已开启：本次回复不使用家庭个性化配置。':'个性化陪伴已开启：回复会参考当前家庭档案。'));
  try {
    const [health,profiles]=await Promise.all([api('/api/health'),api('/api/profiles')]); state.health=health;state.profiles=profiles;
    $('#provider-badge').textContent=health.live_model?'模型服务 · 已配置':'离线演示 · 规则回复'; $('#provider-badge').classList.toggle('live',Boolean(health.live_model)); $('#provider-badge').title=health.model||health.provider||'';
    $('#weixin-badge').textContent=health.weixin_status==='connected'?'网页 + 微信已连接':'网页可用 · 微信待验证';
    await selectProfile(storageGet('parentclaw.profile')||profiles[0]?.id);
  } catch(error){$('#provider-badge').textContent='连接未完成';showError(error);}
}
start();
