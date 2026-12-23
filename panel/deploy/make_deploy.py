"""패널용 bat 4개 + 화면 지킴이(watch.js)를 만든다.   py -3 panel/deploy/make_deploy.py [서버주소:포트] [나갈 폴더]
서버 PC 에 놓을 bat 둘은 --server 를 붙이면 만든다:   py -3 panel/deploy/make_deploy.py --server [나갈 폴더]

bat 은 한글 윈도우 명령창이 읽게 CP949 로, watch.js 는 어느 언어 윈도우에서도 읽히게 UTF-16(BOM)으로 쓴다.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGES = [("01", "전체"), ("02", "셀투입"), ("03", "뚜껑결합"), ("04", "측정분류")]

BAT = r'''@echo off
rem 패널 화면: 서버 PC({server})의 웹패널을 전체 화면으로 엽니다. 끄기: 화면 오른쪽 위 [종료] 또는 Alt+F4
rem V4.1: FLAGS 의 --enable-low-end-device-mode = 브라우저가 메모리를 아껴 쓰게 함 (화면 하나에 25 MB 안팎)
rem       화면이 이상하면 이 옵션 하나만 지우고 다시 여세요.
rem V4: 화면 지킴이(watch.js)를 같이 켭니다. 화면이 멈추거나 죽으면 45초쯤 뒤 스스로 다시 엽니다. PLC 에는 아무것도 보내지 않습니다.
set SERVER={server}
set URL=http://%SERVER%/#p={page}
set B=
for %%E in ("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe") do if not defined B if exist %%E set B=%%E
if not defined B (
  echo Edge 또는 Chrome 이 이 패널에 없습니다. 패널설치_Win7 의 Edge 109 를 먼저 설치하세요.
  pause
  exit /b
)
set FLAGS=--edge-kiosk-type=fullscreen --no-first-run --disable-extensions --disable-sync --disable-background-networking --disable-component-update --disk-cache-size=10485760 --renderer-process-limit=1 --enable-low-end-device-mode --disable-session-crashed-bubble --noerrdialogs --user-data-dir="%LOCALAPPDATA%\webpanel_view"
start "" %B% --kiosk "%URL%" %FLAGS%
if exist "%~dp0watch.js" start "" wscript //B "%~dp0watch.js"
'''

WATCH = r'''// 패널 화면 지킴이 (V4) — 화면_….bat 이 같이 켠다. 윈도우에 들어 있는 wscript 로 돈다 (설치 없음, 메모리 몇 MB).
//
// 15초마다 서버에 "이 패널 화면이 마지막으로 값을 물은 게 몇 초 전이냐"(/api/seen)만 묻는다.
//   화면이 살아 있으면 0 ~ 1초            → 아무것도 안 함
//   두 번 이어서 30초 넘게 안 물었으면     → 브라우저를 끄고 같은 주소로 다시 연다 (메모리 부족으로 죽은 화면 · 멈춘 화면)
//   서버가 꺼졌거나 [종료]로 닫은 화면이면 → 아무것도 안 함
// PLC · 라인에는 아무것도 보내지 않는다. 한 일은 %TEMP%\webpanel_watch.log 에 적는다.
// 값은 bat 이 넣어 준 환경 변수에서 읽는다: SERVER · B(브라우저) · URL · FLAGS
var sh = new ActiveXObject("WScript.Shell"), fso = new ActiveXObject("Scripting.FileSystemObject"), env = sh.Environment("PROCESS");
var server = env("SERVER"), B = env("B"), url = env("URL"), flags = env("FLAGS");
if (!server || !B) WScript.Quit(1);
var cmd = env("PANEL_CMD") || (B + ' --kiosk "' + url + '" ' + flags);            // PANEL_CMD · PANEL_EVERY · PANEL_FIRST 는 시험용
var every = parseInt(env("PANEL_EVERY") || "15000", 10), first = parseInt(env("PANEL_FIRST") || "60000", 10);
var image = B.replace(/"/g, "").replace(/^.*[\\\/]/, ""), dir = sh.ExpandEnvironmentStrings("%TEMP%");
var tag = env("PANEL_TAG") || "webpanel_view";                                    // 이 화면이 쓰는 프로필 폴더 이름: 이 이름이 든 브라우저만 센다 · 끈다

var lock;                                 // 하나만 돈다: 잠금 파일을 쓰기로 열어 둔다 (이미 도는 지킴이가 있으면 여기서 끝)
try { lock = fso.OpenTextFile(dir + "\\webpanel_watch.lock", 2, true); } catch (e) { WScript.Quit(0); }

function two(n) { return (n < 10 ? "0" : "") + n; }
function note(s) {
  var d = new Date(), t = d.getFullYear() + "-" + two(d.getMonth() + 1) + "-" + two(d.getDate()) + " " + two(d.getHours()) + ":" + two(d.getMinutes()) + ":" + two(d.getSeconds());
  try { var f = fso.OpenTextFile(dir + "\\webpanel_watch.log", 8, true, -1); f.WriteLine(t + "  " + s); f.Close(); } catch (e) {}
}
function ago() {                          // 초. -1 = 서버 응답 없음, -2 = 서버가 이 패널 화면을 모름 (닫은 화면)
  try {
    var x = new ActiveXObject("MSXML2.ServerXMLHTTP.6.0");
    x.setTimeouts(3000, 3000, 3000, 3000);
    x.open("GET", "http://" + server + "/api/seen", false);
    x.send();
    if (x.status != 200) return -1;
    var m = /"ago":\s*(null|[0-9.]+)/.exec(x.responseText);
    if (!m) return -1;
    return m[1] == "null" ? -2 : parseFloat(m[1]);
  } catch (e) { return -1; }
}
function mem(extra) {                     // 윈도우가 잰 메모리: 전체 · 남은 램, 남은 커밋(이게 바닥나면 Out of Memory), 브라우저가 쓰는 양
  try {
    var w = GetObject("winmgmts:\\\\.\\root\\cimv2");
    var os = new Enumerator(w.ExecQuery("SELECT TotalVisibleMemorySize,FreePhysicalMemory,TotalVirtualMemorySize,FreeVirtualMemory FROM Win32_OperatingSystem")).item();
    var e = new Enumerator(w.ExecQuery("SELECT PrivatePageCount,CommandLine FROM Win32_Process WHERE Name='" + image + "'")), n = 0, sum = 0;
    for (; !e.atEnd(); e.moveNext()) { if (String(e.item().CommandLine || "").indexOf(tag) < 0) continue; n++; sum += Number(e.item().PrivatePageCount); }
    return '{"os":1,"ram_mb":' + Math.round(os.TotalVisibleMemorySize / 1024) + ',"free_mb":' + Math.round(os.FreePhysicalMemory / 1024) +
      ',"commit_mb":' + Math.round(os.TotalVirtualMemorySize / 1024) + ',"commit_free_mb":' + Math.round(os.FreeVirtualMemory / 1024) +
      ',"br_mb":' + Math.round(sum / 1048576) + ',"br_n":' + n + (extra ? ',"note":"' + extra + '"' : '') + '}';
  } catch (e) { return null; }
}
function kill() {                         // 이 화면의 브라우저만 끈다. 윈도우 조회가 안 되면 이름으로 끈다
  var n = 0;
  try {
    var w = GetObject("winmgmts:\\\\.\\root\\cimv2");
    var e = new Enumerator(w.ExecQuery("SELECT ProcessId,CommandLine FROM Win32_Process WHERE Name='" + image + "'"));
    for (; !e.atEnd(); e.moveNext()) { if (String(e.item().CommandLine || "").indexOf(tag) >= 0) { try { e.item().Terminate(); n++; } catch (x) {} } }
  } catch (x) { n = -1; }
  if (n < 0) sh.Run('taskkill /f /im "' + image + '"', 0, true);
  note("closed " + n);
}
function tell(body) {                     // 서버 기록(logs/screens-날짜.jsonl)에 한 줄. PLC 와 무관
  if (!body) return;
  try {
    var x = new ActiveXObject("MSXML2.ServerXMLHTTP.6.0");
    x.setTimeouts(3000, 3000, 3000, 3000);
    x.open("POST", "http://" + server + "/api/client", false);
    x.setRequestHeader("X-Panel", "1");
    x.setRequestHeader("Content-Type", "application/json");
    x.send(body);
  } catch (e) {}
}
var bad = 0, n = 0, per = Math.max(1, Math.round(60000 / every));
note("start " + server + " " + image);
WScript.Sleep(first);
tell(mem("start"));
while (true) {
  WScript.Sleep(every);
  var s = ago();
  if (s < 0) { bad = 0; continue; }
  if (++n % per == 0) tell(mem(""));      // 1분에 한 번
  bad = s > 30 ? bad + 1 : 0;
  if (bad >= 2) {
    bad = 0;
    note("screen silent " + Math.round(s) + " s -> reopen");
    tell(mem("reopen after " + Math.round(s) + " s"));
    kill();
    WScript.Sleep(2000);
    sh.Run(cmd, 1, false);
    WScript.Sleep(first);
  }
}
'''


# 패널 메모리 확인 (12-21 조사에서 나온 것): 읽기만 하는 명령으로 램 · 페이지 파일 · 쓰기 보호(EWF / FBWF) · 브라우저 크기를 글 파일로 남긴다.
# 설정을 바꾸는 명령은 없다 (ewfmgr 는 드라이브 이름만 주면 상태만 보여 준다. -enable / -disable / -commit 을 붙이지 않는다)
CHECK = r'''@echo off
rem 패널 메모리 확인 - 읽기만 합니다. 설정을 바꾸지 않고 아무것도 지우지 않습니다.
rem 쓰는 법: USB 에 둔 채로 더블클릭. 같은 폴더에 "메모리확인_컴퓨터이름_날짜_시각.txt" 가 생깁니다.
rem 세 번 돌리면 원인이 갈립니다: 켠 직후 / 화면을 1시간 넘게 띄운 뒤 / 메모리 부족 화면이 뜬 뒤(재부팅 전)
setlocal
set T=%time: =0%
set OUT=%~dp0메모리확인_%COMPUTERNAME%_%date:~0,4%%date:~5,2%%date:~8,2%_%T:~0,2%%T:~3,2%.txt
echo 확인 중입니다. 30초쯤 걸립니다...
(
echo ==== 1. 윈도우 · 램 ====
wmic os get Caption,OSArchitecture,TotalVisibleMemorySize,FreePhysicalMemory,TotalVirtualMemorySize,FreeVirtualMemory,SizeStoredInPagingFiles,LastBootUpTime /format:list
wmic cpu get Name,AddressWidth,DataWidth /format:list
wmic memorychip get BankLabel,Capacity,Speed /format:list
echo ==== 2. 페이지 파일 ====
wmic pagefile list /format:list
reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management" /v PagingFiles
echo ==== 3. 디스크 ====
wmic logicaldisk get DeviceID,VolumeName,FileSystem,Size,FreeSpace /format:list
echo ==== 4. 쓰기 보호 EWF - 보기만 ====
ewfmgr c:
echo ==== 5. 쓰기 보호 FBWF - 보기만 ====
fbwfmgr /displayconfig
echo ==== 6. 브라우저 프로세스 ====
wmic process where "name='msedge.exe' or name='chrome.exe'" get ProcessId,WorkingSetSize,PrivatePageCount,VirtualSize,CommandLine /format:list
echo ==== 7. 화면 프로필 폴더 크기 ====
dir /a /s /-c "%LOCALAPPDATA%\webpanel_view" | findstr /c:"File(s)" /c:"개 파일"
echo ==== 8. 윈도우 기록: 메모리 부족 진단 ====
wevtutil qe System /q:"*[System[Provider[@Name='Microsoft-Windows-Resource-Exhaustion-Detector']]]" /c:5 /rd:true /f:text
echo ==== 9. 윈도우 기록: 프로그램 오류 ====
wevtutil qe Application /q:"*[System[Provider[@Name='Application Error']]]" /c:10 /rd:true /f:text
echo ==== 10. systeminfo ====
systeminfo
) > "%OUT%" 2>&1
echo.
echo 끝났습니다: %OUT%
pause
'''

# 서버 PC. 서버가 뜻밖에 꺼지면(오류 · 메모리 부족) 5초 뒤 스스로 다시 켠다. [종료] 로 끈 것이나 이미 켜져 있을 때는 0 으로 끝나서 다시 켜지 않는다
SERVER = r'''@echo off
chcp 949 >nul
cd /d "%~dp0"
title 웹패널 서버 - 닫지 마세요
echo 웹패널 서버. PLC 다섯 대를 읽고 패널 네 대에 화면을 줍니다.
echo 끄기: 화면 오른쪽 위 [종료] 1초, 또는 이 창 닫기. 라인은 그대로 돕니다.
echo.
start "" http://127.0.0.1:8790/#p=01
:again
"%~dp0panel.exe" --no-browser
if %errorlevel%==0 goto end
echo.
echo %date% %time:~0,8% 서버가 뜻밖에 꺼졌습니다. 5초 뒤 스스로 다시 켭니다.
echo %date% %time:~0,8% restart >> logs\restart.log
timeout /t 5 /nobreak >nul
goto again
:end
timeout /t 8 >nul
'''
WALL = r'''@echo off
chcp 949 >nul
net session >nul 2>&1 || (echo 오른쪽 클릭 - 관리자 권한으로 실행 하세요 & pause & exit /b)
netsh advfirewall firewall delete rule name="웹패널 화면 8790-8791" >nul 2>&1
netsh advfirewall firewall add rule name="웹패널 화면 8790-8791" dir=in action=allow protocol=TCP localport=8790-8791 remoteip=localsubnet
echo 열었습니다 (라인 망 안에서만 8790-8791)
pause
'''


def main() -> None:
    if "--server" in sys.argv:
        rest = [a for a in sys.argv[1:] if a != "--server"]
        out = Path(rest[0]) if rest else HERE / "out"
        out.mkdir(parents=True, exist_ok=True)
        for name, text in (("1_PC서버_시작.bat", SERVER), ("2_방화벽_열기_관리자.bat", WALL)):
            (out / name).write_bytes(text.replace("\n", "\r\n").encode("cp949"))
        print("만듦:", out)
        return
    server = sys.argv[1] if len(sys.argv) > 1 else "192.168.3.179:8790"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "out"
    out.mkdir(parents=True, exist_ok=True)
    for page, name in PAGES:
        (out / f"화면_{name}.bat").write_bytes(BAT.format(server=server, page=page).replace("\n", "\r\n").encode("cp949"))
    (out / "watch.js").write_bytes(b"\xff\xfe" + WATCH.replace("\n", "\r\n").encode("utf-16-le"))
    (out / "메모리_확인.bat").write_bytes(CHECK.replace("\n", "\r\n").encode("cp949"))
    print("만듦:", out)


if __name__ == "__main__":
    main()
