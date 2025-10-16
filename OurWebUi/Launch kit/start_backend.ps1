# Ensure we are in the project root
Set-Location -Path "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"

# Run uvicorn backend
& ".\.venv\Scripts\python.exe" -m uvicorn backend.app:app --host 127.0.0.1 --port 7860 --reload
