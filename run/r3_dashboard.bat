@echo off
rem R3 dashboard runner. Double-click, or: run\r3_dashboard.bat -Mode robot
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0r3_dashboard.ps1" %*
if errorlevel 1 pause
