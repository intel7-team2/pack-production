@echo off
cd /d "%~dp0"

set "PY_EXE=python"
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"

echo [STATION] Python: %PY_EXE%
echo [STATION] URL: http://127.0.0.1:8500 (Stop: Ctrl+C)

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8500"
"%PY_EXE%" -m uvicorn station.app:app --host 127.0.0.1 --port 8500
if errorlevel 1 pause
