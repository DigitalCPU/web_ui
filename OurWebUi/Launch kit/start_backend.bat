@echo off
REM Ensure we are in the project root
cd /d "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"

REM Run uvicorn via venv with autoreload
"C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 7860 --reload
