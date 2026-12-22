@echo off
chcp 65001 >nul
rem 비전1 + QR PC: 비전1 스테이션(8500)과 R1 관제(r1_qr_plc.py --console, 8785)를 먼저 켠 뒤 실행
rem V1 = 비전1이 방금 판정한 사진(판정 그림 포함) / QR = QR 카메라 실시간 / R1 = 로봇 위치
title 긴빠이모듈 v3 V1_QR
cd /d "%~dp0"
python station_share.py --name V1_QR --cam V1=verdict1:http://127.0.0.1:8500 --cam QR=http://127.0.0.1:8785/api/frame --robot R1=http://127.0.0.1:8785/api/state --allow 192.168.3.146,192.168.3.179
pause
