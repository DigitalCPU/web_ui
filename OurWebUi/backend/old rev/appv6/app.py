# app.py  |  OurWebUI backend (Phase 2 patched for chat mode)
# ------------------------------------------------------------
# Forces /v1/chat/completions usage for llama.cpp
# Injects system message to avoid multilingual drift or raw completions
# Prepares clean base for Phase 3 (LAN + Auth)

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import httpx
import json
import asyncio

# === Configuration ===
LLAMA_SERVER = "http://127.0.0.1:8082"  # llama.cpp endpoint
app = FastAPI()

# Serve frontend
app.mount("/app", StaticFiles(directory="frontend", html=True), name="app")

# Allow CORS (local only for now)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Health check ---
@app.get("/api/health")
async def health():
    return {"ok": True, "app": "OurWebUI", "status": "running"}


# --- Chat endpoint (SSE) ---
@app.post("/api/chat/sse")
async def chat_sse(request: Request):
    """
    Accepts POST { "messages": [ {role, content}, ... ] }
    Streams tokens from llama.cpp /v1/chat/completions
    """

    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)

    messages = data.get("messages", [])
    # If no system message, inject one
    if not any(m["role"] == "system" for m in messages):
        messages.insert(0, {
            "role": "system",
            "content": "You are a helpful AI assistant. Reply only in English."
        })

    # Construct chat payload
    payload = {
        "model": "default",  # llama.cpp ignores if only one model is loaded
        "messages": messages,
        "stream": True,
        "temperature": data.get("temperature", 0.7),
        "max_tokens": data.get("max_tokens", 1024),
        "stop": ["[INST]", "[/INST]", "</s>"]
    }

    async def event_stream():
        async with httpx.AsyncClient(timeout=None) as client:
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

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# --- Root redirect ---
@app.get("/")
async def root():
    return JSONResponse({"message": "OurWebUI backend active. Visit /app/ for UI."})


# === Run instructions (for reference) ===
# PowerShell:
# cd "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"
# & ".venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 7860 --reload
