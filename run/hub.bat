@echo off
rem hub.ps1 runner. Double-click, or: run\hub.bat -Mode run
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0hub.ps1" %*
if errorlevel 1 pause
