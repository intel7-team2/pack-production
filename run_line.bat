@echo off
rem Line start: git pull, checks, then start the station (:8500). Double-click.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_line.ps1" %*
if errorlevel 1 pause
