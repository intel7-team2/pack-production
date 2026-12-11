@echo off
cd /d "%~dp0"

set "PY_EXE=python"
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"

rem An older station still listening on 8510 would keep serving the old version.
netstat -ano | findstr /r /c:"127.0.0.1:8510 .*LISTENING" >nul
if not errorlevel 1 (
    echo [STATION-V2] Port 8510 is already in use - an older station is probably still running.
    echo [STATION-V2] Close that window first, or end it with:
    for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"127.0.0.1:8510 .*LISTENING"') do echo            taskkill /PID %%p /F
    pause
    exit /b 1
)

echo [STATION-V2] Python: %PY_EXE%
echo [STATION-V2] URL: http://127.0.0.1:8510 (Stop: Ctrl+C)

start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:8510"
"%PY_EXE%" -m uvicorn station.app:app --host 127.0.0.1 --port 8510
if errorlevel 1 pause
