@echo off
cd /d "%~dp0"

set "PY_EXE=python"
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"

rem An older station still listening on 8500 would keep serving the old version.
netstat -ano | findstr /r /c:"127.0.0.1:8500 .*LISTENING" >nul
if not errorlevel 1 (
    echo [STATION] Port 8500 is already in use - an older station is probably still running.
    echo [STATION] Close that window first, or end it with:
    for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"127.0.0.1:8500 .*LISTENING"') do echo            taskkill /PID %%p /F
    pause
    exit /b 1
)

echo [STATION] Python: %PY_EXE%
echo [STATION] URL: http://127.0.0.1:8500 (Stop: Ctrl+C)

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8500"
"%PY_EXE%" -m uvicorn station.app:app --host 127.0.0.1 --port 8500
if errorlevel 1 pause
