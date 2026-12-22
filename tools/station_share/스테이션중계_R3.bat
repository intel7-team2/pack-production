@echo off
chcp 65001 >nul
rem R3 PC: R3 대시보드(run\r3_dashboard.bat, 8780)를 먼저 켠 뒤 실행. R3 로봇 위치
title 긴빠이모듈 v3 R3
cd /d "%~dp0"
python station_share.py --name R3 --robot R3=http://127.0.0.1:8780/api/state --allow 192.168.3.146,192.168.3.179
pause
