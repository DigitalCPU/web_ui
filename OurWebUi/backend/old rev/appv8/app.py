# ==========================================================
# OurWebUI Backend Service - Stable Version
# Author: Alina (for Michael)
# Description: FastAPI backend connecting WebUI to llama.cpp
# ==========================================================

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
import httpx
import json
import asyncio

# ----------------------------------------------------------
# FastAPI App Configuration
# ----------------------------------------------------------
app = FastAPI()
app.mount("/app", StaticFiles(directory="frontend", html=True), name="app")

# Model server configuration
LLAMA_SERVER_URL = "http://127.0.0.1:8082/v1/chat/completions"

# ----------------------------------------------------------
# Health Check Endpoint
# ----------------------------------------------------------
@app.get("/api/health")
async def health():
    return {"ok": True, "app": "OurWebUI", "status": "running"}

# ----------------------------------------------------------
# Chat Stream Endpoint (SSE)
# ----------------------------------------------------------

@app.post("/api/chat/sse")

async def chat_stream(request: Request):
    data = await request.json()
    user_message = data.get("message", "")

    # Build plain text prompt
    prompt = f"User: {user_message}\nAI:"

    payload = {
        "model": "orca-mini-3b-gguf2-q4_0",
        "prompt": prompt,
        "temperature": 0.55,
        "max_tokens": 512,
        "top_p": 0.9,
        "stream": True,
    }

    async def event_stream():
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180.0)) as client:
                async with client.stream("POST", "http://127.0.0.1:8082/v1/completions", json=payload) as response:
                    async for line in response.aiter_lines():
                        if await request.is_disconnected():
                            print("⚠️ Client disconnected, stopping stream.")
                            break
                        if line:
                            yield f"data: {line}\n\n"
        except httpx.ReadError:
            print("⚠️ Connection to model server closed early (ReadError).")
        except httpx.ConnectError:
            print("❌ Could not connect to llama.cpp server.")
        except Exception as e:
            print(f"⚠️ Stream error: {e}")
        finally:
            yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")



# ----------------------------------------------------------
# Root Redirect
# ----------------------------------------------------------
@app.get("/")
async def root():
    return {"message": "OurWebUI backend is running. Visit /app to use the interface."}

# ----------------------------------------------------------
# Run with:
# uvicorn backend.app:app --host 127.0.0.1 --port 7860 --reload
# ----------------------------------------------------------

