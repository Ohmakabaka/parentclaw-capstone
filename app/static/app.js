'use strict';
const $ = selector => document.querySelector(selector);
const $$ = selector => Array.from(document.querySelectorAll(selector));
const state = { profiles: [], current: null, session: null, memories: [], busy: false, view: 'chat', health: null };
let toastTimer;
const profileForm = $('#profile-form');
const profileStatus = $('#profile-save-status');
let profileDirty = false;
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
function setBusy(value) { state.busy = value; $('#settings-open').disabled = value; $('#view-memories').inert = value; $('#save-profile').disabled = value; $('#send-message').disabled = value; $('#new-session').disabled = value; $('#message-input').disabled = value; $$('.profile-button, .quick-prompts button').forEach(button => button.disabled = value); $('#generic-mode').disabled = value; }
function showView(view) {
  if (view !== state.view && state.view === 'memories' && !leaveMemoryEditor()) return;
  if (view !== 'profile' && state.view === 'profile' && !leaveProfile()) return;
  if (state.view === view) return;
  state.view = view;
  clearError();
  window.scrollTo(0, 0);
  $$('.view').forEach(section => section.classList.toggle('hidden', section.id !== `view-${view}`));
  $$('.nav-button[data-view]').forEach(button => { const active = button.dataset.view === view; button.classList.toggle('active', active); if (active) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current'); });
  const copy = {chat:['日常聊天','聊聊近况，或记下一件小事。'],profile:[`${state.current?.name || '家人'}的家庭档案`,'保存后，下一条回复就会用上这些偏好。'],memories:['长期记忆','每一条记忆都看得见，也由你来决定去留。']}[view];
  if (view === 'chat') $('#chat-messages').scrollTop = $('#chat-messages').scrollHeight;
  if (view === 'memories' && !state.busy && state.current?.id === state.health?.weixin_profile_id) {
    setBusy(true);
    loadMemories().catch(showError).finally(() => setBusy(false));
  }
  $('#page-title').textContent = copy[0]; $('#page-subtitle').textContent = copy[1];
}
function renderProfiles() {
  const linked = state.profiles.find(p => p.id === state.health.weixin_profile_id);
  $('#weixin-badge').textContent = linked ? `微信对应档案 · ${linked.name}` : '网页聊天';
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
  $('#background-label').open = false;
  $('#background-label').hidden = !p.family_background;
  $('#preview-background').textContent = p.family_background; $('#preview-interests').replaceChildren(...(p.interests || []).map(interest => el('span','interest-tag',interest)));
  $('#profile-name').value = p.name; $('#profile-style').value = p.style; $('#profile-interests').value = (p.interests || []).join('、'); $('#profile-background').value = p.family_background;
  $('#memory-owner').textContent = p.name;
  if (state.view === 'profile') $('#page-title').textContent = `${p.name}的家庭档案`;
  if ($('.chat-welcome')) renderWelcome();
  updateProfileForm();
}
function updateProfileForm() {
  const fields = profileForm.elements;
  const p = state.current;
  profileDirty = fields.name.value !== p.name || fields.style.value !== p.style ||
    fields.interests.value !== p.interests.join('、') || fields.family_background.value !== p.family_background;
  for (const button of $$('.style-options button')) {
    button.setAttribute('aria-pressed', String(fields.style.value === button.dataset.style));
  }
  $('#undo-profile').hidden = !profileDirty;
  profileStatus.classList.remove('error');
  profileStatus.textContent = profileDirty ? '有未保存的修改' : '已保存';
  for (const field of profileForm.querySelectorAll('input, textarea')) field.setCustomValidity('');
}
function leaveProfile() {
  if (!profileDirty) return true;
  if (profileForm.inert) return false;
  if (!confirm('档案还没有保存。确定放弃修改并离开吗？')) return false;
  renderProfile();
  return true;
}
function renderWelcome() {
  const welcome = el('div','chat-welcome');
  const art = el('img', 'garden');
  art.src = '/static/garden.svg';
  art.alt = '';
  welcome.append(art, el('h3','',`${state.current.name}，今天想聊点什么？`),
    el('p','', '可以直接打字，也可以点下面的按钮开始。'));
  $('#chat-messages').replaceChildren(welcome);
}
function appendMessage(message) {
  const container = $('#chat-messages'); container.querySelector('.chat-welcome')?.remove();
  const row = el('div',`message ${message.role === 'user' ? 'user' : 'assistant'}`); row.dataset.role = message.role;
  row.append(el('span','message-avatar',message.role === 'user' ? (state.current?.name || '您').slice(0,1) : '陪'));
  const content = el('div','message-content');
  const bubble = el('div','message-bubble');
  const text = message.content || message.reply || '';
  if (message.role === 'assistant' && message.provider !== 'memory') {
    text.split(/\*\*([^*\n]+)\*\*/g).forEach((part, i) => bubble.append(i % 2 ? el('strong','',part) : part));
  } else bubble.textContent = text;
  content.append(el('div','message-name',message.role === 'user' ? state.current?.name || '您' : '陪爸妈'), bubble);
  if (message.role !== 'user') {
    const label = message.provider === 'memory' ? '本地记忆' :
      message.provider === 'offline' ? '离线演示' : 'AI 回复';
    content.append(el('div','message-meta', message.generic ? label + ' · 通用对照' : label));
    if (message.sources?.length) {
      const details = el('details','source-details'); details.append(el('summary','',message.provider === 'memory' ? `记忆依据 · ${message.sources.length} 条 · 查看来源` : `本次提供的记忆来源 · ${message.sources.length} 条`));
      const sourceBody = el('div','source-body');
      sourceBody.append(el('p','', '这里保留当时的内容。最新记录请看「长期记忆」。'));
       message.sources.forEach(source => { const sourceItem = el('div','source-item',source.content || '记忆信息'); sourceItem.append(el('small','',`记忆 ${shortId(source.id)} · 来源会话 ${shortId(source.source_session_id)} · 更新 ${dateText(source.updated_at)}`)); sourceBody.append(sourceItem); }); details.append(sourceBody); content.append(details);
    }
  }
  row.append(content); container.append(row); container.scrollTop = container.scrollHeight;
  return row;
}
function updateChatMode(generic = false) {
  $('#generic-mode').checked = generic;
  $('#session-label').textContent = generic ? '不用档案和记忆' : `个性化 · ${state.memories.length} 条记忆`;
  $('#session-label').title = state.session ? '会话 ' + shortId(state.session.id) : '';
}
async function newSession(announce = true) {
  state.session = await api('/api/sessions', {method:'POST',body:JSON.stringify({profile_id:state.current.id})});
  storageSet(`parentclaw.session.${state.current.id}`,state.session.id);
  updateChatMode();
  renderWelcome();
  if (announce) toast('已开启新会话，保留家庭档案和长期记忆。');
}
async function selectProfile(id) {
  if (!leaveProfile() || !leaveMemoryEditor()) return;
  if (($('#message-input').value.trim() || $('#memory-input').value.trim()) &&
      !confirm('还有没发送或保存的内容。确定放弃并切换家人吗？')) return;
  clearError(); setBusy(true);
  try {
    state.current = state.profiles.find(profile => profile.id === id) || state.profiles[0]; if (!state.current) throw new Error('未找到家庭档案，请检查服务是否已启动。');
    state.session = null;
    $('#message-input').value = '';
    $('#memory-input').value = '';
    $('#chat-messages').replaceChildren();
    state.memories = [];
    renderMemories();
    storageSet('parentclaw.profile',state.current.id); renderProfiles(); renderProfile();
    const prior = storageGet(`parentclaw.session.${state.current.id}`);
    if (prior) {
      try { const messages = await api(`/api/sessions/${encodeURIComponent(prior)}/messages?profile_id=${encodeURIComponent(state.current.id)}`); state.session = {id:prior,profile_id:state.current.id}; renderWelcome(); messages.forEach(appendMessage); }
      catch { await newSession(false); }
    } else await newSession(false);
    await loadMemories();
  } finally { setBusy(false); }
}
async function loadMemories() {
  state.memories = await api(`/api/profiles/${encodeURIComponent(state.current.id)}/memories`);
  state.memories.sort((a,b) => b.updated_at.localeCompare(a.updated_at));
  renderMemories();
  updateChatMode();
}
function leaveMemoryEditor() {
  const editor = $('#memory-full-list .memory-editor');
  if (!editor) return true;
  const field = editor.querySelector('textarea');
  if (field.value !== field.defaultValue && !confirm('这条记忆还没保存。确定放弃修改吗？')) return false;
  editor.querySelector('button[type=button]').click();
  return true;
}
function memoryEmpty(compact) { const empty = el('div','memory-empty'); empty.append(el('span','empty-symbol','♡'),el('span','',compact ? '还没有记忆。聊聊想记住的小事吧。' : '还没有保存的记忆。也可以在聊天时用“请记住：”开头保存。')); return empty; }
function renderMemories() {
  $('#memory-count').textContent = state.memories.length; $('#nav-memory-count').textContent = state.memories.length;
  const preview = $('#memory-preview-list'), full = $('#memory-full-list'); preview.replaceChildren(); full.replaceChildren();
  if (!state.memories.length) { preview.append(memoryEmpty(true)); full.append(memoryEmpty(false)); return; }
  state.memories.slice(0,3).forEach(memory => { const item = el('div','memory-item'); item.append(el('p','',memory.content),el('small','',`已保存 · ${dateText(memory.updated_at || memory.created_at)}`)); preview.append(item); });
  state.memories.forEach(memory => {
    const item = el('article','memory-item'); item.dataset.memoryId = memory.id;
    const top = el('div','memory-item-top'); const content = el('p','',memory.content); top.append(content);
    const actions = el('div','memory-actions'); const edit = el('button','','修改'); edit.type='button'; edit.setAttribute('aria-label',`修改记忆：${memory.content}`); const remove = el('button','delete-button','移除'); remove.type='button'; remove.setAttribute('aria-label',`移除记忆：${memory.content}`); actions.append(edit,remove); top.append(actions); item.append(top);
    const details = el('details','memory-provenance');
    details.append(el('summary','',`更新于 ${dateText(memory.updated_at)} · 查看来源`),
      el('div','',`保存于 ${dateText(memory.created_at)} · 会话 ${shortId(memory.source_session_id)} · 消息 ${shortId(memory.source_message_id)}`));
    item.append(details);
    edit.addEventListener('click', () => {
      if (!leaveMemoryEditor()) return;
      edit.disabled = remove.disabled = true;
      const form = el('form','memory-editor'), field = el('textarea');
      field.defaultValue = memory.content;
      field.required = true;
      field.maxLength = 2000;
      field.rows = 3;
      field.setAttribute('aria-label','修改记忆内容');
      const controls = el('div','memory-actions'), cancel = el('button','','取消'), save = el('button','button primary','保存修改');
      cancel.type = 'button';
      save.type = 'submit';
      controls.append(cancel,save);
      form.append(field,controls);
      item.append(form);
      field.focus();
      cancel.addEventListener('click', () => { form.remove(); edit.disabled = remove.disabled = false; });
      form.addEventListener('submit', event => {
        event.preventDefault();
        const text = field.value.trim();
        if (text) changeMemory(memory, text);
        else showError(new Error('记忆内容不能为空。'));
      });
    });
    remove.addEventListener('click', () => {
      if (remove.dataset.confirm === 'true') {
        if (leaveMemoryEditor()) changeMemory(memory, null);
        return;
      }
      remove.dataset.confirm = 'true';
      remove.textContent = '确认移除';
      remove.setAttribute('aria-label',`确认移除：${memory.content}`);
      setTimeout(() => {
        remove.dataset.confirm = 'false';
        remove.textContent = '移除';
        remove.setAttribute('aria-label',`移除记忆：${memory.content}`);
      }, 5000);
    });
    full.append(item);
  });
}
async function changeMemory(memory, content) {
  const path = `/api/profiles/${encodeURIComponent(memory.profile_id)}/memories/${encodeURIComponent(memory.id)}`;
  clearError();
  setBusy(true);
  try {
    await api(path, content === null ? {method:'DELETE'} : {method:'PUT',body:JSON.stringify({content})});
    await loadMemories();
    toast(content === null ? '记忆已移除。' : '记忆已更新。');
  } catch (error) { showError(error); }
  finally { setBusy(false); }
}
async function sendMessage(event) {
  event.preventDefault();
  const fromMemory = event.currentTarget.id === 'memory-form';
  if (fromMemory && !leaveMemoryEditor()) return;
  const field = $(fromMemory ? '#memory-input' : '#message-input');
  const draft = field.value.trim();
  if (state.busy || !state.session) return;
  if (!draft) {
    showError(new Error(fromMemory ? '请写下您想记住的事。' : '请输入消息。'));
    return;
  }
  const message = fromMemory && !/^请记住\s*[：:]/.test(draft) ? '请记住：' + draft : draft;
  clearError(); setBusy(true);
  const userRow = appendMessage({role:'user',content:message});
  field.value='';
  const pending = el('div','typing-indicator','陪爸妈正在想一想…'); $('#chat-messages').append(pending); $('#chat-messages').scrollTop = $('#chat-messages').scrollHeight;
  try {
    const result = await api('/api/chat',{method:'POST',body:JSON.stringify({profile_id:state.current.id,session_id:state.session.id,message,generic:$('#generic-mode').checked})});
    pending.remove();
    appendMessage({role:'assistant', ...result});
    updateChatMode();
    if (fromMemory) toast(result.saved_memories.length ? '已保存这条记忆。' : '这件事已经记下了。');
    if (result.provider === 'memory') await loadMemories().catch(showError);
  } catch(error) {
    pending.remove();
    userRow.remove();
    if (!$('#chat-messages').childElementCount) renderWelcome();
    field.value=draft;
    showError(error);
  } finally {setBusy(false);field.focus();}
}
async function saveProfile(event) {
  event.preventDefault();
  if (state.busy || !state.current) return;
  const fields = profileForm.elements;
  const profile = {
    name: fields.name.value.trim(),
    interests: [...new Set(fields.interests.value.split(/[、,，;；\n]/).map(v => v.trim()).filter(Boolean))],
    style: fields.style.value.trim(),
    family_background: fields.family_background.value.trim()
  };
  if (!profile.name) fields.name.setCustomValidity('请填写称呼，例如林阿姨。');
  if (!profile.interests.length) fields.interests.setCustomValidity('请填写至少一项兴趣。');
  if (profile.interests.length > 20) fields.interests.setCustomValidity('最多填写 20 项兴趣。');
  if (profile.interests.some(item => item.length > 80)) fields.interests.setCustomValidity('每项兴趣请控制在 80 字以内。');
  if (!profile.style) fields.style.setCustomValidity('请选择一种回答方式，或写下您的偏好。');
  if (!profileForm.reportValidity()) return;

  clearError();
  setBusy(true);
  profileForm.inert = true;
  profileStatus.textContent = '正在保存…';
  try {
    const saved = await api(`/api/profiles/${encodeURIComponent(state.current.id)}`, {
      method: 'PUT', body: JSON.stringify(profile)
    });
    state.current = saved;
    state.profiles = state.profiles.map(p => p.id === saved.id ? saved : p);
    renderProfiles();
    renderProfile();
    updateChatMode();
    showView('chat');
    toast(`已保存${saved.name}的档案，已开启个性化聊天。`);
  } catch (error) {
    profileStatus.classList.add('error');
    profileStatus.textContent = `未保存，请重试。${error.message}`;
  } finally {
    profileForm.inert = false;
    setBusy(false);
  }
}
function displayProvider(health) {
  state.health = health;
  const badge = $('#provider-badge');
  badge.textContent = health.live_model ? '在线 AI' : '离线演示 · 规则回复';
  badge.classList.toggle('live', health.live_model);
  badge.title = health.model;
}

const settingsDialog = $('#settings-dialog');
const settingsForm = $('#settings-form');
const online = $('#online'), endpoint = $('#endpoint'), apiKey = $('#api-key');
let savedSettings;
function updateSettings() {
  const reuse = savedSettings.has_key && endpoint.value.trim().replace(/\/+$/, '') === savedSettings.endpoint.replace(/\/+$/, '');
  $('#online-fields').hidden = !online.checked;
  for (const input of $$('#online-fields input')) input.disabled = !online.checked;
  apiKey.required = !reuse;
  apiKey.placeholder = reuse ? '已保存，留空继续使用' : '输入此地址对应的密钥';
  $('#key-hint').textContent = '密钥保存在本机 .env 文件中。更换服务地址需重新填写。';
  $('#settings-note').textContent = online.checked ?
    '验证只发送一句测试消息。保存后所有档案和微信都会使用此服务，在线对话会发送档案和有效记忆。' :
    '离线演示只使用本地规则，保留已保存的在线配置。';
  $('#settings-save').textContent = online.checked ? '验证并保存' : '保存离线模式';
  $('#settings-result').textContent = '';
}
$('#settings-open').addEventListener('click', async () => {
  if (state.busy) return;
  try {
    savedSettings = await api('/api/settings');
    if (savedSettings.managed) return toast('当前模型由 OpenClaw 管理，请在网关中调整。');
    online.checked = savedSettings.online;
    endpoint.value = savedSettings.endpoint;
    $('#model-name').value = savedSettings.model;
    updateSettings();
    settingsDialog.showModal();
  } catch (error) { showError(error); }
});
online.addEventListener('change', updateSettings);
endpoint.addEventListener('input', () => { apiKey.value = ''; updateSettings(); });
$('#settings-close').addEventListener('click', () => settingsDialog.close());
settingsDialog.addEventListener('close', () => settingsForm.reset());
settingsDialog.addEventListener('cancel', event => { if (settingsForm.inert) event.preventDefault(); });
settingsForm.addEventListener('submit', async event => {
  event.preventDefault();
  const data = {online:online.checked, endpoint:endpoint.value, model:$('#model-name').value, key:apiKey.value};
  settingsForm.inert = true;
  $('#settings-result').textContent = online.checked ? '正在验证连接，请稍候…' : '正在保存…';
  try {
    displayProvider(await api('/api/settings', {method:'PUT', body:JSON.stringify(data)}));
    settingsDialog.close();
    toast(data.online ? '连接验证成功，已启用在线 AI。' : '已切换到离线演示。');
  } catch (error) {
    $('#settings-result').textContent = error.message + ' 原有配置未更改。';
  } finally { settingsForm.inert = false; }
});

async function start() {
  profileForm.inert = true;
  $$('.nav-button[data-view]').forEach(button=>button.addEventListener('click',()=>showView(button.dataset.view)));
  $$('[data-open-view]').forEach(button=>button.addEventListener('click',event=>{
    event.preventDefault();
    showView(button.dataset.openView);
  }));
  $$('.quick-prompts button').forEach(button => button.addEventListener('click', () => {
    const field = $('#message-input');
    const prompt = button.dataset.prompt;
    if (prompt === '请记住：') field.value = prompt + field.value.replace(/^请记住\s*[：:]\s*/, '');
    else {
      if (field.value.trim() && field.value !== prompt && !confirm('要用这句话替换还没发送的内容吗？')) return;
      field.value = prompt;
    }
    if (prompt === '请记住：' || prompt.includes('记得')) updateChatMode();
    field.focus();
  }));
  $('#memory-form').addEventListener('submit',sendMessage);
  $('#chat-form').addEventListener('submit',sendMessage); $('#profile-form').addEventListener('submit',saveProfile);
  profileForm.addEventListener('input', updateProfileForm);
  $('#undo-profile').addEventListener('click', renderProfile);
  $$('.style-options button').forEach(button => button.addEventListener('click', () => {
    $('#profile-style').value = button.dataset.style;
    updateProfileForm();
  }));
  $('#message-input').addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();$('#chat-form').requestSubmit();}});
  $('#new-session').addEventListener('click',async()=>{if(state.busy)return;clearError();setBusy(true);try{await newSession();}catch(error){showError(error);}finally{setBusy(false);}});
  $('#generic-mode').addEventListener('change', event => updateChatMode(event.target.checked));
  try {
    const [health,profiles]=await Promise.all([api('/api/health'),api('/api/profiles')]); state.profiles=profiles;
    displayProvider(health);
    profileForm.inert = false;
    await selectProfile(storageGet('parentclaw.profile')||profiles[0]?.id);
  } catch(error){$('#provider-badge').textContent='连接未完成';showError(error);}
}
start();
