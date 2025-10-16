@echo off
title Orca Mini 3B - Llama Server
echo -------------------------------------------
echo   Starting Orca Mini 3B (GGUF2 Q4_0) model
echo -------------------------------------------
echo.

cd "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"

REM Activate virtual environment and launch llama.cpp server
"C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts\python.exe" -m llama_cpp.server ^
  --model "C:\Users\M.Mendoza\Desktop\AI\Models\orca-mini-3b-gguf2-q4_0.gguf" ^
  --host 127.0.0.1 ^
  --port 8082

pause
