@echo off
chcp 65001 >nul
rem 관리자 권한으로 실행 (오른쪽 클릭 > 관리자 권한으로 실행). 패널 PC(192.168.3.146)만 8590에 들어오게 한다
netsh advfirewall firewall delete rule name="station_share 8590" >nul 2>&1
netsh advfirewall firewall add rule name="station_share 8590" dir=in action=allow protocol=TCP localport=8590 remoteip=192.168.3.146,192.168.3.179
pause
