/* script.js - add final cleanup: remove echoed "You:" lines, strip punctuation-only lines, de-duplicate consecutive lines */
const $ = s => document.querySelector(s);
const logEl = $('#log') || document.body;
const inputEl = $('#input') || document.querySelector('input[type="text"], textarea');
const sendBtn = $('#sendBtn') || document.querySelector('button[type="submit"]');
const clearBtn = $('#clearBtn');
const statusEl = $('#status');

function escHtml(s){ if (s === null || s === undefined) return ''; return String(s).replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c])); }

function appendMessage(role, rawText){
  const wrapper = document.createElement('div');
  wrapper.className = 'msg ' + (role === 'user' ? 'you' : 'ai');
  if(role === 'user') {
    wrapper.innerHTML = `<span class="label you">You:</span> ${escHtml(rawText)}`;
  } else {
    wrapper.innerHTML = `<span class="label ai">AI:</span> <span class="t" style="white-space:pre-wrap;"></span>`;
    wrapper.querySelector('.t').textContent = rawText || '';
  }
  logEl.appendChild(wrapper);
  logEl.scrollTop = logEl.scrollHeight;
  return wrapper;
}

function updateAssistantChunk(aiWrapper, chunk){
  if(!aiWrapper) return;
  const span = aiWrapper.querySelector('.t');
  if(!span) return;
  span.textContent += chunk;
  logEl.scrollTop = logEl.scrollHeight;
}

// New: helper to remove consecutive duplicate lines and unwanted short/punctuation lines
function normalizeLines(s){
  const lines = String(s).split(/\r?\n/).map(l => l.replace(/\u00A0/g,' ').trim());
  const out = [];
  for(let i=0;i<lines.length;i++){
    const cur = lines[i];
    if(!cur) { // preserve paragraph boundaries by pushing empty lines, but avoid many in a row
      if(out.length && out[out.length-1] === '') continue;
      out.push('');
      continue;
    }
    // remove lines that are just "You:" or "AI:" echoes
    if(/^\s*(You|AI)\s*[:\-]\s*$/i.test(cur)) continue;
    // remove lines that are only punctuation or commas (e.g., ",", "-", "[]", "[INS]")
    if(/^[\s\[\]\(\)\-—,;:.!"'`]+$/.test(cur)) continue;
    // skip if exactly same as previous pushed line (de-duplicate consecutive lines)
    if(out.length && out[out.length-1] === cur) continue;
    out.push(cur);
  }
  // collapse sequences of more than two blank lines into two
  let joined = out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
  return joined;
}

function finalizeAssistant(aiWrapper){
  if(!aiWrapper) return;
  const span = aiWrapper.querySelector('.t');
  if(!span) return;
  let s = span.textContent || '';
  // existing cleaning
  s = s.replace(/\[\/?INST\]/gi, '');
  s = s.replace(/\[INSERT\s*TEXT\]/gi, '');
  s = s.replace(/\[\s*(?:INS|IN|ST|ERT|T|EXT|INSERT)\s*\]/gi, '');
  // remove single leading numbered bullet at start of message
  s = s.replace(/^\s*\d{1,4}\s*[\.\)\-:\uFE19]\s*/m, '');
  // remove stray numeric line alone
  s = s.replace(/^[ \t]*\d{1,4}[ \t]*$(\r?\n)?/m, '');

  // Apply the line normalizer (de-duplication + punctuation-line removal)
  s = normalizeLines(s);

  // final trim
  s = s.replace(/^\s+|\s+$/g, '');
  span.textContent = s;
  logEl.scrollTop = logEl.scrollHeight;
}

function setStatus(s){ if(!statusEl) return; statusEl.textContent = s; }

function buildPayload(userText){ return { model: "orca-mini-3b-gguf2-q4_0", messages: [{ role: "user", content: userText }], stream: true }; }

function extractDataFrames(buffer){
  const frames = [];
  const re = /data:\s*(\[[^\]]*\]|\{[\s\S]*?\})(?=\s*data:|\s*$)/g;
  let m;
  while((m = re.exec(buffer)) !== null){
    frames.push({raw: m[0], payload: m[1], index: m.index, length: m[0].length});
  }
  return frames;
}

async function streamChat(userText){
  if(!userText) return;
  setStatus('Thinking...');
  sendBtn && (sendBtn.disabled = true);
  inputEl && (inputEl.disabled = true);

  const payload = buildPayload(userText);
  appendMessage('user', userText);
  const aiWrapper = appendMessage('assistant', '');

  try{
    const res = await fetch('/api/chat/sse', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    if(!res.ok){
      const text = await res.text();
      updateAssistantChunk(aiWrapper, '\n[error: ' + res.status + '] ' + text);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while(true){
      const { value, done } = await reader.read();
      if(done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = extractDataFrames(buffer);
      if(frames.length > 0){
        for(const f of frames){
          const payloadText = f.payload && f.payload.trim();
          if(!payloadText) continue;
          if(payloadText === '[DONE]'){
            finalizeAssistant(aiWrapper);
            setStatus('Ready');
            sendBtn && (sendBtn.disabled = false);
            inputEl && (inputEl.disabled = false);
            return;
          }
          try{
            const obj = JSON.parse(payloadText);
            if(obj && obj.token !== undefined){
              updateAssistantChunk(aiWrapper, obj.token);
            } else if(obj && obj.choices && obj.choices[0]){
              const c = obj.choices[0];
              const delta = c.delta || {};
              if(delta.content) updateAssistantChunk(aiWrapper, delta.content);
              else if(c.text) updateAssistantChunk(aiWrapper, c.text);
              else updateAssistantChunk(aiWrapper, JSON.stringify(obj));
            } else {
              updateAssistantChunk(aiWrapper, JSON.stringify(obj));
            }
          }catch(e){
            updateAssistantChunk(aiWrapper, payloadText);
          }
        }
        buffer = buffer.replace(/data:\s*(\[[^\]]*\]|\{[\s\S]*?\})(?=\s*data:|\s*$)/g, '');
      }

      if(buffer.length > 2000){
        updateAssistantChunk(aiWrapper, buffer);
        buffer = '';
      }
    }

    if(buffer){
      const frames = extractDataFrames(buffer);
      if(frames.length){
        for(const f of frames){
          try{
            const obj = JSON.parse(f.payload);
            if(obj && obj.token !== undefined) updateAssistantChunk(aiWrapper, obj.token);
          }catch(e){
            updateAssistantChunk(aiWrapper, f.payload);
          }
        }
      } else {
        updateAssistantChunk(aiWrapper, buffer);
      }
    }

    // final cleanup
    finalizeAssistant(aiWrapper);

  }catch(err){
    console.error(err);
    updateAssistantChunk(aiWrapper, '\n[error] ' + err.message);
  }finally{
    setStatus('Ready');
    sendBtn && (sendBtn.disabled = false);
    inputEl && (inputEl.disabled = false);
  }
}

if(sendBtn){
  sendBtn.addEventListener('click', ()=>{
    const text = inputEl ? inputEl.value.trim() : '';
    if(!text) return;
    if(inputEl) inputEl.value = '';
    streamChat(text);
  });
}
if(inputEl){
  inputEl.addEventListener('keydown', (e)=>{
    if(e.key === 'Enter' && !e.shiftKey){
      e.preventDefault();
      sendBtn && sendBtn.click();
    }
  });
}
if(clearBtn){
  clearBtn.addEventListener('click', ()=>{
    logEl.innerHTML = '';
    setStatus('Ready');
  });
}
setStatus('Ready');
