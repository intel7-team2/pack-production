@echo off
chcp 65001 >nul
rem R3 PC (192.168.3.121) 시작: R3 펜던트(8780) -> 10초 뒤 패널 중계(8590) -> PLC 5대 접속 확인
rem 창 두 개는 켜 둔다. 끄면 그 기능만 멈춘다 (라인은 그대로)
start "R3 pendant 8780" cmd /k "cd /d C:\Users\user\Desktop\pack-production\ROBOT && python r3_dashboard.py --speed 0.3 --http-port 8780 --robot 192.168.3.5 --plc 192.168.3.110 --port 5012 --hub http://192.168.3.92:8771"
timeout /t 10 >nul
start "R3 relay 8590" cmd /k "python C:\Users\user\Desktop\R3relay\station_share.py --name R3 --robot R3=http://127.0.0.1:8780/api/state"
echo.
echo PLC 5대 핑:
for %%i in (150 140 130 120 110) do ping -n 1 -w 800 192.168.3.%%i >nul && echo   .%%i OK || echo   .%%i 응답 없음
echo.
echo 펜던트: http://127.0.0.1:8780   중계 확인: http://127.0.0.1:8590/health
pause
