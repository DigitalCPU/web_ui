from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
import json, httpx

APP_NAME = "WebUI MVP"
VERSION = "0.2.3"
LLAMA_SERVER = "http://127.0.0.1:8082"  # <- match your running llama server port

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

# simple JSON stub for quick test
@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn):
    return {"stream": ["Hello ", "from ", "your ", "backend!"],
            "echo": body.messages[-1] if body.messages else {}}

def to_prompt(messages: list[dict]) -> str:
    prompt = ""
    for m in messages:
        role = (m.get("role") or "user").lower()
        content = m.get("content", "")
        if role == "system":     prompt += f"[SYSTEM] {content}\n"
        elif role == "assistant":prompt += f"[ASSISTANT] {content}\n"
        else:                    prompt += f"[USER] {content}\n"
    return prompt + "[ASSISTANT] "

@app.post("/api/chat/sse")
async def chat_sse(body: ChatIn, request: Request):
    params = body.params or {}
    payload = {
        "prompt": to_prompt(body.messages or []),
        "max_tokens": int(params.get("max_tokens", 128)),
        "temperature": float(params.get("temperature", 0.7)),
        "top_p": float(params.get("top_p", 0.9)),
        "stream": True,
    }

    client = httpx.AsyncClient(timeout=None)

    async def gen():
        try:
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
                        pass
                yield "data: [DONE]\n\n"
        finally:
            await client.aclose()

    return StreamingResponse(gen(), media_type="text/event-stream")

@app.get("/")
def root():
    return JSONResponse({"message": "Backend running. Use /api/health, /api/chat/stream, or POST /api/chat/sse"})
