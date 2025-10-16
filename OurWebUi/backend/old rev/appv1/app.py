# -*- coding: utf-8 -*-
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse
from pydantic import BaseModel
import json, httpx

APP_NAME = "WebUI MVP"
VERSION = "0.2.2"
LLAMA_SERVER = "http://127.0.0.1:8081"  # llama_cpp.server

app = FastAPI(title=APP_NAME, version=VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

@app.get("/api/health")
def health():
    return {"ok": True, "app": APP_NAME, "version": VERSION, "llama_server": LLAMA_SERVER}

class ChatIn(BaseModel):
    messages: list[dict]
    params: dict | None = None

# keep JSON stub for testing
@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn, request: Request):
    return {"stream": ["Hello ", "from ", "your ", "backend!"], "echo": body.messages[-1] if body.messages else {}}

def to_prompt(messages: list[dict]) -> str:
    prompt = ""
    for m in messages:
        role = (m.get("role") or "user").lower()
        content = m.get("content","")
        if role == "system":     prompt += f"[SYSTEM] {content}\n"
        elif role == "assistant":prompt += f"[ASSISTANT] {content}\n"
        else:                    prompt += f"[USER] {content}\n"
    return prompt + "[ASSISTANT] "

@app.post("/api/chat/sse")
async def chat_sse(body: ChatIn, request: Request):
    params = body.params or {}
    prompt = to_prompt(body.messages or [])
    max_tokens  = int(params.get("max_tokens", 256))
    temperature = float(params.get("temperature", 0.7))
    top_p       = float(params.get("top_p", 0.9))

    client = httpx.AsyncClient(timeout=None)

    async def gen():
        try:
            payload = {
                "prompt": prompt,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "stream": True,
            }
            async with client.stream(
                "POST",
                f"{LLAMA_SERVER}/v1/completions",
                json=payload,
                headers={"Accept": "text/event-stream"},
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if await request.is_disconnected():
                        break
                    if not line or not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                        token = obj.get("choices", [{}])[0].get("text", "")
                        if token:
                            yield f"data: {json.dumps({'token': token})}\n\n"
                    except Exception:
                        # ignore malformed keep-alives, etc.
                        pass
                yield "data: [DONE]\n\n"
        finally:
            await client.aclose()

    return StreamingResponse(gen(), media_type="text/event-stream")

DEMO_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>WebUI MVP - Demo</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font:14px system-ui,sans-serif;margin:2rem;max-width:800px}textarea{width:100%;height:100px}
#log{white-space:pre-wrap;border:1px solid #ccc;padding:1rem;border-radius:8px;min-height:120px}
button{padding:.6rem 1rem;border-radius:8px;cursor:pointer}</style></head><body>
<h1>WebUI MVP - Demo</h1><p>This build proxies to your llama server at <code>127.0.0.1:8081</code>.</p>
<h3>JSON test</h3><textarea id="input">hello from our WebUI</textarea><br/><button id="btnJson">Send JSON</button><pre id="jsonOut"></pre>
<h3>SSE streaming test</h3><button id="btnSse">Start stream</button><div id="log"></div>
<script>
const $=s=>document.querySelector(s);
$('#btnJson').onclick=async()=>{
  const body={messages:[{role:'user',content:$('#input').value}]};
  const r=await fetch('/api/chat/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  $('#jsonOut').textContent=JSON.stringify(await r.json(),null,2);
};
$('#btnSse').onclick=async()=>{
  const body={messages:[{role:'user',content:$('#input').value}], params:{temperature:0.7, top_p:0.9, max_tokens:256}};
  const r=await fetch('/api/chat/sse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const reader=r.body.getReader(); const dec=new TextDecoder(); $('#log').textContent='';
  while(true){const {value,done}=await reader.read(); if(done) break; $('#log').textContent+=dec.decode(value,{stream:true});}
};
</script></body></html>"""
@app.get("/", response_class=HTMLResponse)
def demo(): return DEMO_HTML

