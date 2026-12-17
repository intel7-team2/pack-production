@echo off
rem Line start: git pull, checks, then start V2 station. Double-click.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_line.ps1" %*
if errorlevel 1 pause
