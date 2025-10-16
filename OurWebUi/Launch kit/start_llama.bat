@echo off
REM Ensure we are in the project root
cd /d "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"

REM Use venv Python to launch llama.cpp server
set VENV_PY=%CD%\.venv\Scripts\python.exe
if not exist "C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts\python.exe" (
  echo Could not find "C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts\python.exe"
  dir "C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts"
  pause
  exit /b 1
)
"C:\Users\M.Mendoza\Desktop\AI\OurWebUI\.venv\Scripts\python.exe" -m llama_cpp.server --model "C:\Users\M.Mendoza\Desktop\AI\text-generation-webui\user_data\models\mythomax-l2-13b.Q4_K_M.gguf" --host 127.0.0.1 --port 8082
