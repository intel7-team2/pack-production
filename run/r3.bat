@echo off
rem r3.ps1 runner. Double-click, or: run\r3.bat -Mode run
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0r3.ps1" %*
if errorlevel 1 pause
