"""화면 메모리 · CPU 오래 돌리기 시험 (12-21 V4).

화면을 Edge(머리 없는 모드)로 띄워 놓고 일정 간격으로
  - 브라우저 안: 강제 청소(GC) 뒤 JS 힙 · DOM 노드 수 · 이벤트 리스너 수 · 레이아웃 횟수 · 일한 시간(CPU)
  - 브라우저 밖: 그 화면 프로세스들의 Private Bytes (윈도우가 본 값)
을 적는다. 화면 하나에 Edge 하나(프로필 따로)라 프로세스 메모리가 섞이지 않는다.

    py -3 panel/tools/memsoak.py --minutes 10 --out out.csv  v3-01=http://127.0.0.1:18790/v3.html#p=01  v4-01=http://127.0.0.1:18790/#p=01

끝에 화면별로 처음(데워진 뒤) → 끝 값, 시간당 기울기, CPU 비율을 찍는다. 화면 사진도 남긴다 (--shots 폴더).
의존 패키지 없음 (웹소켓은 아래 작은 구현).
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe"]


class WS:
    """CDP용 아주 작은 웹소켓 클라이언트 (텍스트 프레임만)."""

    def __init__(self, url: str):
        u = urllib.parse.urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        head, self.buf = buf.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise RuntimeError(head.decode(errors="replace"))
        self.n = 0

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            got = self.s.recv(65536)
            if not got:
                raise EOFError
            self.buf += got
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self, op: int, data: bytes) -> None:
        hdr, ln, mask = bytearray([0x80 | op]), len(data), os.urandom(4)
        if ln < 126:
            hdr.append(0x80 | ln)
        elif ln < 65536:
            hdr.append(0x80 | 126); hdr += struct.pack(">H", ln)
        else:
            hdr.append(0x80 | 127); hdr += struct.pack(">Q", ln)
        self.s.sendall(bytes(hdr) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self) -> dict:
        msg = b""
        while True:
            b1, b2 = self._read(2)
            op, ln = b1 & 0x0F, b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._read(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._read(8))[0]
            data = self._read(ln)
            if op == 8:
                raise EOFError
            if op == 9:
                self._frame(10, data); continue
            if op in (0, 1, 2):
                msg += data
                if b1 & 0x80:
                    return json.loads(msg)

    def call(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        me = self.n
        self._frame(1, json.dumps({"id": me, "method": method, "params": params or {}}).encode())
        while True:
            m = self.recv()
            if m.get("id") == me:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m.get("result", {})


def procs() -> list[dict]:
    """msedge 프로세스들의 명령줄 · Private Bytes (윈도우가 본 값)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe' or Name='chrome.exe'\" | "
          "Select-Object ProcessId,CommandLine,PrivatePageCount,WorkingSetSize | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    try:
        d = json.loads(out)
    except json.JSONDecodeError:
        return []
    return d if isinstance(d, list) else [d]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", nargs="+", help="이름=주소")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--every", type=float, default=30, help="재는 간격(초)")
    ap.add_argument("--warm", type=float, default=60, help="처음 이만큼은 기울기 계산에서 뺌(초)")
    ap.add_argument("--out", default="memsoak.csv")
    ap.add_argument("--shots", default="")
    ap.add_argument("--port", type=int, default=9400)
    ap.add_argument("--nogpu", action="store_true", help="그래픽 가속 끔 (패널처럼 CPU 로 그리게)")
    a = ap.parse_args()
    exe = next((e for e in EDGE if os.path.exists(e)), None)
    if not exe:
        sys.exit("Edge / Chrome 없음")
    tmp = Path(tempfile.mkdtemp(prefix="memsoak_"))
    runs = []
    try:
        for i, spec in enumerate(a.pages):
            name, url = spec.split("=", 1)
            prof, port = tmp / f"p{i}", a.port + i
            p = subprocess.Popen([exe, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={prof}", "--window-size=1024,768",
                                  "--no-first-run", "--disable-extensions", "--disable-sync", "--disable-background-networking",
                                  "--disable-component-update", "--renderer-process-limit=1"] + (["--disable-gpu"] if a.nogpu else []) + [url],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            runs.append({"name": name, "url": url, "prof": str(prof), "port": port, "p": p, "rows": []})
        time.sleep(6)
        for r in runs:
            for _ in range(20):
                try:
                    tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{r['port']}/json/list", timeout=3))
                    page = next(t for t in tabs if t["type"] == "page")
                    r["ws"] = WS(page["webSocketDebuggerUrl"]); break
                except Exception:  # noqa: BLE001
                    time.sleep(1)
            r["ws"].call("Performance.enable")
            r["ws"].call("Emulation.setDeviceMetricsOverride", {"width": 1024, "height": 768, "deviceScaleFactor": 1, "mobile": False})   # 패널 화면 크기
        t0, end = time.time(), time.time() + a.minutes * 60
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "name", "heap_mb", "nodes", "listeners", "layouts", "styles", "task_s", "script_s", "rend_priv_mb", "all_priv_mb"])
            while True:
                ps = procs()
                for r in runs:
                    try:
                        r["ws"].call("HeapProfiler.collectGarbage")
                        m = {x["name"]: x["value"] for x in r["ws"].call("Performance.getMetrics")["metrics"]}
                    except Exception as e:  # noqa: BLE001
                        print(f"{r['name']}: 화면이 죽음 · 끊김 ({e})"); r["dead"] = True; continue
                    mine = [p for p in ps if r["prof"].lower() in (p.get("CommandLine") or "").lower()]
                    rend = sum(p["PrivatePageCount"] for p in mine if "--type=renderer" in p["CommandLine"]) / 1e6
                    row = [round(time.time() - t0), r["name"], round(m["JSHeapUsedSize"] / 1e6, 2), int(m["Nodes"]), int(m["JSEventListeners"]),
                           int(m["LayoutCount"]), int(m["RecalcStyleCount"]), round(m["TaskDuration"], 2), round(m["ScriptDuration"], 2),
                           round(rend, 1), round(sum(p["PrivatePageCount"] for p in mine) / 1e6, 1)]
                    r["rows"].append(row); w.writerow(row)
                f.flush()
                if time.time() >= end:
                    break
                time.sleep(max(1, a.every - (time.time() - t0) % a.every))
        if a.shots:
            os.makedirs(a.shots, exist_ok=True)
            for r in runs:
                if not r.get("dead"):
                    png = r["ws"].call("Page.captureScreenshot", {"format": "png"})["data"]
                    Path(a.shots, f"{r['name']}.png").write_bytes(base64.b64decode(png))
        print(f"{'화면':10} {'힙 MB':>14} {'노드':>14} {'화면 프로세스 MB':>18} {'프로세스 기울기':>14} {'CPU':>6} {'레이아웃/초':>10}")
        for r in runs:
            rows = [x for x in r["rows"] if x[0] >= a.warm] or r["rows"]
            if len(rows) < 2:
                print(r["name"], "자료 부족"); continue
            a0, b0 = rows[0], rows[-1]
            dt = (b0[0] - a0[0]) or 1
            n = len(rows); mx = sum(x[0] for x in rows) / n; my = sum(x[9] for x in rows) / n
            slope = sum((x[0] - mx) * (x[9] - my) for x in rows) / (sum((x[0] - mx) ** 2 for x in rows) or 1) * 3600
            print(f"{r['name']:10} {a0[2]:6.1f} → {b0[2]:5.1f} {a0[3]:6d} → {b0[3]:5d} {a0[9]:8.1f} → {b0[9]:7.1f} {slope:+10.1f} MB/h {100 * (b0[7] - a0[7]) / dt:5.1f}% {(b0[5] - a0[5]) / dt:9.1f}")
    finally:
        for r in runs:
            try:
                r["p"].terminate()
            except Exception:  # noqa: BLE001
                pass
        time.sleep(2)
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | ? {{ $_.CommandLine -like '*{tmp.name}*' }} | % {{ Stop-Process -Id $_.ProcessId -Force -EA 0 }}"],
                       capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
