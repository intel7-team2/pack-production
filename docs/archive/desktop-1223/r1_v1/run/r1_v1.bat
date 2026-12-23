@echo off
cd /d "%~dp0.."
py -3 ROBOT\r1_v1.py
if errorlevel 1 pause
