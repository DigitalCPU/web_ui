@echo on
setlocal

REM Resolve project root from the script location
set "ROOT=%~dp0.."
cd /d "%ROOT%"

REM Build absolute path to venv python (no quotes in the variable)
set VENV_PY=%ROOT%\.venv\Scripts\python.exe

REM Debug info
echo ROOT=%ROOT%
echo VENV_PY=%VENV_PY%

REM Verify it exists; show dir if not
if not exist "%VENV_PY%" (
  echo Could not find "%VENV_PY%"
  dir "%ROOT%\.venv\Scripts"
  pause
  exit /b 1
)

"%VENV_PY%" -m uvicorn backend.app:app --host 127.0.0.1 --port 7860 --reload
echo.
echo If something failed above, the error is shown here.
pause
