@echo off
rem Double-click on the R1 + V1 PC: V1 (vision + verdicts) and R1 robot, then the PC control screen http://127.0.0.1:8785
rem (R1 pendant + QR + V1 in one page). Nothing to type; close the window to stop. Without equipment: START_R1_CONSOLE.bat -Mode dry
rem Speed: high moves up to 40% (collision sensitivity 3 only there). Slower: -TurnAcc 15 or -TurnSpeed 20. Continuous moves: -Blend
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0run\start.ps1" -Auto -Stations V1,R1 -Console %*
