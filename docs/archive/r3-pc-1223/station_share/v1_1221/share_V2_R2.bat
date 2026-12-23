@echo off
chcp 65001 >nul
rem 비전2 · R2 PC: 비전2 스테이션(8510)과 r2.py --watch(8782)를 먼저 켠 뒤 실행
rem 카메라: R2 뚜껑 찾기 영상(/api/r2/stream). 옆 카메라를 쓰려면 /api/camera/카메라이름/stream 으로
cd /d "%~dp0"
python station_share.py --name R2 --cam http://127.0.0.1:8510/api/r2/stream --state http://127.0.0.1:8782/api/state
pause
