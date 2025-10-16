from pathlib import Path
import json
import re
import asyncio
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from starlette.staticfiles import StaticFiles

# ---- Configuration ----
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
LLAMA_URL = "http://127.0.0.1:8082/v1/chat/completions"  # llama (Orca) server chat endpoint
# ------------------------

app = FastAPI(title="OurWebUI Backend (llama proxy)")

# mount frontend (if exists)
if FRONTEND_DIR.exists():
    app.mount("/app", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="app")
else:
    # if the frontend path is missing we still continue (uvicorn error avoided)
    print(f"[warning] frontend directory not found at: {FRONTEND_DIR!s}")

def clean_token(token: str) -> str:
    """Optional cleaning of tokens (strip tags etc). Keep simple."""
    if token is None:
        return token
    # remove bracketed tags like [INST] ... [/] which some models emit
    token = re.sub(r"\[[^\]]*\]", "", token)
    return token

async def stream_from_llama(payload: dict, request: Request) -> AsyncGenerator[str, None]:
    """
    Proxy a POST to the llama server and normalize the SSE-like outputs into:
      data: {"token":"..."}\n\n
    Handles cases where the llama server itself returns lines that begin with 'data: {...}'
    (possibly concatenated).
    """
    timeout = httpx.Timeout(300.0, read=300.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            async with client.stream("POST", LLAMA_URL, json=payload) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise HTTPException(status_code=502, detail=f"llama server error {resp.status_code}: {body[:500]!r}")

                # iterate text lines from llama server
                async for line in resp.aiter_lines():
                    # if client disconnected stop
                    if await request.is_disconnected():
                        return

                    if not line:
                        continue

                    # If server already emitted "data: ..." SSE frames (possibly concatenated),
                    # extract each payload and handle them separately.
                    if "data:" in line:
                        matches = re.findall(r'data:\s*(\[[^\]]*\]|\{.*?\})(?=\s*data:|\s*$)', line, flags=re.S)
                        if not matches:
                            # fallback treat whole line as token
                            token = clean_token(line)
                            yield f"data: {json.dumps({'token': token})}\n\n"
                            continue

                        for payload_item in matches:
                            if payload_item == "[DONE]":
                                yield "data: [DONE]\n\n"
                                return

                            token = None
                            try:
                                obj = json.loads(payload_item)
                                # try chat-style deltas
                                choices = obj.get("choices") if isinstance(obj, dict) else None
                                if choices and isinstance(choices, list) and len(choices) > 0:
                                    c = choices[0]
                                    delta = c.get("delta") if isinstance(c, dict) else None
                                    if isinstance(delta, dict) and delta.get("content") is not None:
                                        token = delta.get("content")
                                    elif isinstance(c, dict) and c.get("text") is not None:
                                        token = c.get("text")
                                    else:
                                        msg = c.get("message") or {}
                                        if isinstance(msg, dict) and msg.get("content") is not None:
                                            token = msg.get("content")
                                # fallback to top-level text
                                if token is None and isinstance(obj, dict) and obj.get("text") is not None:
                                    token = obj.get("text")
                            except Exception:
                                # not JSON, treat payload_item itself as token
                                token = payload_item

                            if token is not None:
                                if not isinstance(token, str):
                                    token = str(token)
                                token = clean_token(token)
                                yield f"data: {json.dumps({'token': token})}\n\n"
                        continue  # done with concatenated data:... entries

                    # Otherwise handle the single-line (non 'data:' prefixed) case
                    token = None
                    try:
                        obj = json.loads(line)
                        choices = obj.get("choices") if isinstance(obj, dict) else None
                        if choices and isinstance(choices, list) and len(choices) > 0:
                            c = choices[0]
                            delta = c.get("delta") if isinstance(c, dict) else None
                            if isinstance(delta, dict) and delta.get("content") is not None:
                                token = delta.get("content")
                            elif isinstance(c, dict) and c.get("text") is not None:
                                token = c.get("text")
                            else:
                                msg = c.get("message") or {}
                                if isinstance(msg, dict) and msg.get("content") is not None:
                                    token = msg.get("content")
                        if token is None and isinstance(obj, dict) and obj.get("text") is not None:
                            token = obj.get("text")
                    except Exception:
                        token = line

                    if token is not None:
                        if not isinstance(token, str):
                            token = str(token)
                        token = clean_token(token)
                        yield f"data: {json.dumps({'token': token})}\n\n"

        except httpx.RequestError as e:
            # network-level error to llama server
            yield f"data: {json.dumps({'error': f'llama request error: {e}'})}\n\n"
            return

@app.post("/api/chat/sse")
async def chat_sse(request: Request):
    """
    Receives a JSON chat request, proxies to llama model server, and returns SSE stream of normalized tokens.
    Expecting body like {"model":"...", "messages":[...], "stream": true}
    """
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid json body")

    async def event_generator():
        # Yield a ping so the browser can detect the stream
        yield ":\n\n"
        async for chunk in stream_from_llama(payload, request):
            yield chunk

        # final DONE frame (clients may expect it)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/api/health")
async def health():
    return JSONResponse({"ok": True, "model_server": LLAMA_URL})

# root openapi or docs left as default (uvicorn will expose /docs if you want)
