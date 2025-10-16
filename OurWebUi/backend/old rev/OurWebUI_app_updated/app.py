# backend/app.py
# OurWebUI Orca Mini backend — normalized streaming for llama.cpp (Orca Mini)
# Save as: C:\Users\M.Mendoza\Desktop\AI\OurWebUi\backend\app.py

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import httpx
import json
import asyncio
import re

# ---------- Config ----------
MODEL_NAME = "orca-mini-3b-gguf2-q4_0"
LLAMA_SERVER_CANDIDATES = [
    "http://127.0.0.1:8082/v1/chat/completions",
    "http://127.0.0.1:8082/v1/completions",
]
STRIP_TAGS = True  # if True, remove square-bracket tags like [INST] before sending to frontend
TIMEOUT_SECONDS = 300.0
# ----------------------------

# Resolve directories relative to this file (works regardless of uvicorn current dir)
BASE_DIR = Path(__file__).resolve().parent.parent  # OurWebUi/
FRONTEND_DIR = BASE_DIR / "frontend"
if not FRONTEND_DIR.exists():
    raise RuntimeError(f"Frontend directory not found at: {FRONTEND_DIR}")

app = FastAPI(title="OurWebUI Orca Mini Backend")
app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="app")

# simple helper to turn messages -> prompt for prompt-style endpoint
def messages_to_prompt(messages):
    out = []
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        out.append(f"{role.capitalize()}: {content}")
    out.append("AI:")
    return "\n".join(out)

def clean_token(token: str) -> str:
    if token is None:
        return token
    if STRIP_TAGS:
        # remove square-bracket tags like [INST], [/INST], etc.
        token = re.sub(r"\[[^\]]+\]", "", token)
    return token

async def stream_from_llama(payload, request: Request):
    """
    Try each URL in LLAMA_SERVER_CANDIDATES. For the first that responds with a 2xx,
    iterate its streaming lines and normalize into SSE frames:
      data: {"token": "<chunk>"}
    """
    async with httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT_SECONDS)) as client:
        for url in LLAMA_SERVER_CANDIDATES:
            try:
                async with client.stream("POST", url, json=payload) as resp:
                    status = resp.status_code
                    if status >= 400:
                        # debug info for operator
                        try:
                            body = await resp.aread()
                            print(f"[llama] {url} -> {status} : {body[:300]!r}")
                        except Exception:
                            print(f"[llama] {url} -> {status} (no body)")
                        continue

                    # success: iterate lines (SSE-style / newline-delimited JSON)
                    async for line in resp.aiter_lines():
                        # if the client disconnected (browser closed), stop iterating
                        if await request.is_disconnected():
                            print("⚠️ Client disconnected — aborting llama stream")
                            return

                        if not line:
                            continue

                        token = None
                        # common streaming JSON shapes used by llama.cpp:
                        # - {"choices":[{"delta":{"content":"..."}}, ...], ...}
                        # - {"choices":[{"text":"..."}], ...}
                        # - top-level {"text": "..."}
                        try:
                            obj = json.loads(line)
                            choices = obj.get("choices") if isinstance(obj, dict) else None
                            if choices and isinstance(choices, list) and len(choices) > 0:
                                c = choices[0]
                                # streaming chat delta
                                delta = c.get("delta") if isinstance(c, dict) else None
                                if isinstance(delta, dict) and delta.get("content") is not None:
                                    token = delta.get("content")
                                # completions incremental text
                                elif isinstance(c, dict) and c.get("text") is not None:
                                    token = c.get("text")
                                # final message content
                                else:
                                    msg = c.get("message") or {}
                                    if isinstance(msg, dict) and msg.get("content") is not None:
                                        token = msg.get("content")
                            # fallback: top-level text
                            if token is None and isinstance(obj, dict) and obj.get("text") is not None:
                                token = obj.get("text")
                        except Exception:
                            # not JSON — treat the raw line as a token
                            token = line

                        if token is not None:
                            # clean and ensure string
                            if not isinstance(token, str):
                                token = str(token)
                            token = clean_token(token)
                            # emit normalized SSE JSON frame
                            try:
                                yield f"data: {json.dumps({'token': token})}\n\n"
                            except Exception:
                                # as a safe fallback, send raw token
                                yield f"data: {json.dumps({'token': str(token)})}\n\n"

                    # finished iterating successful stream from this URL
                    return
            except httpx.ReadTimeout:
                print(f"[llama] timeout calling {url}; trying next candidate")
            except Exception as e:
                print(f"[llama] error calling {url}: {e}; trying next candidate")
                continue

    # none of the candidates worked
    yield 'data: {"error":"no working llama endpoint found"}\n\n'

@app.post("/api/chat/sse")
async def chat_stream(request: Request):
    """
    Accepts:
      - {"messages": [...], "params": {...}}  (chat-style), or
      - {"prompt": "...", "params": {...}}    (prompt-style)
    Forwards to llama server and returns normalized SSE.
    """
    data = await request.json()
    messages = data.get("messages", [])
    params = data.get("params", {}) or {}

    payload_chat = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": True,
        "temperature": params.get("temperature", 0.7),
        "top_p": params.get("top_p", 0.9),
        "max_tokens": params.get("max_tokens", 256),
    }

    prompt = messages_to_prompt(messages) if messages else data.get("prompt", "")
    payload_completions = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": True,
        "temperature": params.get("temperature", 0.7),
        "top_p": params.get("top_p", 0.9),
        "max_tokens": params.get("max_tokens", 256),
    }

    chosen_payload = payload_chat if messages else payload_completions

    return StreamingResponse(stream_from_llama(chosen_payload, request), media_type="text/event-stream")

@app.get("/api/health")
async def health():
    return {"ok": True, "model": MODEL_NAME, "status": "ready"}

@app.get("/")
async def root():
    return {"message": "OurWebUI Orca Mini backend running. Visit /app to chat."}
