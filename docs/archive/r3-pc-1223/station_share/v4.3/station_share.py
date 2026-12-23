"""스테이션 PC → 패널 PC 중계. 한 PC의 카메라 여러 대 + 로봇 위치를 라인 망에 내보내고, 긴급 정지 때만 로봇을 세우고 이어 준다 (v4).

왜: 비전 · 로봇 프로그램의 화면 서버는 127.0.0.1에서만 열린다 (같은 서버에 로봇 정지 · 홈 · 조그 · 그리퍼 같은
    명령이 있어서 망에 열면 안 됨). 이 프로그램은 그 서버에서 '보기만' 해서 필요한 것만 밖으로 준다.

    아무 PC나     : python station_share.py --auto     (켜진 프로그램을 보고 아래 셋 중에서 스스로 고름)
    비전1 + QR PC : python station_share.py --name V1_QR --cam V1=verdict1:http://127.0.0.1:8500
                        --cam QR=qr:http://127.0.0.1:8785 --robot R1=http://127.0.0.1:8785/api/state
    비전2 + R2 PC : python station_share.py --name V2_R2 --cam R2=http://127.0.0.1:8510/api/r2/stream
                        --cam V2=verdict2:http://127.0.0.1:8510 --robot R2=http://127.0.0.1:8510/api/r2/status
    R3 PC         : python station_share.py --name R3 --robot R3=http://127.0.0.1:8780/api/state

카메라 출처 (--cam 이름=출처):
    http://…/stream · …mjpg   실시간 영상 (연결을 열어 둔 채 최신 사진만)
    http://…/api/frame 등     사진 한 장 주소 (주기적으로 받음)
    qr:http://…:8785          R1 관제의 QR 화면. 읽은 QR 의 테두리 · 번호 · 걸린 시간을 응답 머리줄 X-Shot-Info 로 같이 준다
                              (R1 관제가 스스로 계산해 둔 값. 여기서 다시 읽지 않는다)
    verdict1:http://…:8500    비전1 '방금 판정한 사진' (판정 그림 얹힌 것). 운전 중에도 됨
    verdict2:http://…:8510    비전2 '방금 판정한 사진' (판정 그림 얹힌 것). 운전 중에도 됨
    비전1 · 비전2의 실시간 영상(/api/camera/…/stream)은 쓰지 않는다: 운전 중엔 비전 프로그램이 PLC 신호 때만
    찍어서 흘러가는 영상이 없고(거절됨), 운전 전에 열어 두면 비전 프로그램이 카메라를 못 잡아 라인을 막을 수 있다.

밖으로 여는 것:
    POST /do/<R1·R2·R3>/<일>   패널 서버(--ctl, 기본 192.168.3.179)만. 할 수 있는 일은 아래 표(DO)에 적힌 것뿐이고, 원래 프로그램의 자기 버튼을 대신 누른다.
                       stop   그 자리에 세움 (언제든)
                       resume · auto · home · fresh · open   이 중계가 stop 으로 세운 로봇에만 한 번
                       manual_open · manual_close · manual_home   (R2) HMI 시험 창. R2 라인이 서 있고 로봇이 쉴 때만
                       → 라인이 도는 동안에는 망에서 로봇을 세울 수만 있다
    아래는 GET:
    /cam/<이름>.jpg?after=<표시>&wait=<초>   (12/22, 패널 V4.2가 씀) 그 표시와 다른 새 사진이 생기면 바로 답함. 없으면 304.
                       응답 머리줄 X-Shot-Key 가 그 사진의 표시. 물을 때만 출처를 보므로 평소에는 비전 PC에 일을 주지 않음
    /cam/<이름>.jpg    최신 사진 한 장 (옛 방식)
    /cam/<이름>.mjpg   새 사진이 오는 즉시 밀어 주는 영상 (옛 패널)
    /robot/<이름>.json 로봇 관절 q(도) · 위치 p(mm, 도) · 상태 · 그리퍼 · 공정 단계
    /health            살아 있는지 · 카메라 · 로봇마다 마지막 성공
    (옛 주소 /cam.jpg · /cam.mjpg · /robot.json 은 첫 번째 것)

지키는 것:
    - 원래 프로그램에 보내는 명령은 위 DO 표뿐이고 전부 그 PC 안(127.0.0.1)으로만 간다. 조그 · 티칭 · 속도 · 시험 작업 같은 것은 없다.
    - 누가 보고 있을 때만 가져온다 (마지막 요청 뒤 10초 지나면 멈춤) → 평소엔 PC에 일을 더 주지 않음.
    - 영상은 1초 --fps 장까지 (기본 15), 판정 사진은 1초 한 번 새 판정이 있나만 본다, 로봇 위치는 1초 --hz 번까지 (기본 5).
    - OpenCV가 있으면 사진을 폭 --width(기본 640)로 줄여 보낸다 (패널 PC가 가볍게).
    - --allow 에 적힌 PC(기본: 패널 192.168.3.146 + 서버 .179 + 이 PC)만 볼 수 있다. 방화벽도 같이 막을 것.
    - 이 중계가 죽거나 꺼져도 비전 · 로봇 · PLC는 아무 영향 없음 (라인 독립 원칙). 대신 패널의 긴급 정지가 그 로봇 팔에는 닿지 않는다.
파이썬 3.8 이상, 표준 라이브러리만 (OpenCV는 있으면 씀).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "v4.3 (12/23)"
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


def fetch_qr(base: str):
    """R1 관제: QR 을 읽은 화면 + 읽은 QR 의 네 꼭짓점(화면 비율 0~1). 사진과 테두리가 같은 장면이 되도록 앞뒤로 번호를 맞춰 본다."""
    for _ in range(3):
        c = get_json(base + "/api/state").get("cam") or {}
        n, box = c.get("n"), None
        hit = c.get("hit")
        if hit and c.get("zoom"):                    # 새 R1 관제: 원본(1920 폭)에서 QR 둘레만 잘라 준다 → 확대해도 또렷함
            box = qr_box(hit, c.get("wh") or [16, 9])
        q = f"/api/frame?n={n}" + ("&box=" + ",".join(f"{v:.4f}" for v in box) if box else "")
        body, _ = get(base + q)
        if not (body.startswith(SOI) or body.startswith(PNG)):
            raise ValueError("사진이 아님")
        if hit is None or (get_json(base + "/api/state").get("cam") or {}).get("n") == n:
            break
    info = {"hit": hit, "box": box, "code": c.get("code") if hit else None, "scan_s": c.get("scan_s") if hit else None, "ng": not hit and bool(c.get("scan_s")) and not c.get("code")}
    return time.time(), body, info


def qr_box(hit, wh) -> list:
    """QR 둘레를 자를 범위 (화면 비율). QR 이 칸 높이의 40%쯤 되게, 16:10 모양으로"""
    xs, ys = [p[0] for p in hit], [p[1] for p in hit]
    asp = (wh[0] or 16) / (wh[1] or 9)
    size = max((max(xs) - min(xs)) * asp, max(ys) - min(ys))             # QR 크기 (화면 높이 = 1)
    h = min(1.0, max(0.2, size / 0.4))
    w = min(1.0, h * 1.6 / asp)
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    x0, y0 = min(max(cx - w / 2, 0), 1 - w), min(max(cy - h / 2, 0), 1 - h)
    return [x0, y0, x0 + w, y0 + h]


class Source:
    """사진 출처 하나. 누가 보고 있을 때만 주기적으로 묻고, 새 사진일 때만 받아 들고 있는다."""

    def __init__(self, name: str, url: str, period: float, fn):
        self.name, self.url, self.period, self.fn = name, url, period, fn
        self.value, self.ok_at, self.err, self.seq, self.key = None, 0.0, "", 0, None
        self.info = None                                # 사진에 딸린 것 (QR 테두리 · 번호)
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

    def _put(self, img: bytes, key, info=None) -> None:
        img = shrink(img) if info is None else img       # QR 은 확대해서 보므로 줄이지 않는다
        with self.lock:
            self.value, self.ok_at, self.err, self.seq, self.key, self.info = img, time.time(), "", self.seq + 1, key, info

    def _once(self) -> None:
        key, got, *info = self.fn(self.url)
        if key == self.key:                      # 새 판정 없음: 그대로
            with self.lock:
                self.ok_at, self.err = time.time(), ""
            return
        self._put(got() if callable(got) else got, key, *info)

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


ROBOT_KEYS = ("q", "p", "op", "op_state", "ok", "do0", "do1", "err", "gripper_closed")
EXTRA_KEYS = ("grip", "phase", "phase_at", "slot", "inserted", "busy", "mode", "stop", "error", "in_keepout", "now")


def pen_state(d: dict, robot: dict) -> dict | None:
    """HMI 의 펜던트 창에 보일 것: 자동 · 속도 · 충돌 · 상자 수량. 세 프로그램이 주는 모양이 달라서 여기서 하나로 맞춘다"""
    if isinstance(d.get("halt"), dict):                   # R1 관제
        a, v = d.get("auto") or {}, d.get("speed") or {}
        op, m = robot.get("op"), a.get("recover_msg") or {}
        return {"auto": bool(a.get("want") or a.get("on")), "can": bool(a.get("can")), "op": op, "fault": op in (a.get("recover_ops") or ()), "halt": bool(d["halt"].get("on")),
                "speed": v.get("now"), "err": str(d.get("error") or a.get("idle_err") or "")[:160], "note": str(m.get("text") or "")[:120]}
    if "cycle_running" in d:                              # 비전 2 프로그램의 R2
        c, p, op = d.get("camera") or {}, d.get("plc") or {}, robot.get("op_state")
        return {"auto": bool(p.get("enabled")), "can": bool(robot.get("connected")), "op": op, "fault": op not in (5, 6, 7, None) and bool(robot.get("connected")), "halt": False,
                "speed": None, "cam": bool(c.get("connected")), "err": str(d.get("last_error") or "")[:160], "note": ""}
    if d.get("mode") in ("AUTO", "MANUAL"):               # R3 펜던트
        s, op = d.get("state") or {}, str(robot.get("op_state") or "")
        return {"auto": d["mode"] == "AUTO", "can": True, "op": op[:40], "fault": bool(op) and not op.startswith(("IDLE", "MOVING")), "halt": bool(d.get("stop")),
                "speed": round((d.get("speed") or 0) * 100), "err": str(d.get("error") or "")[:160], "note": str(d.get("busy") or "")[:80],
                "boxes": {k: (s.get("boxes") or {}).get(k) for k in BOX_MAX}, "job": bool(s.get("job"))}
    return None


def lid_state(d: dict, robot: dict) -> dict | None:
    """R2 카메라가 매거진에서 본 뚜껑 (비전 2 프로그램이 이미 찾아 둔 것을 자리만 옮겨 적는다. 여기서 다시 보지 않는다).
    자리 이름으로 센다: 네 귀퉁이 S1 뒤왼 · S2 뒤오 · S3 앞오 · S4 앞왼 = 4셀 뚜껑, 가운데 CENTER = 6셀 뚜껑.
    ok = 팔이 쉬는 자리에 있어 매거진이 다 보임. 일하는 동안에는 팔이 가려서 없는 것처럼 보일 수 있으므로 믿지 않는다"""
    lids = (d.get("vision") or {}).get("lids")
    if not isinstance(lids, list):
        return None
    p = robot.get("p") or []
    rest = not d.get("cycle_running") and len(p) >= 3 and p[2] > 350 and p[0] < 420
    st = [str(x.get("station") or "") for x in lids if isinstance(x, dict)]
    return {"ok": bool((d.get("camera") or {}).get("connected")) and rest, "seat": [int(any(s.startswith(k) for s in st)) for k in ("S1", "S2", "S3", "S4")], "six": int("CENTER" in st)}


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
        j = state.get("job")                              # R3 가 하다 만 일: 집은 채인지, 상자에 이미 놓았는지
        out["job"] = {"code": j.get("code"), "op": j.get("op"), "holding": bool(j.get("holding")),
                      "placed": not j.get("holding") and (j.get("op") or 0) >= 1 and j.get("code") != 201} if isinstance(j, dict) else None
    if isinstance(d.get("halt"), dict):                   # R1 관제: 비상정지 · 이어서 할 것 · 손으로 하던 것
        m, a, c = d.get("man") or {}, d.get("auto") or {}, d.get("cur")
        out["halt"], out["man_held"], out["left"], out["auto"] = bool(d["halt"].get("on")), bool(m.get("held")), bool(c), bool(a.get("on") or a.get("want"))
        out["why"] = ("로봇 충돌 상태 · R1 관제에서 [로봇 복구]" if robot.get("op") in (a.get("recover_ops") or ()) else
                      "손으로 집은 셀을 들고 있음 · R1 관제에서 [되돌리기]" if m.get("held") else
                      "손으로 놓은 셀이 하우징에 있음 · R1 관제에서 [하우징 비움]" if m.get("placed") else "")
    w = d.get("rework")
    if isinstance(w, dict):                               # R1 관제: 리워크로 돌아온 하우징의 빈 칸 (물을 것 · 채우는 칸 · 허브 추천)
        h2 = w.get("hint") if isinstance(w.get("hint"), dict) else {}
        out["rework"] = {**{k: w.get(k) for k in ("leave", "out", "back", "kind", "fill", "ask", "same")}, "cells": d.get("cells"),
                         "hint": {"slots": h2.get("slots"), "text": str(h2.get("text") or "")[:120]} if h2 else None}
    out["pen"] = pen_state(d, robot)
    if "cycle_running" in d:                              # 비전 2 프로그램의 R2
        g = robot.get("gripper_closed")
        out["grip"], out["busy"], out["phase"] = g, bool(d["cycle_running"]), str(d.get("stage_id") or "")
        out["robot"].update(ok=robot.get("connected"), do0=None if g is None else int(not g), do1=None if g is None else int(g))
        out["lids"] = lid_state(d, robot)
    return out


# ---------------------------------------------------------------- 긴급 정지 때만: 원래 프로그램의 자기 버튼을 대신 누른다 (v4)
R1_AT, R2_AT, R3_AT = "http://127.0.0.1:8785", "http://127.0.0.1:8510", "http://127.0.0.1:8780"
MOVING = 6                                                # Indy7 op_state: 이동 중


def post(url: str, body: dict, timeout: float = 4.0, headers=None) -> dict:
    """원래 프로그램에 POST. 거절(4xx)이면 그 프로그램이 준 까닭을 그대로 돌려준다."""
    rq = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with OPEN(rq, timeout=timeout) as r:
            d = json.loads(r.read(1024 * 1024) or b"{}")
            return d if isinstance(d, dict) else {"ok": True}
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read(65536) or b"{}")
        except ValueError:
            d = {}
        return {"ok": False, "code": e.code, "error": str(d.get("error") or d.get("detail") or f"HTTP {e.code}")}


BOX_MAX = {"good": 4, "final_ng": 4, "retry_ng": 4, "good_6p": 1}
# HMI 의 정지 · 속도 · 상자 · 리워크 · 카메라 버튼 → 그 로봇 펜던트의 자기 버튼 (주소, 보낼 것). 조그 · 티칭 · 시험 작업은 없다: 로봇을 눈으로 보며 그 자리에서 할 일
PEN = {
    "R1": {"auto-on": ("/api/auto", {"on": True}), "auto-off": ("/api/auto", {"on": False}), "resume": ("/api/resume", {}), "recover": ("/api/recover", {}), "unhalt": ("/api/unhalt", {}), "halt": ("/api/stop", {}), "fresh": ("/api/fresh", {}),
           "forget": ("/api/rework", {"forget": True}), "v1": ("/api/v1/recover", {})},
    "R2": {"halt": ("/api/r2/robot/stop", {}), "pass": ("/api/r2/plc/pass_current", {"result_code": 2}), "resume": ("/api/r2/cycle/resume", {}), "recover": ("/api/r2/robot/recover", {}), "camera": ("/api/r2/camera/reset", {})},
    "R3": {"auto-on": ("/api/auto", {"on": True}), "recover": ("/api/reset", {}), "halt": ("/api/stop", {})},
}
PEN_CALM = {"forget", "v1", "camera", "halt", "auto-off"}       # 긴급 정지로 세워 둔 동안에도 되는 것 (로봇이 움직이지 않는 것만)


def pen_call(r: str, act: str) -> tuple | None:
    """(주소, 보낼 것). 없는 버튼 · 범위 밖이면 None"""
    if act in PEN.get(r, ()):
        return PEN[r][act]
    k, _, v = act.rpartition("-")
    if not v.isdigit():
        return None
    n = int(v)
    if k == "speed" and r in ("R1", "R3") and 10 <= n <= 100:
        return ("/api/speed", {"pct": n} if r == "R1" else {"value": n / 100})
    if k == "leave" and r == "R1" and 0 <= n <= 4:
        return ("/api/rework", {"leave": n})
    if k.startswith("count-") and r == "R3" and n <= BOX_MAX.get(k[6:], -1):
        return ("/api/counts", {"key": k[6:], "value": n})
    return None


class Hands:
    """로봇마다 할 수 있는 일. 'stop' 말고는 이 중계가 세운 로봇에만 (held)."""

    def __init__(self, robots: dict):
        self.robots, self.held, self.lock = robots, {}, {r: threading.Lock() for r in ("R1", "R2", "R3")}

    def do(self, r: str, act: str) -> dict:
        if act.startswith("pen-") and r in self.robots:       # HMI 펜던트 창
            c = pen_call(r, act[4:])
            if c is None:
                return {"ok": False, "msg": "없는 일"}
            if r in self.held and act[4:] not in PEN_CALM and not act.startswith(("pen-speed-", "pen-leave-", "pen-count-")):
                return {"ok": False, "msg": "긴급 정지 중 · '이어서 돌리기' 로 풀기"}
            with self.lock[r]:
                return self._run(lambda: self.pen(r, *c))
        if r == "R1" and act.startswith("fill-") and r in self.robots:       # 리워크: R1 관제가 물은 것에 사람이 고른 답. 묻고 있지 않으면 R1 관제가 거절한다
            if r in self.held:
                return {"ok": False, "msg": "긴급 정지 중"}
            with self.lock[r]:
                return self._run(lambda: self.r1_fill(act[5:]))
        fn = getattr(self, f"{r.lower()}_{act}", None) if (r, act) in DO else None
        if fn is None or r not in self.robots:
            return {"ok": False, "msg": "없는 일"}
        if r == "R1" and act != "stop" and r not in self.held:       # 중계를 다시 켰어도 R1 관제가 비상정지 중이면 이어 준다
            try:
                if (get_json(R1_AT + "/api/state").get("halt") or {}).get("on"):
                    self.held["R1"] = {"auto": True}
            except Exception:  # noqa: BLE001
                pass
        if act.startswith("manual"):                      # HMI 시험 창: 세워 둔 로봇이 아니라, R2 라인이 서 있고 로봇이 쉬는 때만 (비전 2 프로그램이 읽은 PLC 값으로 여기서도 확인)
            if r in self.held:
                return {"ok": False, "msg": "긴급 정지 중"}
            with self.lock[r]:
                return self._run(fn)
        if act != "stop" and r != "R3" and r not in self.held:
            return {"ok": False, "msg": "이 중계가 세운 로봇이 아님 · 로봇 화면에서"}
        if act == "stop":                                 # 정지는 앞 일이 끝나기를 기다리지 않는다
            return self._run(fn)
        with self.lock[r]:
            return self._run(fn)

    @staticmethod
    def _run(fn) -> dict:
        try:
            msg = fn()
            return {"ok": not msg, "msg": msg or ""}
        except urllib.error.URLError:
            return {"ok": False, "msg": "로봇 프로그램이 꺼져 있음"}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"{type(e).__name__}: {e}"[:120]}

    @staticmethod
    def pen(r: str, path: str, body: dict) -> str:
        """받은 답의 까닭을 그대로 화면에 준다 (펜던트에서 눌렀을 때와 같은 말)"""
        if path == "/api/unhalt":                         # 하던 동작이 정리될 때까지 거절한다 → 6초까지 되풀이
            return Hands._r1_unhalt_()
        d = post({"R1": R1_AT, "R2": R2_AT, "R3": R3_AT}[r] + path, body, {"/api/v1/recover": 16.0, "/api/r2/plc/pass_current": 28.0}.get(path, 9.0), headers={"X-R1": "1"} if r == "R1" else None)
        if path == "/api/fresh" and d.get("code") == 404:
            return "R1 프로그램이 옛 판이라 '새로 시작' 이 없음 · R1 PC 에서 새 판을 받아 다시 켜기"
        return "" if d.get("ok") or d.get("started") or ("error" not in d and "code" not in d) else str(d.get("error") or "거절")

    # ---- R1: R1 관제(r1_console.py)의 [비상정지] [비상정지 해제] [재개] [자동 운전 시작]
    @staticmethod
    def _r1(path: str, body=None) -> str:
        d = post(R1_AT + path, body or {}, headers={"X-R1": "1"})
        return "" if d.get("ok") else str(d.get("error") or "거절")

    def r1_stop(self) -> str:
        s = self.robots["R1"]
        if "R1" not in self.held:                         # 자동 운전 중이었는지: 정지하면 꺼지므로 방금 읽어 둔 값을 기억한다 (정지를 늦추지 않게 여기서 새로 묻지 않는다)
            fresh = s.value is not None and time.time() - s.ok_at < 5.0
            self.held["R1"] = {"auto": bool(s.value.get("auto", True)) if fresh else True}
        return self._r1("/api/stop")

    def _r1_unhalt(self) -> str:
        return self._r1_unhalt_()

    @staticmethod
    def _r1_unhalt_() -> str:
        end, why = time.time() + 6.0, ""
        while time.time() < end:                          # 하던 동작이 정리될 때까지 거절한다
            why = Hands._r1("/api/unhalt")
            if not why:
                return ""
            time.sleep(0.2)
        return why

    def r1_resume(self) -> str:
        """에러로 멈춘 것: 비상정지 해제 → 재개 (홈으로 갔다가 멈춘 자리부터)"""
        why = self._r1_unhalt() or self._r1("/api/resume")
        if not why:
            self.held.pop("R1", None)
        return why

    def r1_auto(self) -> str:
        """하던 일이 없던 것: 비상정지 해제, 전에 자동 운전 중이었으면 자동 운전 다시 (재개를 누르면 지난 하우징의 칸 번호로 이어 갈 수 있다)"""
        why = self._r1_unhalt() or (self._r1("/api/auto", {"on": True}) if self.held.get("R1", {}).get("auto") else "")
        if not why:
            self.held.pop("R1", None)
        return why

    def r1_fill(self, spec: str) -> str:
        """R1 관제 화면의 '와 있는 하우징이 무엇인지 고르기' 와 같은 버튼. 칸 번호 1 ~ 4 (A ~ D)"""
        if spec in ("new", "same"):
            return self._r1("/api/rework", {"fill": spec})
        if spec not in ("1", "2", "3", "4"):               # 리워크는 셀 하나 빠진 팩만
            return "칸이 잘못됨"
        return self._r1("/api/rework", {"fill": int(spec)})

    def r1_fresh(self) -> str:
        """하던 하우징을 잊는다 (다음 하우징은 첫 칸부터). 옛 R1 관제에는 이 버튼이 없다"""
        d = post(R1_AT + "/api/fresh", {}, headers={"X-R1": "1"})
        if d.get("ok"):
            return ""
        if d.get("code") != 404:
            return str(d.get("error") or "거절")
        s = get_json(R1_AT + "/api/state")
        rw = s.get("rework") or {}
        if not s.get("cur") and not rw.get("fill") and not rw.get("out") and not rw.get("back") and not (s.get("signals") or {}).get("M404"):
            return ""                                     # 하던 일이 없으면 지울 것도 없다
        return "R1 관제가 옛 판 · 하던 하우징을 이어서 넣습니다. R1 프로그램을 새로 받아 다시 켜기"

    # ---- R2: 비전 2 프로그램(vision-v2 station/app.py)의 [로봇 정지] [이어서 재개] [홈] [알람 해제] [그리퍼]
    @staticmethod
    def _r2(path: str, body=None, timeout: float = 10.0) -> str:
        d = post(R2_AT + "/api/r2" + path, body or {}, timeout)
        return "" if d.get("ok") or d.get("started") or ("error" not in d and "code" not in d) else str(d.get("error") or "거절")

    @staticmethod
    def _r2_state() -> tuple:
        d = get_json(R2_AT + "/api/r2/status")
        return bool(d.get("cycle_running")), (d.get("robot") or {}).get("op_state")

    def r2_stop(self) -> str:
        """정지 신호와 이동 명령이 엇갈리면 그 이동은 끝까지 간다 (비전 2 프로그램은 이동을 보낸 뒤에야 정지를 본다) → 설 때까지 되풀이"""
        self.held.setdefault("R2", {})
        why, still = self._r2("/robot/stop", timeout=4.0), 0
        end = time.time() + 6.0
        while time.time() < end:
            time.sleep(0.2)
            try:
                run, op = self._r2_state()
            except Exception:  # noqa: BLE001
                continue
            if not run and op != MOVING:
                still += 1                                # 두 번 이어서 서 있어야 (정지 바로 뒤에 START 를 보고 새로 시작하는 수가 있다)
                if still >= 2:
                    return ""
                continue
            still, why = 0, self._r2("/robot/stop", timeout=4.0)
        return why or "정지를 보냈는데 아직 움직임"

    def r2_resume(self) -> str:
        """뚜껑을 물고 있으면 그대로 덮고, 아니면 처음부터 집어서 덮는다 (비전 2 프로그램이 그리퍼를 보고 정한다)"""
        why = self._r2("/cycle/resume")
        if not why:
            self.held.pop("R2", None)
        return why

    def r2_home(self) -> str:
        t0 = time.time()
        why = self._r2("/robot/home", timeout=6.0)        # 앱이 5초만 기다려 주므로, 늦으면 도착을 상태로 본다
        if why and time.time() - t0 < 4.0:
            return why                                    # 바로 거절
        end = time.time() + 20.0
        while time.time() < end:
            time.sleep(0.3)
            run, op = self._r2_state()
            if op == 5:
                self.held.pop("R2", None)
                return ""
        return why or "홈에 못 감"

    def r2_fresh(self) -> str:
        return self._r2("/plc/clear_error")

    def r2_auto(self) -> str:
        self.held.pop("R2", None)                         # 하던 일이 없었다: 다음 START 를 그대로 받는다
        return ""

    def r2_open(self) -> str:
        return self._r2("/robot/gripper", {"close": False})

    @staticmethod
    def _r2_idle() -> str:
        d = get_json(R2_AT + "/api/r2/status")
        plc = d.get("plc") or {}
        if not plc.get("connected"):
            return "비전 2 프로그램이 PLC에 안 붙어 있음"
        if (plc.get("state") or {}).get("M101") != 0:
            return "라인이 서 있어야 눌림"
        return "로봇이 일하는 중" if d.get("cycle_running") or (d.get("robot") or {}).get("op_state") == MOVING else ""

    def r2_manual_open(self) -> str:
        return self._r2_idle() or self._r2("/robot/gripper", {"close": False})

    def r2_manual_close(self) -> str:
        return self._r2_idle() or self._r2("/robot/gripper", {"close": True})

    def r2_manual_home(self) -> str:
        return self._r2_idle() or self.r2_home()

    # ---- R3: 정지 · 재개는 PLC(M300 · M279)로 한다. 여기서는 하다 만 일을 지우는 것만 (정지 중에만)
    def r3_fresh(self) -> str:
        s = get_json(R3_AT + "/api/state")
        if (s.get("signals") or {}).get("M300") in (0, False):
            return "정지 중이 아님"
        d = post(R3_AT + "/api/cancel_job", {})
        return "" if d.get("ok") else str(d.get("error") or "거절")


DO = {("R1", "stop"), ("R1", "resume"), ("R1", "auto"), ("R1", "fresh"),
      ("R2", "stop"), ("R2", "resume"), ("R2", "home"), ("R2", "fresh"), ("R2", "auto"), ("R2", "open"), ("R3", "fresh"),
      ("R2", "manual_open"), ("R2", "manual_close"), ("R2", "manual_home")}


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
    for kind, fn, period in (("verdict1:", fetch_verdict1, 1.0), ("verdict2:", fetch_verdict2, 1.5), ("qr:", fetch_qr, 1.0 / max(0.5, min(fps, 5.0)))):
        if spec.startswith(kind):
            return Source(name, spec[len(kind):].rstrip("/"), period, fn)
    if spec.rstrip("/").endswith(("stream", "mjpg")):
        return StreamSource(name, spec, 1.0 / max(0.5, fps), None)
    return Source(name, spec, 1.0 / max(0.5, min(fps, 5.0)), fetch_frame)


# --auto: 이 PC에 켜져 있는 프로그램의 포트로 자리를 정한다 (어느 PC에 줘도 같은 bat 하나)
AUTO = (("V1_QR", (8500, 8785), ["V1=verdict1:http://127.0.0.1:8500", "QR=qr:http://127.0.0.1:8785"], ["R1=http://127.0.0.1:8785/api/state"]),
        ("V2_R2", (8510,), ["R2=http://127.0.0.1:8510/api/r2/stream", "V2=verdict2:http://127.0.0.1:8510"], ["R2=http://127.0.0.1:8510/api/r2/status"]),
        ("R3", (8780,), [], ["R3=http://127.0.0.1:8780/api/state"]))
AUTO_WHAT = {8500: "비전 1", 8785: "R1 관제(QR 카메라)", 8510: "비전 2 · R2", 8780: "R3 대시보드"}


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
    url = spec.split(":", 1)[1] if spec.startswith(("verdict1:", "verdict2:", "qr:")) else spec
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


def calm_console() -> None:
    """검은 창을 마우스로 누르면 윈도우가 '선택' 상태로 바꾸고, 그동안 글을 찍는 줄이 멈춘다. 그 기능(빠른 편집)을 끈다"""
    if sys.platform != "win32":
        return
    import ctypes
    k, mode = ctypes.windll.kernel32, ctypes.c_ulong()
    k.GetStdHandle.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k.GetStdHandle(-10))
    if k.GetConsoleMode(h, ctypes.byref(mode)):
        k.SetConsoleMode(h, (mode.value & ~0x0040) | 0x0080)


def main() -> None:
    calm_console()
    ap = argparse.ArgumentParser(description="스테이션 → 패널 중계 (카메라 여러 대 · 로봇 위치 · 긴급 정지)")
    ap.add_argument("--name", default="", help="이 PC 이름 (예: V1_QR · V2_R2 · R3)")
    ap.add_argument("--auto", action="store_true", help="켜져 있는 비전 · 로봇 프로그램을 보고 이름 · 카메라 · 로봇을 스스로 정함")
    ap.add_argument("--cam", action="append", help="카메라 이름=출처 (여러 번). 이름: V1 · QR · V2 · R2")
    ap.add_argument("--robot", action="append", help="로봇 이름=watch 화면의 /api/state 주소 (R1 · R2 · R3)")
    ap.add_argument("--state", help="(옛 방식) 로봇 /api/state 주소, 이름은 --name")
    ap.add_argument("--port", type=int, default=8590)
    ap.add_argument("--host", default="0.0.0.0", help="기본 0.0.0.0 (라인 망). --allow 로 받을 PC를 정한다")
    ap.add_argument("--allow", default="192.168.3.146,192.168.3.179", help="받을 PC IP, 쉼표로 여러 개 (이 PC는 늘 허용)")
    ap.add_argument("--ctl", default="192.168.3.179", help="로봇 정지 · 이어서를 보낼 수 있는 PC IP (패널 서버만)")
    ap.add_argument("--no-ctl", action="store_true", help="로봇에 아무 명령도 전하지 않음 (보기만)")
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
    hands = Hands({} if a.no_ctl else robots)
    ctl = {x.strip() for x in a.ctl.split(",") if x.strip()} | {"127.0.0.1", "::1"}
    boot = time.time()

    def ago(s) -> dict:
        d = {"ok_ago_s": round(time.time() - s.ok_at, 1) if s.ok_at else None, "err": s.err}
        if getattr(s, "ask_ms", 0):
            d["ask_ms"] = round(s.ask_ms)
        return d

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str, key: str = "", info=None):
            self.send_response(code)
            if key:
                self.send_header("X-Shot-Key", key)
            if info:
                self.send_header("X-Shot-Info", json.dumps(info))
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _deny(self):
            self._send(405, b"read only", "text/plain")

        do_PUT = do_DELETE = do_PATCH = _deny

        def do_POST(self):
            """로봇 정지 · 이어서. 패널 서버만, 표에 있는 일만"""
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            if n:
                self.rfile.read(n)
            if self.client_address[0] not in ctl or self.headers.get("X-Panel") != "1":
                return self._send(403, b'{"ok": false, "msg": "forbidden"}', "application/json")
            p = self.path.split("?")[0].strip("/").split("/")
            if len(p) != 3 or p[0] != "do":
                return self._send(404, b'{"ok": false, "msg": "not found"}', "application/json")
            t0 = time.time()
            d = hands.do(p[1].upper(), p[2])
            took = time.time() - t0
            self._send(200, json.dumps(d).encode(), "application/json")          # 답을 먼저: 창에 글을 찍다가 멈춰도 서버는 결과를 안다
            print(f"{time.strftime('%H:%M:%S')}  {p[1].upper()} {p[2]}: {'됨' if d['ok'] else d['msg']} ({took:.1f}초, {self.client_address[0]})")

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
                    return self._send(200, got[0], "image/png" if got[0].startswith(PNG) else "image/jpeg", got[1], cam.info)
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
                     "cams": {n: ago(s) for n, s in cams.items()}, "robots": {n: ago(s) for n, s in robots.items()},
                     "do": sorted({r for r, _ in DO if r in hands.robots}), "held": sorted(hands.held)}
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
    if hands.robots:
        print(f"  긴급 정지: {', '.join(sorted(hands.robots))} 을(를) 패널 서버({', '.join(sorted(ctl - {'127.0.0.1', '::1'}))})가 세울 수 있음")
    print("  끄기: Ctrl+C 또는 창 닫기 (꺼도 라인에는 영향 없음)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
