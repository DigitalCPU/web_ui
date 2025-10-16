# Ensure we are in the project root
Set-Location -Path "C:\Users\M.Mendoza\Desktop\AI\OurWebUI"

# Use venv Python to launch llama.cpp server
$venvPy = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
  Write-Host "Could not find $venvPy"
  Get-ChildItem ".\.venv\Scripts"
  Read-Host "Press Enter to exit"
  exit 1
}
& $venvPy -m llama_cpp.server --model "C:\Users\M.Mendoza\Desktop\AI\text-generation-webui\user_data\models\mythomax-l2-13b.Q4_K_M.gguf" --host 127.0.0.1 --port 8082
