@echo off
rem r1.ps1 runner. Double-click, or: run\r1.bat -Mode run
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0r1.ps1" %*
if errorlevel 1 pause
