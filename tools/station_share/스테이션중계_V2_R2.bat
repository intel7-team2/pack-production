@echo off
chcp 65001 >nul
rem 비전2 + R2 PC: 비전2 스테이션(8510)과 r2.py --watch(8782)를 먼저 켠 뒤 실행
rem R2 = R2 뚜껑 찾기 실시간 / V2 = 비전2(옆, 뚜껑 들뜸)가 방금 판정한 사진(판정 그림 포함) / R2 로봇 위치
title 긴빠이모듈 v3 V2_R2
cd /d "%~dp0"
python station_share.py --name V2_R2 --cam R2=http://127.0.0.1:8510/api/r2/stream --cam V2=verdict2:http://127.0.0.1:8510 --robot R2=http://127.0.0.1:8510/api/r2/status --allow 192.168.3.146,192.168.3.179
pause
