@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Battery Voltage Station Setup (Track B: ESP32+W5500+INA226)
echo  Root: %CD%
echo ============================================================

set "VENV_PY=.venv\Scripts\python.exe"
where uv >nul 2>nul
if %errorlevel%==0 (set "HAS_UV=1") else (set "HAS_UV=0")

if not exist "%VENV_PY%" (
    echo.
    echo [1/4] Creating Python 3.12 virtual environment ^(.venv^)...
    if "%HAS_UV%"=="1" (
        uv venv .venv --python 3.12
    ) else (
        py -3.12 -m venv .venv 2>nul || python -m venv .venv
    )
    if errorlevel 1 goto :err
) else (
    echo.
    echo [1/4] Using existing .venv: %VENV_PY%
)

echo.
echo [2/4] Installing dependencies from requirements.txt...
if "%HAS_UV%"=="1" (
    uv pip install --python "%VENV_PY%" -r requirements.txt
) else (
    "%VENV_PY%" -m pip install -r requirements.txt
)
if errorlevel 1 goto :err

echo.
echo [3/4] Verifying Python packages...
"%VENV_PY%" -c "import sys, fastapi, uvicorn, requests, pymcprotocol, serial, pytest; print('Python:', sys.version.split()[0], '| FastAPI:', fastapi.__version__, '| pytest:', pytest.__version__)"
if errorlevel 1 goto :err

echo.
echo [4/4] Checking firmware config.h sync...
"%VENV_PY%" scripts\generate_firmware_config.py --check
if errorlevel 1 goto :err

echo.
echo ============================================================
echo  [OK] Setup complete! Now run: run_station.bat
echo ============================================================
if /i "%~1"=="--nopause" exit /b 0
pause
exit /b 0

:err
echo.
echo [ERROR] Setup failed. Check the messages above.
if /i "%~1"=="--nopause" exit /b 1
pause
exit /b 1
