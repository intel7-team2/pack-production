@echo off
rem r2.ps1 runner. Double-click, or: run\r2.bat -Mode run
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0r2.ps1" %*
if errorlevel 1 pause
