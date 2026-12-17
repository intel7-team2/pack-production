@echo off
rem r2.ps1 runner. Double-click, or: run\r2.bat -Mode run
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0r2.ps1" %*
if errorlevel 1 pause
