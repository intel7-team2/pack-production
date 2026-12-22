@echo off
rem Pack and cell lookup, read-only. Works while the hub is running; close the window to stop.
cd /d "%~dp0"
start "" http://127.0.0.1:8772/
py -3 -m bridge.trace %*
if errorlevel 1 pause
