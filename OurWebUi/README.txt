
Files included:
- backend/app.py  (FastAPI backend; drops into backend/)
- frontend/script.js (frontend client JS; drops into frontend/)
Installation notes:
1. Replace backend/app.py in your project (make a backup of your original).
2. Replace frontend/script.js in your frontend folder (make a backup).
3. Run llama_cpp.server as before on port 8082.
4. Run uvicorn backend.app:app --host 127.0.0.1 --port 7860
5. Open http://127.0.0.1:7860/app/ and test streaming.

This package normalizes streaming frames from different llama.cpp endpoints and emits SSE frames
in the shape: data: {"token":"..."} which the frontend expects.
