@echo off
chcp 65001 >nul
rem 비전1 PC: 비전1 스테이션(run_line, 8500)을 먼저 켠 뒤 실행
rem CAM = 비전1 프로그램 http://127.0.0.1:8500/api/cameras 에 나오는 위 카메라 이름으로 바꿈
set CAM=여기에_카메라이름
cd /d "%~dp0"
python station_share.py --name V1 --cam http://127.0.0.1:8500/api/camera/%CAM%/stream
pause
