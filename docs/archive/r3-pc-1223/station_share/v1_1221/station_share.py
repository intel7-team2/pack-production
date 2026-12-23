"""스테이션 PC → 패널 PC 중계 (읽기 전용). 카메라 사진 한 장 + 로봇 위치를 라인 망에 내보낸다.

왜: 비전 · 로봇 프로그램의 화면 서버는 127.0.0.1에서만 열린다 (같은 서버에 로봇 정지 · 홈 · 조그 · 그리퍼 같은
    명령이 있어서 망에 열면 안 됨). 이 프로그램은 그 서버에서 '보기만' 해서 필요한 것만 밖으로 준다.

    python station_share.py --name V1 --cam http://127.0.0.1:8500/api/camera/top/stream
    python station_share.py --name R1 --cam http://127.0.0.1:8785/api/frame --state http://127.0.0.1:8785/api/state
    python station_share.py --name R3 --state http://127.0.0.1:8780/api/state

밖으로 여는 것 (GET만, 그 밖은 전부 거부):
    /cam.jpg      최신 카메라 사진 (JPEG). 없으면 404
    /robot.json   로봇 관절 q(도) · 위치 p(mm, 도) · 상태 · 그리퍼 · 공정 단계. 없으면 404
    /health       이 중계가 살아 있는지 · 각 출처의 마지막 성공 시각

지키는 것:
    - 원래 프로그램에는 GET만 보낸다 (POST · 명령 없음). 원래 프로그램 코드는 바꾸지 않는다.
    - 누가 보고 있을 때만 가져온다 (마지막 요청 뒤 10초 지나면 멈춤) → 평소엔 비전 PC에 일을 더 주지 않음.
    - 카메라는 1초에 --fps 장까지만 (기본 2), 로봇 위치는 1초에 --hz 번까지만 (기본 5).
    - --allow 에 적힌 PC(기본: 패널 192.168.3.146 + 이 PC)만 받는다. 방화벽도 같이 막을 것.
    - 이 중계가 죽거나 꺼져도 비전 · 로봇 · PLC는 아무 영향 없음 (라인 독립 원칙).
파이썬 3.8 이상, 표준 라이브러리만.
"""
from __future__ import annotations

import argparse
import json
import socket
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IDLE_S = 10.0           # 마지막 요청 뒤 이만큼 지나면 가져오기를 멈춘다
TIMEOUT_S = 2.0
MAX_JPEG = 4 * 1024 * 1024


def read_one_mjpeg(url: str) -> bytes:
    """multipart MJPEG 스트림에서 사진 한 장만 읽고 끊는다 (계속 붙어 있지 않음 → 원래 프로그램 부담 최소)."""
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
        buf = b""
        while len(buf) < MAX_JPEG:
            chunk = r.read1(16384) if hasattr(r, "read1") else r.read(4096)   # 온 만큼만 (작은 사진에서 멈추지 않게)
            if not chunk:
                break
            buf += chunk
            a = buf.find(b"\xff\xd8")
            if a >= 0:
                b = buf.find(b"\xff\xd9", a + 2)
                if b >= 0:
                    return buf[a:b + 2]
    raise ValueError("스트림에서 JPEG를 못 찾음")


def get(url: str) -> tuple[bytes, str]:
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as r:
        return r.read(MAX_JPEG), r.headers.get("Content-Type", "")


def fetch_cam(url: str) -> bytes:
    if url.rstrip("/").endswith("stream"):
        return read_one_mjpeg(url)
    body, ctype = get(url)
    if "multipart" in ctype:
        return read_one_mjpeg(url)
    if not body.startswith(b"\xff\xd8"):
        raise ValueError("JPEG가 아님")
    return body


ROBOT_KEYS = ("q", "p", "op", "op_state", "ok", "do0", "do1", "err")
EXTRA_KEYS = ("grip", "phase", "phase_at", "slot", "inserted", "busy", "mode", "stop", "error", "in_keepout", "now")


def fetch_robot(url: str) -> dict:
    """watch · dashboard 화면의 /api/state 에서 로봇 부분만 골라 낸다 (이벤트 · 기록 · 설정은 내보내지 않음)."""
    body, _ = get(url)
    d = json.loads(body.decode("utf-8"))
    robot = d.get("robot") or {}
    out = {"robot": {k: robot.get(k) for k in ROBOT_KEYS if k in robot}}
    for k in EXTRA_KEYS:
        if k in d and isinstance(d[k], (str, int, float, bool, type(None))):
            out[k] = d[k]
    state = d.get("state")
    if isinstance(state, dict):                       # R3 dashboard: 공정 단계
        out["state"] = {k: v for k, v in state.items() if isinstance(v, (str, int, float, bool, type(None)))}
    return out


class Source:
    """출처 하나: 누가 보고 있을 때만 주기적으로 가져와 마지막 값을 들고 있는다."""

    def __init__(self, name: str, url: str, rate: float, fn):
        self.name, self.url, self.period, self.fn = name, url, 1.0 / max(0.2, rate), fn
        self.value, self.ok_at, self.err = None, 0.0, ""
        self.want_at = 0.0
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, name=f"src-{name}", daemon=True).start()

    def want(self):
        self.want_at = time.time()
        with self.lock:
            fresh = self.value is not None and time.time() - self.ok_at < 3.0
            return self.value if fresh else None

    def _loop(self):
        while True:
            t0 = time.time()
            if t0 - self.want_at < IDLE_S:
                try:
                    v = self.fn(self.url)
                    with self.lock:
                        self.value, self.ok_at, self.err = v, time.time(), ""
                except Exception as e:  # noqa: BLE001 — 출처가 꺼져 있어도 중계는 계속
                    self.err = f"{type(e).__name__}: {e}"[:160]
            time.sleep(max(0.05, self.period - (time.time() - t0)))


def main() -> None:
    ap = argparse.ArgumentParser(description="스테이션 → 패널 읽기 전용 중계 (카메라 사진 · 로봇 위치)")
    ap.add_argument("--name", required=True, help="이 스테이션 이름 (V1 · V2 · R1 · R2 · R3)")
    ap.add_argument("--cam", help="원래 프로그램의 카메라 주소 (…/stream MJPEG 또는 JPEG 한 장)")
    ap.add_argument("--state", help="원래 프로그램의 /api/state 주소 (로봇 위치)")
    ap.add_argument("--port", type=int, default=8590)
    ap.add_argument("--host", default="0.0.0.0", help="기본 0.0.0.0 (라인 망). --allow 로 받을 PC를 정한다")
    ap.add_argument("--allow", default="192.168.3.146", help="받을 PC IP, 쉼표로 여러 개 (이 PC는 늘 허용)")
    ap.add_argument("--fps", type=float, default=2.0, help="카메라 사진 1초에 최대 몇 장 (기본 2)")
    ap.add_argument("--hz", type=float, default=5.0, help="로봇 위치 1초에 최대 몇 번 (기본 5)")
    a = ap.parse_args()
    if not a.cam and not a.state:
        ap.error("--cam 또는 --state 중 하나는 있어야 함")
    for u in filter(None, (a.cam, a.state)):
        host = urllib.request.urlparse(u).hostname
        if host not in ("127.0.0.1", "localhost", "::1"):
            ap.error(f"출처는 이 PC 안(127.0.0.1)만: {u}")

    allow = {x.strip() for x in a.allow.split(",") if x.strip()} | {"127.0.0.1", "::1"}
    cam = Source("cam", a.cam, a.fps, fetch_cam) if a.cam else None
    rob = Source("robot", a.state, a.hz, fetch_robot) if a.state else None
    boot = time.time()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")      # 패널 화면(다른 주소)에서 읽을 수 있게. 읽기 전용이라 괜찮음
            self.end_headers()
            self.wfile.write(body)

        def _deny(self):
            self._send(405, b"read only", "text/plain")

        do_POST = do_PUT = do_DELETE = do_PATCH = _deny

        def do_GET(self):
            if self.client_address[0] not in allow:
                return self._send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path == "/cam.jpg" and cam:
                v = cam.want()
                return self._send(200, v, "image/jpeg") if v else self._send(404, b"no picture", "text/plain")
            if path == "/robot.json" and rob:
                v = rob.want()
                if v is None:
                    return self._send(404, b'{"error":"no data"}', "application/json")
                return self._send(200, json.dumps({"name": a.name, "t": rob.ok_at, **v}).encode(), "application/json")
            if path == "/health":
                h = {"name": a.name, "up_s": int(time.time() - boot)}
                for s in filter(None, (cam, rob)):
                    h[s.name] = {"ok_ago_s": round(time.time() - s.ok_at, 1) if s.ok_at else None, "err": s.err}
                return self._send(200, json.dumps(h, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            self._send(404, b"not found", "text/plain")

    class S(ThreadingHTTPServer):
        daemon_threads, allow_reuse_address = True, False

    srv = S((a.host, a.port), H)
    ip = socket.gethostbyname(socket.gethostname())
    print(f"[{a.name}] 중계 켜짐: http://{ip}:{a.port}/  (받는 PC: {', '.join(sorted(allow))})")
    if cam:
        print(f"  /cam.jpg     ← {a.cam}  (1초에 {a.fps:g}장까지)")
    if rob:
        print(f"  /robot.json  ← {a.state}  (1초에 {a.hz:g}번까지)")
    print("  끄기: Ctrl+C 또는 창 닫기 (꺼도 라인에는 영향 없음)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
