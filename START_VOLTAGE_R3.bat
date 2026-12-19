@echo off
rem Double-click on the VOLTAGE_R3 PC. Nothing to type; close the window to stop.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0run\start.ps1" -Auto -Stations VT,R3 %*
