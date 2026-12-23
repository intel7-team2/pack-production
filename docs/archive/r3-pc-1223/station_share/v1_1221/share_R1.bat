@echo off
chcp 65001 >nul
rem R1 PC: R1 관제(r1_qr_plc.py --console, 8785)를 먼저 켠 뒤 실행. QR 카메라 + R1 로봇 위치
cd /d "%~dp0"
python station_share.py --name R1 --cam http://127.0.0.1:8785/api/frame --state http://127.0.0.1:8785/api/state
pause
