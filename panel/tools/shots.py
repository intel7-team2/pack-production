"""화면 사진 찍기 (1024 × 768, 패널 크기 그대로). 디자인 시안 비교용.

    py -3 panel/tools/shots.py out_dir  이름=주소  [이름=주소 ...]  [--css 파일] [--js "실행할 코드"] [--wait 3]

--css 의 내용을 화면에 덧붙인 뒤 찍는다 (시안: 원본을 고치지 않고 덧씌워 비교). memsoak.py 의 작은 CDP 클라이언트를 같이 쓴다.
"""
from __future__ import annotations

import argparse
import base64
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


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("pages", nargs="+")
    ap.add_argument("--css", default="")
    ap.add_argument("--js", default="")
    ap.add_argument("--wait", type=float, default=3)
    ap.add_argument("--port", type=int, default=9480)
    a = ap.parse_args()
    exe = next(e for e in EDGE if os.path.exists(e))
    css = Path(a.css).read_text(encoding="utf-8") if a.css else ""
    tmp = Path(tempfile.mkdtemp(prefix="shots_"))
    os.makedirs(a.out, exist_ok=True)
    p = subprocess.Popen([exe, "--headless=new", f"--remote-debugging-port={a.port}", f"--user-data-dir={tmp}", "--window-size=1024,768",
                          "--no-first-run", "--disable-extensions", "--hide-scrollbars", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        for spec in a.pages:
            name, url = spec.split("=", 1)
            req = urllib.request.Request(f"http://127.0.0.1:{a.port}/json/new?about:blank", method="PUT")   # 주소의 # 뒤는 여기로 안 넘어감 → 아래에서 직접 엶
            tab = json.load(urllib.request.urlopen(req, timeout=5))
            ws = WS(tab["webSocketDebuggerUrl"])
            ws.call("Emulation.setDeviceMetricsOverride", {"width": 1024, "height": 768, "deviceScaleFactor": 1, "mobile": False})
            ws.call("Page.enable")
            ws.call("Page.navigate", {"url": url})
            time.sleep(a.wait)
            if css:
                ws.call("Runtime.evaluate", {"expression": "(()=>{const s=document.createElement('style');s.textContent=" + json.dumps(css) + ";document.head.appendChild(s);window.dispatchEvent(new Event('resize'));})()"})
            if a.js:
                ws.call("Runtime.evaluate", {"expression": a.js, "awaitPromise": True})
            time.sleep(1.2)
            png = ws.call("Page.captureScreenshot", {"format": "png"})["data"]
            Path(a.out, name + ".png").write_bytes(base64.b64decode(png))
            print(name, "ok")
            urllib.request.urlopen(f"http://127.0.0.1:{a.port}/json/close/{tab['id']}", timeout=5).read()
    finally:
        p.terminate()
        time.sleep(1.5)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? {{ $_.CommandLine -like '*{tmp.name}*' }} | % {{ Stop-Process -Id $_.ProcessId -Force -EA 0 }}"],
                       capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
