@echo off
rem Line start: git pull, checks, then run_station.bat. Double-click.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_line.ps1" %*
if errorlevel 1 pause
