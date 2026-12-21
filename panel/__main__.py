"""웹 패널 실행.

    # 라인에서 (실물 PLC)
    py -3 -m panel
    # PLC 없이 (가짜 PLC 5대 + 가짜 로봇): 화면 · 버튼 시험
    py -3 -m panel --fake

저장소 루트(pack-production/)에서 실행한다. exe(panel.exe)는 exe가 있는 폴더의 panel.toml · pack_line.toml을 읽는다.
화면: http://127.0.0.1:8790/  (화면 번호: /#p=01 ~ /#p=04). --no-browser 를 빼면 Edge 전체 화면으로 연다.
"""
from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
import threading
import time
try:
    import tomllib
except ImportError:      # 파이썬 3.8 (Windows 7 패널용 exe)
    import tomli as tomllib
from pathlib import Path

# 파이썬 3.8(Windows 7용 exe): 여러 PLC 스레드가 처음 접속할 때 동시에 idna 코덱을 찾다가
# "unknown encoding: idna"로 실패하는 일이 있다 → 스레드를 띄우기 전에 한 번 불러 둔다
import encodings.idna  # noqa: E402,F401
"plc".encode("idna")

from . import __version__
from .server import Http, Panel, Screens

FAKE_BASE = 16010


def paths() -> tuple[Path, Path, Path, Path]:
    """(설정 기준 폴더, panel.toml, pack_line.toml, 화면 폴더). exe면 exe 옆 파일, 화면은 exe 안."""
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).parent
        return here, here / "panel.toml", here / "pack_line.toml", Path(sys._MEIPASS) / "static"  # type: ignore[attr-defined]
    root = Path(__file__).resolve().parent.parent
    return root, root / "panel" / "panel.toml", root / "bridge" / "config" / "pack_line.toml", root / "panel" / "static"


def open_screen(url: str, profile: Path) -> Path | None:
    """Edge(없으면 기본 브라우저)를 키오스크(전체 화면, 주소창 없음)로 연다.
    패널 전용 Edge 프로필을 써서, 종료 때 이 창만 닫을 수 있게 한다 (평소 쓰는 Edge 창은 건드리지 않음)."""
    # Windows 7 패널: Edge · Chrome 109가 마지막 판 (인터넷 익스플로러로는 화면이 안 열림)
    for exe in (shutil.which("msedge"), r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", shutil.which("chrome"),
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                str(Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe")):
        if exe and Path(exe).exists():
            subprocess.Popen([exe, "--kiosk", url, "--edge-kiosk-type=fullscreen", "--no-first-run",
                              f"--user-data-dir={profile}", "--no-default-browser-check",
                              # 패널 PC(메모리 적음)용: 확장 · 동기화 · 번역 · 백그라운드 통신 끔, 디스크 캐시 작게
                              "--disable-extensions", "--disable-sync", "--disable-background-networking",
                              "--disable-component-update", "--disable-features=Translate,msEdgeShopping,msEdgeCollections",
                              "--disk-cache-size=10485760", "--renderer-process-limit=1"])
            return profile
    import webbrowser
    webbrowser.open(url)
    return None


def close_screen(profile: Path | None) -> None:
    """패널 전용 프로필로 뜬 Edge 프로세스만 끈다."""
    if not profile:
        return
    # Get-WmiObject: Windows 7 기본 PowerShell 2.0에도 있음 (Get-CimInstance는 없음)
    ps = ("Get-WmiObject Win32_Process -Filter \"Name='msedge.exe' or Name='chrome.exe'\" | "
          f"Where-Object {{ $_.CommandLine -like '*{profile}*' }} | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], timeout=15,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001 — 못 닫아도 서버는 끈다
        logging.getLogger("panel").warning("화면 닫기 실패: %s", e)


def find_main(port: int, hosts: list[str]) -> str | None:
    """라인 망(PLC와 같은 192.168.3.x)에서 메인 패널(포트 port, /api/hello)을 찾는다."""
    import json
    import socket
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor
    pre = sorted({h.rsplit(".", 1)[0] + "." for h in hosts if h.count(".") == 3})
    ips = [p + str(i) for p in pre for i in range(1, 255)]

    def open_(ip):
        try:
            with socket.create_connection((ip, port), timeout=0.3):
                return True
        except OSError:
            return False
    with ThreadPoolExecutor(max_workers=48) as ex:
        cands = [ip for ip, ok in zip(ips, ex.map(open_, ips)) if ok]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for ip in cands:
        try:
            with opener.open(f"http://{ip}:{port}/api/hello", timeout=2) as r:
                if json.loads(r.read().decode("utf-8")).get("main"):
                    return ip
        except Exception:  # noqa: BLE001
            continue
    return None


def view_only(root: Path, port: int, page: str, hosts: list[str]) -> None:
    """화면만 패널: 메인 패널을 찾아 그 화면을 전체 화면으로 연다. 화면이 20초 넘게 값을 못 받으면 다시 연다."""
    import json
    import urllib.request
    log = logging.getLogger("panel")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    profile, main_ip, opened, lost = None, None, 0.0, 0.0
    print(f"화면만 패널 (첫 화면 {page}) · 메인 패널을 찾습니다 … (끄기: 이 창 닫기)")
    try:
        while True:
            if not main_ip:
                main_ip = find_main(port, hosts)
                if not main_ip:
                    print("  메인 패널을 못 찾음 (메인 패널 PC에서 1_패널_시작 · 방화벽 확인) · 10초 뒤 다시")
                    time.sleep(10)
                    continue
                log.warning("메인 패널 찾음: %s", main_ip)
                close_screen(profile)
                profile = open_screen(f"http://{main_ip}:{port}/#p={page}", root / "edge_profile_view")
                opened, lost = time.time(), 0.0
            time.sleep(5)
            try:
                with opener.open(f"http://{main_ip}:{port}/api/seen", timeout=3) as r:
                    ago = json.loads(r.read().decode("utf-8")).get("ago")
                lost = 0.0
            except Exception:  # noqa: BLE001 — 메인 패널이 꺼짐: 30초 넘으면 다시 찾기
                lost = lost or time.time()
                if time.time() - lost > 30:
                    log.warning("메인 패널 %s 응답 없음 → 다시 찾습니다", main_ip)
                    main_ip = None
                continue
            if profile and time.time() - opened > 60 and (ago is None or ago > 20):
                log.warning("화면이 20초 넘게 응답 없음 → 화면을 다시 엽니다")
                close_screen(profile)
                time.sleep(2)
                profile = open_screen(f"http://{main_ip}:{port}/#p={page}", root / "edge_profile_view") or profile
                opened = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        close_screen(profile)


def main() -> None:
    root, pcfg_path, hcfg_path, static = paths()
    ap = argparse.ArgumentParser(prog="panel", description=f"pack line web panel {__version__}")
    ap.add_argument("--config", default=str(pcfg_path), help="panel.toml")
    ap.add_argument("--hub-config", default=None, help="pack_line.toml (기본: panel.toml [panel] hub_config 또는 exe 옆)")
    ap.add_argument("--fake", action="store_true", help="가짜 PLC · 가짜 로봇 (실물 PLC에 붙지 않음)")
    ap.add_argument("--port", type=int, help="화면 포트 (기본 panel.toml http_port)")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않음")
    ap.add_argument("--lan", action="store_true", help="(시험) 가짜 PLC 모드에서도 라인 망에 화면을 엶")
    ap.add_argument("--view", action="store_true", help="화면만: PLC에 붙지 않고 라인 망의 메인 패널 화면을 연다")
    ap.add_argument("--page", default="01", help="화면만일 때 첫 화면 (01 전체 · 02 셀 투입 · 03 뚜껑 결합 · 04 측정 · 분류)")
    a = ap.parse_args()
    log_dir = root / "logs"
    log_dir.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(log_dir / "panel-run.log", encoding="utf-8")])
    with open(a.config, "rb") as f:
        pcfg = tomllib.load(f)
    hub_path = Path(a.hub_config) if a.hub_config else (hcfg_path if getattr(sys, "frozen", False)
                                                         else root / pcfg.get("panel", {}).get("hub_config", "bridge/config/pack_line.toml"))
    if a.view:
        with open(hub_path, "rb") as f:
            hosts = [p.get("host", "") for p in tomllib.load(f).get("plc", [])]
        return view_only(root, int(a.port or pcfg.get("panel", {}).get("http_port", 8790)), a.page, hosts)
    with open(hub_path, "rb") as f:
        hcfg = tomllib.load(f)
    if getattr(sys, "frozen", False):
        pcfg.setdefault("panel", {})["log_dir"] = "logs"
    panel = Panel(hcfg, pcfg, root, fake_base=FAKE_BASE if a.fake else None)
    fake = None
    if a.fake:
        from .fake import FakePanelLine
        fake = FakePanelLine(panel.cfg, panel.line, base=FAKE_BASE)
        fake.start()
    panel.start()
    pc = pcfg.get("panel", {})
    host, port = pc.get("http_host", "127.0.0.1"), int(a.port or pc.get("http_port", 8790))
    # 다른 패널(화면만)이 이 화면을 열 수 있게: 라인 망(PLC와 같은 192.168.3.x)만, 버튼은 이 화면에서 허용한 패널만
    prefixes = sorted({h.rsplit(".", 1)[0] + "." for h in (p.get("host", "") for p in hcfg.get("plc", [])) if h.count(".") == 3})
    if pc.get("screens", True) and (not a.fake or a.lan):
        host = "0.0.0.0"
    screens = Screens(root / "screens.json", prefixes)
    srv = Http(panel, static, host, port, screens)
    threading.Thread(target=srv.serve_forever, name="http", daemon=True).start()
    try:   # 영상 전용 (같은 처리기, 포트만 다름). 못 열면 화면이 원래 포트로 받는다
        vsrv = Http(panel, static, host, port + 1, screens)
        threading.Thread(target=vsrv.serve_forever, name="http-video", daemon=True).start()
    except OSError as e:
        logging.getLogger("panel").warning("영상 포트 %d 못 엶 (%s) · 영상도 화면 포트로", port + 1, e)
    url = f"http://127.0.0.1:{port}/"
    print(f"웹 패널 {__version__}: {url}   ({'가짜 PLC' if a.fake else '실물 PLC'})")
    for p in panel.line.plcs.values():
        print(f"  {p.name:5} {p.label:14} {p.address}")
    profile = None
    if not a.no_browser:
        profile = open_screen(url, root / "edge_profile")
    try:
        opened = time.time()
        while not srv.quit.wait(0.5):
            # 화면 지킴이: 화면이 열린 뒤 20초 넘게 값을 안 물으면 (메모리 부족 오류 화면 · 멈춤 · 실수로 닫음) 다시 연다
            if profile and time.time() - opened > 60 and time.time() - max(srv.last_poll, opened) > 20:
                logging.getLogger("panel").warning("화면이 20초 넘게 응답 없음 → 화면을 다시 엽니다")
                close_screen(profile)
                time.sleep(2)
                profile = open_screen(url, root / "edge_profile") or profile
                opened = time.time()
        print("화면의 종료 버튼 → 패널을 끕니다 (라인은 그대로)")
    except KeyboardInterrupt:
        pass
    finally:
        close_screen(profile)
        srv.shutdown()
        panel.stop()
        if fake:
            fake.stop()


if __name__ == "__main__":
    main()
