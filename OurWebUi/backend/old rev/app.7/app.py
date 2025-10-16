# app.py  |  OurWebUI backend (Phase 2 - Resilient Chat Mode)
# ------------------------------------------------------------
# Enforces chat mode only (/v1/chat/completions)
# Adds safe SSE disconnect handling for Windows socket resets
# Prepares for Phase 3 (LAN + Auth)

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import httpx
import json
import asyncio

LLAMA_SERVER = "http://127.0.0.1:8082"
app = FastAPI()

app.mount("/app", StaticFiles(directory="frontend", html=True), name="app")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health():
    return {"ok": True, "app": "OurWebUI", "status": "running"}

@app.post("/api/chat/sse")
async def chat_sse(request: Request):
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    messages = data.get("messages", [])
    if not any(m["role"] == "system" for m in messages):
        messages.insert(0, {
            "role": "system",
            "content": "You are a companion AI. Reply only in English."
        })

    payload = {
        "model": "default",
        "messages": messages,
        "stream": True,
        "temperature": data.get("temperature", 0.1),
        "max_tokens": data.get("max_tokens", 512),
        "stop": ["[INST]", "[/INST]", "</s>"]
    }

    async def event_stream():
        async with httpx.AsyncClient(timeout=180) as client:
            try:
                async with client.stream("POST", f"{LLAMA_SERVER}/v1/chat/completions", json=payload) as r:
                    async for line in r.aiter_lines():
                        if line.startswith("data: "):
                            chunk = line[len("data: "):]
                            if chunk.strip() == "[DONE]":
                                yield "data: [DONE]\n\n"
                                break
                            try:
                                j = json.loads(chunk)
                                delta = j["choices"][0]["delta"].get("content", "")
                                if delta:
                                    yield f"data: {json.dumps({'token': delta})}\n\n"
                            except Exception:
                                continue
            except (httpx.ReadError, httpx.RemoteProtocolError, ConnectionResetError, asyncio.CancelledError):
                yield "data: [DONE]\n\n"
                return

    return StreamingResponse(event_stream(), media_type="text/event-stream")

@app.get("/")
async def root():
    return JSONResponse({"message": "OurWebUI backend active. Visit /app/ for UI."})


