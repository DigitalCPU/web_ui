// frontend/script.js - updated to work with normalized tokens and flexible frames
const $ = s => document.querySelector(s);
const logEl = $('#log');
const inputEl = $('#input');
const sendBtn = $('#sendBtn');
const clearBtn = $('#clearBtn');
const statusEl = $('#status');

const STORAGE_KEY = 'ourwebui_chat_history';

function line(html, cls=""){ const d=document.createElement('div'); d.className='msg '+cls; d.innerHTML=html; logEl.appendChild(d); logEl.scrollTop=logEl.scrollHeight; return d; }
function esc(s){ return s.replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c])); }

function loadHistory(){
  try{
    const arr = JSON.parse(localStorage.getItem(STORAGE_KEY)||'[]');
    for(const m of arr){
      if(m.role==='user') line(`<span class="label you">You:</span> ${esc(m.content)}`,'you');
      else if(m.role==='assistant') line(`<span class="label ai">AI:</span> ${esc(m.content)}`,'ai');
    }
  }catch{}
}
function saveTurn(role, content){
  try{
    const arr = JSON.parse(localStorage.getItem(STORAGE_KEY)||'[]');
    arr.push({role, content});
    localStorage.setItem(STORAGE_KEY, JSON.stringify(arr));
  }catch{}
}

async function sendMessage(){
  const text=(inputEl.value||'').trim(); if(!text) return;

  line(`<span class="label you">You:</span> ${esc(text)}`,'you'); saveTurn('user', text);
  const aiDiv = line(`<span class="label ai">AI:</span> <span class="t"></span>`,'ai').querySelector('.t');

  // Build messages for chat endpoint
  const body = {
    messages:[
      { role: 'system', content: 'You are a helpful assistant. Reply in English only. Do not include any template tags.' },
      ...historyFromLog(),
      { role: 'user', content: text }
    ],
    params:{ temperature:0.7, top_p:0.9, max_tokens:256 }
  };

  inputEl.value=''; status('Connecting…');
  try{
    const r = await fetch('/api/chat/sse',{ method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    if(!r.body){ line('No response body from /api/chat/sse','error'); status('Error'); return; }
    const reader = r.body.getReader(); const dec=new TextDecoder(); let buf=''; status('Streaming…');
    while(true){
      const {value,done}=await reader.read(); if(done) break;
      buf += dec.decode(value,{stream:true});
      const frames = buf.split('\n\n'); buf = frames.pop();
      for(const fr of frames){
        const txt = fr.trim(); if(!txt.startsWith('data:')) continue;
        const payload = txt.slice(5).trim();
        if(payload === '[DONE]'){ buf=''; break; }
        try{
          const obj = JSON.parse(payload);
          // Support normalized frames { token: "..." } (preferred)
          let tok = '';
          if(obj.token) tok = obj.token;
          // Backwards-compat: support choices shape too
          else if(obj.choices && obj.choices.length){
            const c = obj.choices[0];
            if(c.delta && c.delta.content) tok = c.delta.content;
            else if(c.text) tok = c.text;
            else if(c.message && c.message.content) tok = c.message.content;
          }
          // If we found a token, append it. If not, attempt to append whole payload as fallback.
          if(tok) aiDiv.textContent += tok;
          else aiDiv.textContent += (typeof payload === 'string' ? payload : JSON.stringify(obj));
          logEl.scrollTop = logEl.scrollHeight;
        }catch(e){
          // Non-JSON text chunk — append raw
          aiDiv.textContent += payload;
          logEl.scrollTop = logEl.scrollHeight;
        }
      }
    }
    saveTurn('assistant', aiDiv.textContent);
    status('Ready');
  }catch(e){
    line('Stream error: '+esc(String(e)),'error'); status('Error');
  }
}

function historyFromLog(){
  // Derive a short history (last 6 messages max) so context stays small
  const out=[];
  const nodes = Array.from(logEl.querySelectorAll('.msg'));
  for (const n of nodes.slice(-6)){
    if(n.classList.contains('you')) out.push({role:'user', content:n.textContent.replace(/^You:\s*/,'')});
    if(n.classList.contains('ai')) out.push({role:'assistant', content:n.textContent.replace(/^AI:\s*/,'')});
  }
  return out;
}

function status(s){ statusEl.textContent = s; }

sendBtn.addEventListener('click', sendMessage);
inputEl.addEventListener('keydown', e=>{ if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); sendMessage(); } });
clearBtn.addEventListener('click', ()=>{ logEl.innerHTML=''; localStorage.removeItem(STORAGE_KEY); });

loadHistory();
