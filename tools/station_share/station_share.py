"""스테이션 PC → 패널 PC 중계 (읽기 전용). 한 PC의 카메라 여러 대 + 로봇 위치를 라인 망에 내보낸다.

왜: 비전 · 로봇 프로그램의 화면 서버는 127.0.0.1에서만 열린다 (같은 서버에 로봇 정지 · 홈 · 조그 · 그리퍼 같은
    명령이 있어서 망에 열면 안 됨). 이 프로그램은 그 서버에서 '보기만' 해서 필요한 것만 밖으로 준다.

    아무 PC나     : python station_share.py --auto     (켜진 프로그램을 보고 아래 셋 중에서 스스로 고름)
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
    /cam/<이름>.jpg?after=<표시>&wait=<초>   (12/22, 패널 V4.2가 씀) 그 표시와 다른 새 사진이 생기면 바로 답함. 없으면 304.
                       응답 머리줄 X-Shot-Key 가 그 사진의 표시. 물을 때만 출처를 보므로 평소에는 비전 PC에 일을 주지 않음
    /cam/<이름>.jpg    최신 사진 한 장 (옛 방식)
    /cam/<이름>.mjpg   새 사진이 오는 즉시 밀어 주는 영상 (옛 패널)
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
import hashlib
import json
import socket
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "v3 (12/22)"
IDLE_S = 10.0           # 마지막 요청 뒤 이만큼 지나면 가져오기를 멈춘다
TIMEOUT_S = 2.0
ASK_S = 0.1              # ?after= 로 기다리는 동안 새 사진이 생겼나 다시 보는 간격. 출처의 답이 느리면 그 두 배를 쉰다 (비전 PC 부담 줄이기)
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
        self.want_at, self.ask_ms = 0.0, 0.0            # ask_ms: 출처가 마지막 물음에 답하는 데 걸린 시간
        self.lock, self.turn = threading.Lock(), threading.Lock()      # turn: 출처를 두 곳에서 한꺼번에 묻지 않게
        threading.Thread(target=self._loop, name=f"cam-{name}", daemon=True).start()

    def want(self):
        self.want_at = time.time()
        with self.lock:
            return self.value

    def _now(self):
        """(사진, 표시). 표시는 출처가 준 판정 시각 · 파일 이름을 줄인 것"""
        with self.lock:
            return self.value, hashlib.md5(str(self.key).encode("utf-8")).hexdigest()[:12]

    def fresh(self, after: str, wait: float):
        """after 와 다른 사진이 생길 때까지 wait 초까지 기다린다. 없으면 None. (폴링 간격을 기다리지 않고 그 자리에서 묻는다)"""
        end = time.time() + wait
        while True:
            t0 = time.time()
            try:
                with self.turn:
                    self._once()
            except Exception as e:  # noqa: BLE001
                self.err = f"{type(e).__name__}: {e}"[:160]
            took = time.time() - t0
            self.ask_ms = took * 1000
            img, key = self._now()
            if img and key != after:
                return img, key
            if time.time() >= end:
                return None
            time.sleep(max(ASK_S, 2 * took))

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
                    with self.turn:
                        self._once()
                except Exception as e:  # noqa: BLE001 — 출처가 꺼져 있어도 중계는 계속
                    self.err = f"{type(e).__name__}: {e}"[:160]
            time.sleep(max(0.05, self.period - (time.time() - t0)))


class StreamSource(Source):
    """MJPEG 영상: 누가 보는 동안 연결을 계속 열어 두고 최신 사진만 들고 있는다 (사진마다 다시 연결하면 느림)."""

    def fresh(self, after: str, wait: float):
        """물은 뒤에 들어온 장면을 준다 (연결이 닫혀 있었으면 열릴 때까지 기다림)"""
        t0, end = time.time(), time.time() + max(wait, 1.5)
        while time.time() < end:
            self.want()
            if self.ok_at >= t0:
                return self._now()
            time.sleep(0.02)
        return None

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


# --auto: 이 PC에 켜져 있는 프로그램의 포트로 자리를 정한다 (어느 PC에 줘도 같은 bat 하나)
AUTO = (("V1_QR", (8500, 8785), ["V1=verdict1:http://127.0.0.1:8500", "QR=http://127.0.0.1:8785/api/frame"], ["R1=http://127.0.0.1:8785/api/state"]),
        ("V2_R2", (8510, 8782), ["R2=http://127.0.0.1:8510/api/r2/stream", "V2=verdict2:http://127.0.0.1:8510"], ["R2=http://127.0.0.1:8782/api/state"]),
        ("R3", (8780,), [], ["R3=http://127.0.0.1:8780/api/state"]))
AUTO_WHAT = {8500: "비전 1", 8785: "R1 관제(QR 카메라)", 8510: "비전 2", 8782: "R2 프로그램", 8780: "R3 대시보드"}


def port_open(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def pick_station(a) -> None:
    """켜진 프로그램을 보고 --name · --cam · --robot 을 채운다. 하나도 없으면 켜질 때까지 기다린다."""
    told = False
    while True:
        on = [p for g in AUTO for p in g[1] if port_open(p)]
        got = [g for g in AUTO if any(p in on for p in g[1])]
        if got:
            break
        if not told:
            told = True
            print("이 PC에 비전 · 로봇 프로그램이 아직 안 켜져 있습니다. 먼저 켜 주세요. 켜지면 저절로 시작합니다.")
            print("  찾는 것: " + ", ".join(f"{n}({p})" for p, n in AUTO_WHAT.items()))
        time.sleep(3)
    print("켜진 프로그램: " + ", ".join(AUTO_WHAT[p] for p in on))
    off = [p for g in got for p in g[1] if p not in on]
    if off:
        print("아직 안 켜진 것: " + ", ".join(AUTO_WHAT[p] for p in off) + "  (나중에 켜도 저절로 이어짐)")
    a.name = "+".join(g[0] for g in got)
    a.cam, a.robot = [x for g in got for x in g[2]], [x for g in got for x in g[3]]


def is_panel_server() -> bool:
    """이 PC가 패널 서버인가 (여기서 켜면 서버가 자기 자신을 카메라 PC로 착각한다)"""
    try:
        return bool(get_json("http://127.0.0.1:8790/api/hello").get("main"))
    except Exception:  # noqa: BLE001
        return False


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
    ap.add_argument("--name", default="", help="이 PC 이름 (예: V1_QR · V2_R2 · R3)")
    ap.add_argument("--auto", action="store_true", help="켜져 있는 비전 · 로봇 프로그램을 보고 이름 · 카메라 · 로봇을 스스로 정함")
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
    if a.port == 8590 and is_panel_server():
        print("이 PC는 패널 서버입니다. 긴빠이모듈은 카메라 · 로봇이 연결된 PC에서만 켜세요.")
        return
    if a.auto:
        pick_station(a)
    if not a.name:
        ap.error("--name 또는 --auto 가 있어야 함")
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
        d = {"ok_ago_s": round(time.time() - s.ok_at, 1) if s.ok_at else None, "err": s.err}
        if getattr(s, "ask_ms", 0):
            d["ask_ms"] = round(s.ask_ms)
        return d

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str, key: str = ""):
            self.send_response(code)
            if key:
                self.send_header("X-Shot-Key", key)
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
                q = urllib.parse.parse_qs(self.path.partition("?")[2], keep_blank_values=True)
                if "after" in q:                      # 새 사진이 생기면 바로 (판정 순간에 패널이 묻는다)
                    try:
                        wait = max(0.0, min(5.0, float((q.get("wait") or ["0"])[0])))
                    except ValueError:
                        wait = 0.0
                    got = cam.fresh(q["after"][0], wait)
                    if not got:
                        return self._send(304 if cam.value else 404, b"", "text/plain")
                    return self._send(200, got[0], "image/png" if got[0].startswith(PNG) else "image/jpeg", got[1])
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
                h = {"name": a.name, "ver": VERSION, "up_s": int(time.time() - boot),
                     "cams": {n: ago(s) for n, s in cams.items()}, "robots": {n: ago(s) for n, s in robots.items()}}
                if first_cam:
                    h["cam"] = ago(first_cam)       # 옛 패널용
                if first_robot:
                    h["robot"] = ago(first_robot)
                return self._send(200, json.dumps(h, ensure_ascii=False).encode(), "application/json; charset=utf-8")
            self._send(404, b"not found", "text/plain")

    class S(ThreadingHTTPServer):
        daemon_threads, allow_reuse_address = True, False

    try:
        srv = S((a.host, a.port), H)
    except OSError:
        print(f"{a.port} 포트를 이미 쓰고 있습니다. 먼저 켜 둔 중계 창(옛 긴빠이모듈)을 닫고 다시 여세요.")
        return
    ip = socket.gethostbyname(socket.gethostname())
    print(f"긴빠이모듈 {VERSION}  [{a.name}] 켜짐: http://{ip}:{a.port}/  (받는 PC: {', '.join(sorted(allow))})")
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
