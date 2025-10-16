// Minimal chat with SSE parsing + model loader + visible errors
const $ = s => document.querySelector(s);
const logEl = $('#log');
const inputEl = $('#input');
const sendBtn = $('#sendBtn');
const modelSel = $('#modelSelect');
const loadBtn = $('#loadBtn');

function line(html, cls=""){ const d=document.createElement('div'); d.className=`msg ${cls}`; d.innerHTML=html; logEl.appendChild(d); logEl.scrollTop=logEl.scrollHeight; return d; }
function esc(s){ return s.replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c])); }

async function refreshModels() {
  try {
    const r = await fetch('/api/models');
    const j = await r.json();
    modelSel.innerHTML = '';
    for (const m of (j.models || [])) {
      const opt = document.createElement('option');
      opt.value = m.path;
      opt.textContent = m.name + (m.size_mb ? ` (${m.size_mb} MB)` : '');
      modelSel.appendChild(opt);
    }
  } catch (e) {
    line('Failed to load models list', 'error');
  }
}

async function loadSelectedModel() {
  const path = modelSel.value;
  if (!path) return;
  line(`Loading model: ${esc(path)} ...`, 'status');
  const body = { path, n_ctx: 4096, n_threads: 8, n_gpu_layers: 0 };
  try {
    const r = await fetch('/api/models/load', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const j = await r.json();
    if (j.ok || (j.launched && j.launched.ok)) {
      line('Model load request sent. If llama server restarts, wait a few seconds.', 'status');
    } else {
      line('Model load failed: ' + esc(JSON.stringify(j)), 'error');
    }
  } catch (e) {
    line('Model load error: ' + esc(String(e)), 'error');
  }
}

async function sendMessage() {
  const text = (inputEl.value || '').trim();
  if (!text) return;

  line(`<span class="label you">You:</span> <span class="userMsg">${esc(text)}</span>`, 'you');
  const ai = line(`<span class="label ai">AI:</span> <span class="msgtext"></span>`, 'ai').querySelector('.msgtext');

  const body = {
    messages: [{ role: 'user', content: text }],
    params: { temperature: 0.7, top_p: 0.9, max_tokens: 256 }
  };

  try {
    const r = await fetch('/api/chat/sse', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    if (!r.body) { line('No response body from /api/chat/sse', 'error'); return; }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });

      const frames = buf.split('\\n\\n');
      buf = frames.pop();
      for (const fr of frames) {
        const lineTxt = fr.trim();
        if (!lineTxt.startsWith('data:')) continue;
        const payload = lineTxt.slice(5).trim();
        if (payload === '[DONE]') { buf=''; break; }
        try {
          const obj = JSON.parse(payload);
          const tok = (obj.token ?? '').replace(/\\r?\\n/g, '\\n');
          ai.textContent += tok;
          logEl.scrollTop = logEl.scrollHeight;
        } catch {}
      }
    }
  } catch (e) {
    line('Stream error: ' + esc(String(e)), 'error');
  } finally {
    inputEl.value = '';
  }
}

sendBtn.addEventListener('click', sendMessage);
inputEl.addEventListener('keydown', e=>{ if(e.key==='Enter' && !e.shiftKey){ e.preventDefault(); sendMessage(); } });
loadBtn.addEventListener('click', loadSelectedModel);

refreshModels();
