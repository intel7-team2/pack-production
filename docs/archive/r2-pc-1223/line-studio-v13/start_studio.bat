@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

echo ====================================================================
echo   Neuromeka Indy7 3D Studio - Bridge ^& Web Launcher
echo ====================================================================
echo.

set "PY_CMD="
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=python"
    goto :found_py
)
py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY_CMD=py -3"
    goto :found_py
)

echo [ERROR] Python 3 was not found in PATH.
echo Please install Python 3.10+ and check "Add Python to PATH".
echo.
pause
exit /b 1

:found_py
echo [OK] Python: %PY_CMD%
%PY_CMD% -c "import websockets" >nul 2>&1
if errorlevel 1 (
    echo [INSTALL] Installing websockets package...
    %PY_CMD% -m pip install websockets
    if errorlevel 1 (
        echo [ERROR] Failed to install websockets.
        pause
        exit /b 1
    )
)

echo.
echo   - Web Studio : http://localhost:8080/
echo   - WebSocket  : ws://localhost:8765
echo   - Stop       : Press Ctrl+C in this window
echo.
echo Starting server and opening browser...
echo.

if "%~1"=="" (
    %PY_CMD% indy_bridge_server.py --open
) else (
    %PY_CMD% indy_bridge_server.py %*
)

echo.
echo Server stopped.
pause
