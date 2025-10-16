# backend/app.py
# OurWebUI Backend - Phase 2.5 (Normalized streaming for Orca Mini)
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
import httpx
import json
import asyncio
from pathlib import Path

# Resolve frontend directory relative to this file, so it works no matter where uvicorn is started from
BASE_DIR = Path(__file__).resolve().parent.parent  # project root (OurWebUi)
FRONTEND_DIR = BASE_DIR / "frontend"
if not FRONTEND_DIR.exists():
    raise RuntimeError(f"Frontend directory not found at: {FRONTEND_DIR}")

app = FastAPI(title="OurWebUI Orca Mini Backend")
app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="app")

# Try these endpoints in order.
LLAMA_SERVER_CANDIDATES = [
    "http://127.0.0.1:8082/v1/chat/completions",
    "http://127.0.0.1:8082/v1/completions",
]

@app.get("/api/health")
async def health():
    return {"ok": True, "model": "orca-mini-3b-gguf2-q4_0", "status": "ready"}

def messages_to_prompt(messages):
    out = []
    for m in messages:
        role = m.get("role","user")
        content = m.get("content","")
        out.append(f"{role.capitalize()}: {content}")
    out.append("AI:")
    return "\n".join(out)

async def stream_from_llama(payload, request: Request):
    async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
        for url in LLAMA_SERVER_CANDIDATES:
            try:
                async with client.stream("POST", url, json=payload) as resp:
                    status = resp.status_code
                    if status >= 400:
                        try:
                            txt = await resp.aread()
                            print(f"[llama] endpoint {url} responded {status}: {txt[:200]!r}")
                        except Exception:
                            print(f"[llama] endpoint {url} responded {status} and body unreadable.")
                        continue

                    async for line in resp.aiter_lines():
                        if await request.is_disconnected():
                            print("⚠️ Client disconnected (request). Aborting stream to llama.")
                            return
                        if not line:
                            continue

                        token = None
                        try:
                            obj = json.loads(line)
                            choices = obj.get("choices") if isinstance(obj, dict) else None
                            if choices and isinstance(choices, list) and len(choices)>0:
                                c = choices[0]
                                delta = c.get("delta") if isinstance(c, dict) else None
                                if isinstance(delta, dict) and delta.get("content"):
                                    token = delta.get("content")
                                elif isinstance(c, dict) and c.get("text"):
                                    token = c.get("text")
                                elif isinstance(c, dict):
                                    msg = c.get("message") or {}
                                    if isinstance(msg, dict):
                                        if msg.get("content"):
                                            token = msg.get("content")
                                        elif isinstance(msg.get("content", None), list):
                                            token = "".join(msg.get("content", []))
                            if token is None:
                                if isinstance(obj, dict) and obj.get("text"):
                                    token = obj.get("text")
                                elif isinstance(obj, str):
                                    token = obj
                        except Exception:
                            token = line

                        if token:
                            try:
                                if not isinstance(token, str):
                                    token = str(token)
                                yield f"data: {json.dumps({'token': token})}\n\n"
                            except Exception:
                                yield f"data: {json.dumps({'token': line})}\n\n"

                    await asyncio.sleep(0)
                    return
            except httpx.ReadTimeout:
                print(f"[llama] timeout calling {url}, try next candidate")
            except Exception as e:
                print(f"[llama] error calling {url}: {e}")
                continue
    yield 'data: {"error":"no working llama endpoint found"}\n\n'

@app.post("/api/chat/sse")
async def chat_stream(request: Request):
    data = await request.json()
    messages = data.get("messages", [])
    params = data.get("params", {}) or {}

    payload_chat = {
        "model": "orca-mini-3b-gguf2-q4_0",
        "messages": messages,
        "stream": True,
        "temperature": params.get("temperature", 0.7),
        "top_p": params.get("top_p", 0.9),
        "max_tokens": params.get("max_tokens", 256),
    }

    prompt = messages_to_prompt(messages) if messages else data.get("prompt", "")
    payload_completions = {
        "model": "orca-mini-3b-gguf2-q4_0",
        "prompt": prompt,
        "stream": True,
        "temperature": params.get("temperature", 0.7),
        "top_p": params.get("top_p", 0.9),
        "max_tokens": params.get("max_tokens", 256),
    }

    chosen_payload = payload_chat if messages else payload_completions

    return StreamingResponse(stream_from_llama(chosen_payload, request), media_type="text/event-stream")

@app.get("/")
async def root():
    return {"message": "OurWebUI Orca Mini backend running. Visit /app to chat."}
