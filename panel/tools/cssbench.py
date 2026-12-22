"""CSS 를 바꿔 끼웠을 때 화면이 CPU 를 얼마나 쓰는지 잰다 (움직임 · 그림자처럼 '보이는 것'의 값을 숫자로).

    py -3 panel/tools/cssbench.py --secs 20 --page 01=http://…/#p=01 --page 02=… --css 지금= --css 2단=steps.css --css 없음=none.css [--gpu]

변형마다 Edge 를 새로 띄워(하나씩, 서로 방해 없게) 1024 × 768 로 열고, CSS 를 덧씌운 뒤 --secs 초 동안:
  스타일 계산 · 레이아웃 횟수 (CDP Performance.getMetrics), 화면 프로세스 일한 시간, 브라우저 전체 CPU 시간(그리기 프로세스 포함, 윈도우가 잰 값)
--gpu 를 안 주면 --disable-gpu (그래픽 가속 없는 패널에 가깝게: 그리기를 CPU 로 함).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memsoak import EDGE, WS  # noqa: E402


def cpu_s(tag: str) -> float:
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? { $_.CommandLine -like '*" + tag + "*' } | "
          "% { $_.KernelModeTime + $_.UserModeTime } | Measure-Object -Sum | % { $_.Sum }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    return float(out or 0) / 1e7


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", action="append", required=True)
    ap.add_argument("--css", action="append", required=True)
    ap.add_argument("--secs", type=float, default=20)
    ap.add_argument("--warm", type=float, default=7)
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--port", type=int, default=9560)
    a = ap.parse_args()
    exe = next(e for e in EDGE if os.path.exists(e))
    print(f"{'화면':6}{'변형':10}{'스타일/초':>10}{'레이아웃/초':>11}{'화면 프로세스 CPU':>18}{'브라우저 전체 CPU':>18}")
    for pg in a.page:
        pname, url = pg.split("=", 1)
        for cs in a.css:
            cname, cfile = cs.split("=", 1)
            css = Path(cfile).read_text(encoding="utf-8") if cfile else ""
            tmp = Path(tempfile.mkdtemp(prefix="cssb_"))
            args = [exe, "--headless=new", f"--remote-debugging-port={a.port}", f"--user-data-dir={tmp}", "--window-size=1024,768",
                    "--no-first-run", "--disable-extensions", "--hide-scrollbars", "about:blank"]
            if not a.gpu:
                args.insert(1, "--disable-gpu")
            p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(3)
                tab = json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{a.port}/json/new?about:blank", method="PUT"), timeout=5))
                ws = WS(tab["webSocketDebuggerUrl"])
                ws.call("Emulation.setDeviceMetricsOverride", {"width": 1024, "height": 768, "deviceScaleFactor": 1, "mobile": False})
                ws.call("Page.enable")
                ws.call("Performance.enable")
                ws.call("Page.navigate", {"url": url})
                time.sleep(a.warm)
                if css:
                    ws.call("Runtime.evaluate", {"expression": "(()=>{const s=document.createElement('style');s.textContent=" + json.dumps(css) + ";document.head.appendChild(s);})()"})
                time.sleep(1.5)

                def snap():
                    m = {x["name"]: x["value"] for x in ws.call("Performance.getMetrics")["metrics"]}
                    return m, cpu_s(tmp.name), time.time()
                m0, c0, t0 = snap()
                time.sleep(a.secs)
                m1, c1, t1 = snap()
                dt = t1 - t0
                print(f"{pname:6}{cname:10}{(m1['RecalcStyleCount'] - m0['RecalcStyleCount']) / dt:10.1f}{(m1['LayoutCount'] - m0['LayoutCount']) / dt:11.1f}"
                      f"{(m1['TaskDuration'] - m0['TaskDuration']) / dt * 100:17.1f}%{(c1 - c0) / dt * 100:17.1f}%", flush=True)
            finally:
                p.terminate()
                time.sleep(1.5)
                subprocess.run(["powershell", "-NoProfile", "-Command",
                                f"Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? {{ $_.CommandLine -like '*{tmp.name}*' }} | % {{ Stop-Process -Id $_.ProcessId -Force -EA 0 }}"],
                               capture_output=True)
                shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
