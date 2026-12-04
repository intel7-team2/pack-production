@echo off
cd /d "%~dp0"

set "PORT=8600"
if not "%~1"=="" set "PORT=%~1"

if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else (
    echo [WARN] .venv not found. Falling back to global python. Run setup.bat first.
    set "PY_EXE=python"
)

echo [VOLTAGE] Python: %PY_EXE%
echo [VOLTAGE] URL   : http://127.0.0.1:%PORT% (Bind 0.0.0.0:%PORT% ^| Stop: Ctrl+C)

if /i not "%~2"=="--nobrowser" (
    start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://127.0.0.1:%PORT%"
)
"%PY_EXE%" -m uvicorn station.app:app --host 0.0.0.0 --port %PORT%
if errorlevel 1 pause
