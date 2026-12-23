@echo off
chcp 65001 >nul
title 긴빠이모듈 v4
cd /d "%~dp0"
rem 카메라 · 로봇이 연결된 PC라면 어디서나 이 bat 하나. 켜진 프로그램을 보고 자리(V1_QR / V2_R2 / R3)를 스스로 고릅니다.
rem 평소에는 읽기만 합니다. HMI 긴급 정지 때만 패널 서버(192.168.3.179)의 말을 받아 이 PC의 로봇을 세우고 이어 줍니다. 끄기: 이 창 닫기 (끄면 긴급 정지가 이 로봇에 안 닿음)
set PY=
python -c "import cv2" >nul 2>&1
if not errorlevel 1 set PY=python
if not defined PY (
  py -3 -c "import cv2" >nul 2>&1
  if not errorlevel 1 set PY=py -3
)
if not defined PY if exist "E:\kjw\envs\indy312\Scripts\python.exe" set PY="E:\kjw\envs\indy312\Scripts\python.exe"
if not defined PY (
  python -c "import http.server" >nul 2>&1
  if not errorlevel 1 set PY=python
)
if not defined PY (
  py -3 -c "import http.server" >nul 2>&1
  if not errorlevel 1 set PY=py -3
)
if not defined PY goto nopy
netsh advfirewall firewall show rule name="station_share 8590" >nul 2>&1
if errorlevel 1 echo [알림] 방화벽이 아직 안 열려 있습니다. "방화벽_열기_관리자.bat" 을 오른쪽 클릭 - 관리자 권한으로 한 번 실행하세요.
%PY% station_share.py --auto --allow 192.168.3.146,192.168.3.179 %*
pause
exit /b
:nopy
echo 이 PC 에 파이썬이 없습니다. python.org 에서 파이썬 3.8 이상을 깔고 (Add to PATH 체크) 다시 여세요.
pause
