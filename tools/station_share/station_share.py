"""스테이션 PC → 패널 PC 중계 (읽기 전용). 한 PC의 카메라 여러 대 + 로봇 위치를 라인 망에 내보낸다.

왜: 비전 · 로봇 프로그램의 화면 서버는 127.0.0.1에서만 열린다 (같은 서버에 로봇 정지 · 홈 · 조그 · 그리퍼 같은
    명령이 있어서 망에 열면 안 됨). 이 프로그램은 그 서버에서 '보기만' 해서 필요한 것만 밖으로 준다.

    비전1 + QR PC : python station_share.py --name V1_QR --cam V1=verdict1:http://127.0.0.1:8500
                        --cam QR=http://127.0.0.1:8785/api/frame --robot R1=http://127.0.0.1:8785/api/state
    비전2 + R2 PC : python station_share.py --name V2_R2 --cam R2=http://127.0.0.1:8510/api/r2/stream
                        --cam V2=verdict2:http://127.0.0.1:8510 --robot R2=http://127.0.0.1:8782/api/state
    R3 PC         : python station_share.py --name R3 --robot R3=http://127.0.0.1:8780/api/state

카메라 출처 (--cam 이름=출처):
    http://…/stream · …mjpg   실시간 영상 (연결을 열어 둔 채 최신 사진만)
    http://…/api/frame 등     사진 한 장 주소 (주기적으로 받음)
    verdict1:http://…:8500    비전1 '방금 판정한 사진' (판정 그림 얹힌 것). 운전 중에도 됨
    verdict2:http://…:8510    비전2 '방금 판정한 사진' (판정 그림 얹힌 것). 운전 중에도 됨
    비전1 · 비전2의 실시간 영상(/api/camera/…/stream)은 쓰지 않는다: 운전 중엔 비전 프로그램이 PLC 신호 때만
    찍어서 흘러가는 영상이 없고(거절됨), 운전 전에 열어 두면 비전 프로그램이 카메라를 못 잡아 라인을 막을 수 있다.

밖으로 여는 것 (GET만, 그 밖은 전부 거부):
    /cam/<이름>.mjpg   새 사진이 오는 즉시 밀어 주는 영상 (패널은 이쪽을 씀)
    /cam/<이름>.jpg    최신 사진 한 장
    /robot/<이름>.json 로봇 관절 q(도) · 위치 p(mm, 도) · 상태 · 그리퍼 · 공정 단계
    /health            살아 있는지 · 카메라 · 로봇마다 마지막 성공
    (옛 주소 /cam.jpg · /cam.mjpg · /robot.json 은 첫 번째 것)

지키는 것:
    - 원래 프로그램에는 GET만 보낸다 (POST · 명령 없음). 원래 프로그램 코드는 바꾸지 않는다.
    - 누가 보고 있을 때만 가져온다 (마지막 요청 뒤 10초 지나면 멈춤) → 평소엔 PC에 일을 더 주지 않음.
    - 영상은 1초 --fps 장까지 (기본 15), 판정 사진은 1초 한 번 새 판정이 있나만 본다, 로봇 위치는 1초 --hz 번까지 (기본 5).
    - OpenCV가 있으면 사진을 폭 --width(기본 640)로 줄여 보낸다 (패널 PC가 가볍게).
    - --allow 에 적힌 PC(기본: 패널 192.168.3.146 + 이 PC)만 받는다. 방화벽도 같이 막을 것.
    - 이 중계가 죽거나 꺼져도 비전 · 로봇 · PLC는 아무 영향 없음 (라인 독립 원칙).
파이썬 3.8 이상, 표준 라이브러리만 (OpenCV는 있으면 씀).
"""
from __future__ import annotations

import argparse
import json
import socket
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

IDLE_S = 10.0           # 마지막 요청 뒤 이만큼 지나면 가져오기를 멈춘다
TIMEOUT_S = 2.0
MAX_JPEG = 4 * 1024 * 1024
SOI, EOI = bytes([0xFF, 0xD8]), bytes([0xFF, 0xD9])   # JPEG 시작 · 끝
PNG = bytes([0x89]) + b"PNG"
CRLF = bytes([13, 10])
SHRINK = {"w": 640, "q": 70}                          # main()에서 --width · --quality 로 바꿈
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open   # 윈도우 프록시 설정을 타지 않게
try:                                                  # 비전 PC에는 보통 OpenCV가 있다. 없으면 원본 그대로 보냄
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except Exception:  # noqa: BLE001
    cv2 = None


def shrink(img: bytes) -> bytes:
    """패널 PC(Atom)가 큰 사진을 풀고 줄이느라 느려지지 않게, 여기서 폭 640 정도 JPEG로 줄여 보낸다."""
    if cv2 is None or not SHRINK["w"]:
        return img
    try:
        im = cv2.imdecode(np.frombuffer(img, np.uint8), cv2.IMREAD_COLOR)
        h, w = im.shape[:2]
        if w > SHRINK["w"]:
            im = cv2.resize(im, (SHRINK["w"], round(h * SHRINK["w"] / w)), interpolation=cv2.INTER_AREA)
        ok, out = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, SHRINK["q"]])
        return out.tobytes() if ok and (len(out) < len(img) or not img.startswith(SOI)) else img
    except Exception:  # noqa: BLE001
        return img


def get(url: str, limit: int = MAX_JPEG) -> tuple[bytes, str]:
    with OPEN(url, timeout=TIMEOUT_S) as r:
        return r.read(limit), r.headers.get("Content-Type", "")


def get_json(url: str):
    return json.loads(get(url, 1024 * 1024)[0].decode("utf-8"))


# ---- 출처마다 '지금 사진' 가져오기: (바뀜 표시, 사진 또는 사진을 받는 함수). 표시가 같으면 새 사진이 아님 ----
def fetch_frame(url: str):
    body, _ = get(url)
    if not (body.startswith(SOI) or body.startswith(PNG)):
        raise ValueError("사진이 아님")
    return time.time(), body


def fetch_verdict1(base: str):
    """비전1(vision-ai): 마지막 판정 (/api/bridge/history) → 그 판정의 판정 그림 사진 (/api/bridge/photo/<시각>)."""
    items = get_json(base + "/api/bridge/history?limit=3").get("items") or []
    it = next((x for x in items if x.get("photo")), None)
    if not it:
        raise LookupError("판정 사진 없음 (아직 판정 전)")
    t = str(it.get("time", ""))
    return t, (lambda: get(base + "/api/bridge/photo/" + urllib.parse.quote(t))[0])


def fetch_verdict2(base: str):
    """비전2(vision-v2): 마지막 기록 사진 (/api/logs/ng?limit=1, PASS도 저장됨) → 판정 그림 얹어서 (overlay=1)."""
    latest = get_json(base + "/api/logs/ng?limit=1").get("latest")
    if not latest:
        raise LookupError("판정 사진 없음 (아직 판정 전)")
    rel = str(latest.get("relpath", ""))
    return rel, (lambda: get(base + "/api/logs/ng/image/" + urllib.parse.quote(rel) + "?overlay=1")[0])


class Source:
    """사진 출처 하나. 누가 보고 있을 때만 주기적으로 묻고, 새 사진일 때만 받아 들고 있는다."""

    def __init__(self, name: str, url: str, period: float, fn):
        self.name, self.url, self.period, self.fn = name, url, period, fn
        self.value, self.ok_at, self.err, self.seq, self.key = None, 0.0, "", 0, None
        self.want_at = 0.0
        self.lock = threading.Lock()
        threading.Thread(target=self._loop, name=f"cam-{name}", daemon=True).start()

    def want(self):
        self.want_at = time.time()
        with self.lock:
            return self.value

    def _put(self, img: bytes, key) -> None:
        img = shrink(img)
        with self.lock:
            self.value, self.ok_at, self.err, self.seq, self.key = img, time.time(), "", self.seq + 1, key

    def _once(self) -> None:
        key, got = self.fn(self.url)
        if key == self.key:                      # 새 판정 없음: 그대로
            with self.lock:
                self.ok_at, self.err = time.time(), ""
            return
        self._put(got() if callable(got) else got, key)

    def _loop(self):
        while True:
            t0 = time.time()
            if t0 - self.want_at < IDLE_S:
                try:
                    self._once()
                except Exception as e:  # noqa: BLE001 — 출처가 꺼져 있어도 중계는 계속
                    self.err = f"{type(e).__name__}: {e}"[:160]
            time.sleep(max(0.05, self.period - (time.time() - t0)))


class StreamSource(Source):
    """MJPEG 영상: 누가 보는 동안 연결을 계속 열어 두고 최신 사진만 들고 있는다 (사진마다 다시 연결하면 느림)."""

    def _read(self):
        with OPEN(self.url, timeout=TIMEOUT_S + 3) as r:
            buf, kept = b"", 0.0
            while time.time() - self.want_at < IDLE_S:
                chunk = r.read1(65536) if hasattr(r, "read1") else r.read(8192)
                if not chunk:
                    raise EOFError("영상이 끊김")
                buf += chunk
                while True:                       # 버퍼 안의 다 온 사진들 중 정한 간격의 것만
                    a = buf.find(SOI)
                    b = buf.find(EOI, a + 2) if a >= 0 else -1
                    if a < 0 or b < 0:
                        buf = buf[-1:] if a < 0 else buf[a:]
                        break
                    jpg, buf = buf[a:b + 2], buf[b + 2:]
                    now = time.time()
                    if now - kept >= self.period:
                        kept = now
                        self._put(jpg, now)
                if len(buf) > MAX_JPEG:
                    buf = b""

    def _loop(self):
        while True:
            if time.time() - self.want_at < IDLE_S:
                try:
                    self._read()
                except Exception as e:  # noqa: BLE001
                    self.err = f"{type(e).__name__}: {e}"[:160]
                    time.sleep(1.0)
            else:
                time.sleep(0.2)


ROBOT_KEYS = ("q", "p", "op", "op_state", "ok", "do0", "do1", "err")
EXTRA_KEYS = ("grip", "phase", "phase_at", "slot", "inserted", "busy", "mode", "stop", "error", "in_keepout", "now")


def fetch_robot(url: str) -> dict:
    """watch · dashboard 화면의 /api/state 에서 로봇 부분만 골라 낸다 (이벤트 · 기록 · 설정은 내보내지 않음)."""
    d = get_json(url)
    robot = d.get("robot") or {}
    out = {"robot": {k: robot.get(k) for k in ROBOT_KEYS if k in robot}}
    for k in EXTRA_KEYS:
        if k in d and isinstance(d[k], (str, int, float, bool, type(None))):
            out[k] = d[k]
    state = d.get("state")
    if isinstance(state, dict):                       # R3 dashboard: 공정 단계
        out["state"] = {k: v for k, v in state.items() if isinstance(v, (str, int, float, bool, type(None)))}
    return out


class RobotSource:
    def __init__(self, name: str, url: str, rate: float):
        self.name, self.url, self.period = name, url, 1.0 / max(0.2, rate)
        self.value, self.ok_at, self.err, self.want_at = None, 0.0, "", 0.0
        threading.Thread(target=self._loop, name=f"robot-{name}", daemon=True).start()

    def want(self):
        self.want_at = time.time()
        return self.value if self.value is not None and time.time() - self.ok_at < 3.0 else None

    def _loop(self):
        while True:
            t0 = time.time()
            if t0 - self.want_at < IDLE_S:
                try:
                    self.value, self.ok_at, self.err = fetch_robot(self.url), time.time(), ""
                except Exception as e:  # noqa: BLE001
                    self.err = f"{type(e).__name__}: {e}"[:160]
            time.sleep(max(0.05, self.period - (time.time() - t0)))


def make_cam(name: str, spec: str, fps: float) -> Source:
    for kind, fn, period in (("verdict1:", fetch_verdict1, 1.0), ("verdict2:", fetch_verdict2, 1.5)):
        if spec.startswith(kind):
            return Source(name, spec[len(kind):].rstrip("/"), period, fn)
    if spec.rstrip("/").endswith(("stream", "mjpg")):
        return StreamSource(name, spec, 1.0 / max(0.5, fps), None)
    return Source(name, spec, 1.0 / max(0.5, min(fps, 5.0)), fetch_frame)


def local_only(spec: str) -> bool:
    url = spec.split(":", 1)[1] if spec.startswith(("verdict1:", "verdict2:")) else spec
    return urllib.parse.urlparse(url).hostname in ("127.0.0.1", "localhost", "::1")


def pairs(items, what: str, ap) -> dict:
    out = {}
    for x in items or []:
        if "=" not in x:
            ap.error(f"{what} 는 이름=주소 로: {x}")
        k, v = x.split("=", 1)
        if not local_only(v.strip()):
            ap.error(f"출처는 이 PC 안(127.0.0.1)만: {v}")
        out[k.strip().upper()] = v.strip()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="스테이션 → 패널 읽기 전용 중계 (카메라 여러 대 · 로봇 위치)")
    ap.add_argument("--name", required=True, help="이 PC 이름 (예: V1_QR · V2_R2 · R3)")
    ap.add_argument("--cam", action="append", help="카메라 이름=출처 (여러 번). 이름: V1 · QR · V2 · R2")
    ap.add_argument("--robot", action="append", help="로봇 이름=watch 화면의 /api/state 주소 (R1 · R2 · R3)")
    ap.add_argument("--state", help="(옛 방식) 로봇 /api/state 주소, 이름은 --name")
    ap.add_argument("--port", type=int, default=8590)
    ap.add_argument("--host", default="0.0.0.0", help="기본 0.0.0.0 (라인 망). --allow 로 받을 PC를 정한다")
    ap.add_argument("--allow", default="192.168.3.146,192.168.3.179", help="받을 PC IP, 쉼표로 여러 개 (이 PC는 늘 허용)")
    ap.add_argument("--fps", type=float, default=15.0, help="영상 1초에 최대 몇 장 (기본 15)")
    ap.add_argument("--hz", type=float, default=5.0, help="로봇 위치 1초에 최대 몇 번 (기본 5)")
    ap.add_argument("--width", type=int, default=640, help="보내는 사진 폭 (OpenCV 있을 때만 줄임, 0 = 원본)")
    ap.add_argument("--quality", type=int, default=70, help="보내는 사진 JPEG 품질")
    a = ap.parse_args()
    SHRINK.update(w=a.width, q=a.quality)
    cams_cfg = pairs(a.cam, "--cam", ap)
    robots_cfg = pairs(a.robot, "--robot", ap)
    if a.state:
        robots_cfg.setdefault(a.name.upper(), a.state)
    if not cams_cfg and not robots_cfg:
        ap.error("--cam 또는 --robot 중 하나는 있어야 함")

    allow = {x.strip() for x in a.allow.split(",") if x.strip()} | {"127.0.0.1", "::1"}
    cams = {n: make_cam(n, s, a.fps) for n, s in cams_cfg.items()}
    robots = {n: RobotSource(n, u, a.hz) for n, u in robots_cfg.items()}
    first_cam = next(iter(cams.values()), None)
    first_robot = next(iter(robots.values()), None)
    boot = time.time()

    def ago(s) -> dict:
        return {"ok_ago_s": round(time.time() - s.ok_at, 1) if s.ok_at else None, "err": s.err}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _deny(self):
            self._send(405, b"read only", "text/plain")

        do_POST = do_PUT = do_DELETE = do_PATCH = _deny

        def _mjpeg(self, cam: Source):
            """새 사진이 오는 즉시 밀어 줌 (요청 왕복 없음). 판정 사진은 새 판정 때만 바뀐다."""
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last, beat = -1, time.time()
            try:
                while True:
                    v = cam.want()
                    if v is not None and (cam.seq != last or time.time() - beat > 5):   # 5초마다 같은 사진 한 번 더: 연결이 살아 있음
                        last, beat = cam.seq, time.time()
                        ctype = b"image/png" if v.startswith(PNG) else b"image/jpeg"
                        self.wfile.write(b"--frame" + CRLF + b"Content-Type: " + ctype + CRLF + b"Content-Length: "
                                         + str(len(v)).encode() + CRLF + CRLF + v + CRLF)
                        self.wfile.flush()
                    time.sleep(0.015)
            except OSError:                           # 패널이 끊음 (칸을 닫거나 화면이 바뀜)
                return

        def do_GET(self):
            if self.client_address[0] not in allow:
                return self._send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path.startswith("/cam/") or path in ("/cam.jpg", "/cam.mjpg"):
                if path.startswith("/cam/"):
                    n, _, ext = path[5:].rpartition(".")
                    cam = cams.get(n.upper())
                else:
                    ext, cam = path.rsplit(".", 1)[1], first_cam
                if cam is None:
                    return self._send(404, b"no such camera", "text/plain")
                if ext == "mjpg":
                    return self._mjpeg(cam)
                v = cam.want()
                if not v:
                    return self._send(404, b"no picture", "text/plain")
                return self._send(200, v, "image/png" if v.startswith(PNG) else "image/jpeg")
            if path.startswith("/robot/") or path == "/robot.json":
                rob = robots.get(path[7:].rpartition(".")[0].upper()) if path.startswith("/robot/") else first_robot
                v = rob.want() if rob else None
                if v is None:
                    return self._send(404, b'{"error":"no data"}', "application/json")
                return self._send(200, json.dumps({"name": rob.name, "t": rob.ok_at, **v}).encode(), "application/json")
            if path == "/health":
                h = {"name": a.name, "up_s": int(time.time() - boot),
                     "cams": {n: ago(s) for n, s in cams.items()}, "robots": {n: ago(s) for n, s in robots.items()}}
                if first_cam:
                    h["cam"] = ago(first_cam)       # 옛 패널용
                if first_robot:
                    h["robot"] = ago(first_robot)
                return self._send(200, json.dumps(h, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            self._send(404, b"not found", "text/plain")

    class S(ThreadingHTTPServer):
        daemon_threads, allow_reuse_address = True, False

    srv = S((a.host, a.port), H)
    ip = socket.gethostbyname(socket.gethostname())
    print(f"[{a.name}] 중계 켜짐: http://{ip}:{a.port}/  (받는 PC: {', '.join(sorted(allow))})")
    print(f"  사진 폭: {a.width if cv2 is not None else '원본(OpenCV 없음)'}")
    for n, s in cams_cfg.items():
        print(f"  카메라 {n:3} <- {s}")
    for n, u in robots_cfg.items():
        print(f"  로봇   {n:3} <- {u}")
    print("  끄기: Ctrl+C 또는 창 닫기 (꺼도 라인에는 영향 없음)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
