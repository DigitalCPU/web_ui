// frontend/script.js - Updated frontend for OurWebUI
// Location expected: C:\Users\M.Mendoza\Desktop\AI\OurWebUi\frontend\script.js
// Behavior: supports normalized SSE frames {"token":"..."} and falls back to choices[].delta.content / choices[].text
// It preserves spaces/newlines and stores chat history in localStorage.

const $ = s => document.querySelector(s);
const logEl = $('#log');
const inputEl = $('#input');
const sendBtn = $('#sendBtn');
const clearBtn = $('#clearBtn');
const statusEl = $('#status');

const STORAGE_KEY = 'ourwebui_chat_history_v1';

function escHtml(s){
  return s.replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
}

function appendMessage(role, rawText){
  // role: 'user' or 'assistant'
  const wrapper = document.createElement('div');
  wrapper.className = 'msg ' + (role === 'user' ? 'you' : 'ai');
  if(role === 'user') {
    wrapper.innerHTML = `<span class="label you">You:</span> ${escHtml(rawText)}`;
  } else {
    // For assistant we create a container with a <pre> like area so newlines show naturally
    const content = escHtml(rawText).replace(/\n/g, '<br/>');
    wrapper.innerHTML = `<span class="label ai">AI:</span> <span class="t">${content}</span>`;
  }
  logEl.appendChild(wrapper);
  logEl.scrollTop = logEl.scrollHeight;
  return wrapper;
}

function updateAssistantChunk(aiWrapper, chunk){
  // aiWrapper is the element returned by appendMessage('assistant', '')
  const span = aiWrapper.querySelector('.t');
  // decode HTML entities safely by setting textContent on a temporary node then reading innerHTML
  // but here we preserve raw chunk which may include spaces and newlines
  // Append chunk directly to textContent so spacing/newlines are preserved
  span.textContent = (span.textContent || '') + chunk;
  logEl.scrollTop = logEl.scrollHeight;
}

function loadHistory(){
  try{
    const arr = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    for(const m of arr){
      appendMessage(m.role === 'user' ? 'user' : 'assistant', m.content);
    }
  }catch(e){
    console.warn('Failed to load history', e);
  }
}

function saveTurn(role, content){
  try{
    const arr = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
    arr.push({role, content});
    // keep last 200 messages max to avoid huge storage use
    if(arr.length > 200) arr.splice(0, arr.length - 200);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(arr));
  }catch(e){
    console.warn('Failed to save history', e);
  }
}

function lastMessagesForContext(maxTurns=6){
  const out = [];
  const nodes = Array.from(logEl.querySelectorAll('.msg'));
  // extract role and content text (not labels)
  for(const n of nodes.slice(-maxTurns)){
    if(n.classList.contains('you')) {
      // remove label "You:"
      const txt = n.textContent.replace(/^You:\s*/, '');
      out.push({role:'user', content: txt});
    }
    if(n.classList.contains('ai')) {
      const txt = n.textContent.replace(/^AI:\s*/, '');
      out.push({role:'assistant', content: txt});
    }
  }
  return out;
}

function setStatus(s){
  if(statusEl) statusEl.textContent = s;
}

async function sendMessage(){
  const text = (inputEl.value || '').trim();
  if(!text) return;
  // Append user message to UI and history
  appendMessage('user', text);
  saveTurn('user', text);

  // create assistant placeholder and keep reference for streaming updates
  const aiWrapper = appendMessage('assistant', '');
  // clear input
  inputEl.value = '';
  setStatus('Connecting...');

  const body = {
    messages: [
      { role: 'system', content: 'You are a helpful assistant. Answer concisely.' },
      ...lastMessagesForContext(6),
      { role: 'user', content: text }
    ],
    params: { temperature: 0.7, top_p: 0.9, max_tokens: 512 }
  };

  try{
    const resp = await fetch('/api/chat/sse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    if(!resp.body){
      setStatus('No response body');
      appendMessage('assistant', '[No response body]');
      return;
    }
    setStatus('Streaming...');

    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = '';
    let done = false;

    while(!done){
      const {value, done: streamDone} = await reader.read();
      if(streamDone) break;
      buf += dec.decode(value, {stream: true});
      // SSE frames are separated by double newlines; process complete frames only
      const parts = buf.split('\n\n');
      buf = parts.pop(); // remaining partial
      for(const part of parts){
        const line = part.trim();
        if(!line.startsWith('data:')) continue;
        const payload = line.slice(5).trim();
        if(payload === '[DONE]'){
          done = true;
          break;
        }
        // Try parse JSON; handle normalized and raw shapes
        try{
          const obj = JSON.parse(payload);
          // Preferred normalized form: { token: "..." }
          let tok = null;
          if(obj.token !== undefined && obj.token !== null){
            tok = obj.token;
          } else if(obj.choices && obj.choices.length){
            const c = obj.choices[0];
            if(c.delta && c.delta.content !== undefined && c.delta.content !== null){
              tok = c.delta.content;
            } else if(c.text !== undefined && c.text !== null){
              tok = c.text;
            } else if(c.message && c.message.content !== undefined && c.message.content !== null){
              tok = c.message.content;
            }
          } else if(typeof obj === 'string'){
            tok = obj;
          }

          if(tok !== null){
            updateAssistantChunk(aiWrapper, tok);
          } else {
            // no token found; append raw payload for debugging
            updateAssistantChunk(aiWrapper, JSON.stringify(obj));
          }
        }catch(e){
          // Non-JSON payload, append raw
          updateAssistantChunk(aiWrapper, payload);
        }
      }
    }

    // Stream ended; save assistant content to history
    const finalText = aiWrapper.textContent.replace(/^AI:\s*/, '');
    saveTurn('assistant', finalText);
    setStatus('Ready');
  }catch(e){
    console.error('Stream error', e);
    setStatus('Error');
    updateAssistantChunk(aiWrapper, `\n\n[Stream error: ${e}]`);
  }
}

// Event bindings
if(sendBtn) sendBtn.addEventListener('click', sendMessage);
if(inputEl) inputEl.addEventListener('keydown', (ev) => {
  if(ev.key === 'Enter' && !ev.shiftKey){
    ev.preventDefault();
    sendMessage();
  }
});
if(clearBtn) clearBtn.addEventListener('click', () => {
  logEl.innerHTML = '';
  localStorage.removeItem(STORAGE_KEY);
  setStatus('Ready');
});

// Startup
setStatus('Ready');
loadHistory();
