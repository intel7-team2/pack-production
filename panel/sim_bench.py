"""시험대: 진짜 서버 + 진짜 긴빠이모듈 + 실제 래더 5개(sim_ladder)를 이 PC 안에서 실시간으로 붙인다. 실물에는 붙지 않는다.

    py -3.12 -m panel.sim_bench            http://127.0.0.1:18790/#p=01
로봇 프로그램 셋은 주소 · 답 모양만 실제와 같은 대역이다 (R1 관제 8785 · 비전 2 8510 · R3 대시보드 8780. 이 PC에 진짜가 켜져 있으면 시작하지 않는다).
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge.devices import Device
from bridge.mc_proto import McServer

from . import line_ctl
from .server import Http, Panel
from .sim_ladder import KEY, Line

ROOT = Path(__file__).resolve().parents[1]
RELAY = os.environ.get("RELAY") or str(ROOT / "tools" / "station_share" / "station_share.py")
PORTS = {"R1": 8785, "V2": 8510, "R3": 8780, "V1": 8500}


class Mem:
    """MC 서버가 보는 메모리 = 시뮬레이터 래더의 메모리"""

    def __init__(self, m: dict, lock):
        self.m, self.lock = m, lock
        self.writes: list = []
        self.lag = 0.0                                 # 실제 PLC 는 읽기 한 번에 15 ~ 20 ms

    def read(self, device: Device, count: int, bit_units: bool) -> list[int]:
        if self.lag:
            time.sleep(self.lag)
        with self.lock:
            if bit_units or not device.is_bit:
                return [int(self.m.get(str(device.offset(i)), 0)) & 0xFFFF for i in range(count)]
            return [sum(1 << b for b in range(16) if self.m.get(str(device.offset(w * 16 + b)), 0)) for w in range(count)]

    def write(self, device: Device, values: list[int], bit_units: bool) -> None:
        with self.lock:
            for i, v in enumerate(values):
                self.m[str(device.offset(i))] = int(v)
                self.writes.append((time.time(), str(device.offset(i)), int(v)))


class Bench:
    def __init__(self, base: int = 16510, relay_port: int = 18720, seed: int = 3, pic=None, wants=("ok", "ok", "vis", "ok", "volt", "miss"), gap_s: float = 16.0, r1_old: bool = False, tidy: bool = False, off: int = 0):
        k = int(os.environ.get("BENCH", 0))           # BENCH=1 ~ 6 · 9: 포트를 모두 옮겨서 다른 시험대와 같이 돌린다 (7 · 8 은 18790 과 겹침)
        base, relay_port, off = base + 10 * k, relay_port + 10 * k, off or 1000 * k
        self.off = off                                # 로봇 프로그램 대역의 포트를 옮긴 만큼
        for n, p in PORTS.items():
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", p + off)) == 0:
                    raise SystemExit(f"{p} 포트에 이미 프로그램이 켜져 있음 ({n}) — 시험대를 켜지 않습니다")
        self.L, self.lock = Line(seed), threading.RLock()
        self.L.r1_time, self.L.r2_time, self.L.r3_time = 25, 12, 12
        self.L.r1_home = 25
        self.base, self.relay_port, self.pic, self.wants, self.gap_s, self.r1_old = base, relay_port, pic, wants, gap_s, r1_old
        self.mem = {p: Mem(self.L.m[k], self.lock) for p, k in KEY.items()}
        self.srv = [McServer("127.0.0.1", base + i, self.mem[p]) for i, p in enumerate(("r1", "v1", "r2", "vt", "main"))]
        self.stop_ev, self.tidy = threading.Event(), tidy      # tidy: 선반이 차면 사람이 바로 비우는 것으로
        self.auto, self.n, self.next_at = True, 0, 0
        self.qr_n, self.verdict = 0, {"V1": 0, "V2": 0}
        self.pen = {"R1": 40, "R3": 30, "leave": 0, "out": 0, "auto3": True}      # 펜던트가 기억하는 것: 속도 · 한 칸 비우기 · R3 자동
        self.crash: dict = {}                         # 충돌 상태인 로봇 (시험용 :18791/crash/R1)
        self.pen_posts: list = []
        self.hands: list = []                         # 로봇이 받은 명령 (이름, 시각)
        self.boxes = {101: 0, 102: 0, 103: 0}
        self.sorted_n = 0
        self.L.m["150"].update(D208=16, D209=16)
        self.L.m["130"].update(D159=20, D158=0)        # 실제 라인처럼: 래더가 20 을 넣고 아무도 줄이지 않는다
        self.L.m["110"].update(D166=1)
        self.web = []
        self.lidbox, self.lid6 = [1, 1, 1, 1], 1       # 매거진: 뒤왼 · 뒤오 · 앞오 · 앞왼 (4셀 뚜껑) · 가운데 (6셀 뚜껑). R2 카메라가 본 것으로 나간다
        self.lid_t = 0.0
        self.pins: dict = {}                          # 시험용: 스캔마다 이 값으로 붙잡아 둔다 {(래더, 번지): 값}

    # ---- 라인 ----
    def _scan(self) -> None:
        L, t = self.L, time.time()
        was = {}
        while not self.stop_ev.is_set():
            with self.lock:
                if self.auto and L.m["150"].get("M101") and time.time() >= self.next_at and not any(p.zone == "150" for p in L.packs) and len(L.packs) < 4:
                    L.add(f"P{self.n}", self.wants[self.n % len(self.wants)])
                    self.n += 1
                    self.next_at = time.time() + self.gap_s
                L.scan()
                for (k, d), v in self.pins.items():
                    L.m[k][d] = v
                if self.tidy and all(L.shelf.values()):
                    L.shelf.update({1: None, 2: None, 3: None})
                r1, m = L.r1, L.m["150"]
                if was.get("slot") not in (None, r1["slot"]) and r1["slot"] > 1:
                    k = "D208" if r1["slot"] in (2, 4) else "D209"
                    m[k] = max(0, m[k] - 1) or 16
                    self.qr_n += 1
                was["slot"] = r1["slot"]
                m = L.m["130"]
                if L.r2["grip"] and not was.get("grip"):
                    if L.m["150"].get("M613"):
                        self.lid6 = 0
                    elif 1 in self.lidbox:
                        self.lidbox[self.lidbox.index(1)] = 0
                    self.lid_t = time.time()
                if not (self.lid6 if L.m["150"].get("M613") else sum(self.lidbox)) and time.time() - self.lid_t > 9 and not L.r2["busy"]:      # 사람이 채움
                    self.lidbox, self.lid6 = [1, 1, 1, 1], 1
                was["grip"] = L.r2["grip"]
                m = L.m["110"]
                m["D157"] = 1 if L.r3["busy"] else 0
                if len(L.sorted) > self.sorted_n:
                    self.sorted_n = len(L.sorted)
                    c = L.sorted[-1][2]
                    self.boxes[c] = self.boxes.get(c, 0) % 4 + 1
                    m.update(D160=self.boxes[101], D161=self.boxes[102])
                for plc, perm, devs in (("150", "M203", ("M222", "M223", "M227", "M228")), ("110", "M266", ("M274", "M275", "M284")), ("130", "M244", ("M255",))):      # 로봇 프로그램이 읽는 HMI 버튼: 권한이 있으면 하고 끈다
                    for d in devs:
                        if L.m[plc].get(d) and L.m[plc].get(perm) and not L.m["110"].get("M300"):
                            L.m[plc][d] = 0
                            if d == "M255" and L.m[plc].get("M424"):      # 비전 2 프로그램: 에러만 지운다
                                L.m[plc].update(M424=0, D420=0)
                                L.r2["err"] = False
                            self.hands.append((plc, d, time.time(), {}))
                for k, plc, dev in (("V1", "140", "M461"), ("V2", "130", "M463")):
                    if L.m[plc].get(dev) and not was.get(k):
                        self.verdict[k] += 1
                    was[k] = L.m[plc].get(dev)
            t += 0.1
            time.sleep(max(0.001, t - time.time()))
            if time.time() - t > 2:
                t = time.time()

    # ---- 로봇 프로그램 셋 (대역) ----
    def _robot_xyz(self, busy: bool, i: int):
        a = time.time() * (1.0 if busy else 0) + i
        return [round(x, 2) for x in (350 + 60 * math.sin(a), -180 + 80 * math.cos(a), 400 + 40 * math.sin(2 * a), 180, 0, 180)]

    def r1_state(self) -> dict:
        s = self.L.r1
        qx, qy = 0.44, 0.47
        read = s["busy"] and s["left"] < 14
        return {"robot": {"q": [round(10 * math.sin(time.time() + i), 1) if s["busy"] else 5.0 for i in range(6)], "p": self._robot_xyz(s["busy"], 0), "op": 8 if self.crash.get("R1") else 6 if s["busy"] else 5},
                "grip": s["busy"], "phase": ("scan" if s["left"] >= 14 else "place") if s["busy"] else "", "phase_at": 0, "slot": s["slot"], "inserted": s["slot"] - 1, "error": "화면 비상정지" if s["err"] else "",
                "now": time.time(), "halt": {"on": s["halt"], "text": ""}, "man": {"held": None, "placed": []},
                "auto": {"on": s["auto"], "want": s["auto"], "can": True, "recover_ops": [2, 8, 15]}, "speed": {"now": self.pen["R1"], "min": 10, "max": 100}, "cur": {"slot": s["slot"], "stage": "held"} if s["busy"] or s["err"] else None,
                "rework": {"leave": self.pen["leave"], "out": self.pen["out"], "back": self.L.rw["back"], "kind": self.L.rw["kind"], "fill": [self.L.rw["fill"]] if self.L.rw["fill"] else [1, 2, 3, 4] if s["err"] and not self.L.rw["ask"] else [], "ask": self.L.rw["ask"], "same": False, "hint": {"slots": [self.L.rw["hint"]], "text": "시험대"} if self.L.rw["hint"] and self.L.rw["back"] else None}, "cells": 4, "signals": {"M404": bool(s["err"])},
                "cam": {"n": self.qr_n * 2 + int(read), "reading": s["busy"] and not read, "code": f"R0016-{1000 + self.qr_n:06d}" if read else None, "scan_s": 0.42 if read else None, "spin": 0,
                        "hit": [[qx, qy], [qx + 0.045, qy + 0.006], [qx + 0.042, qy + 0.086], [qx - 0.003, qy + 0.08]] if read else None,
                        **({} if self.r1_old else {"zoom": True, "wh": [1920, 1080]})}}

    def r1_post(self, path: str, body: dict):
        L, s, m = self.L, self.L.r1, self.L.m["150"]
        no = lambda e, c=409: (c, {"ok": False, "error": e})
        with self.lock:
            self.pen_posts.append(("R1", path, body))
            if path == "/api/stop":
                s["halt"], s["auto"] = True, False
            elif path == "/api/speed":
                self.pen["R1"] = body["pct"]
            elif path == "/api/recover":
                self.crash["R1"] = False
            elif path == "/api/v1/recover":
                pass
            elif path == "/api/rework" and ("leave" in body or body.get("forget")):
                self.pen.update({"leave": body["leave"]} if "leave" in body else {"out": 0})
            elif path == "/api/unhalt":
                if s["busy"]:
                    return no("하던 작업이 아직 정리되는 중입니다")
                s["halt"] = False
            elif s["halt"] and path != "/api/fresh":
                return no("비상정지 중입니다. [비상정지 해제]를 먼저 누르세요")
            elif path == "/api/resume":
                if self.crash.get("R1"):
                    return no("로봇이 아직 충돌·위반 상태입니다. [로봇 복구]를 먼저 누르세요")
                s["auto"], s["err"] = True, False
                m.update(M404=0, D400=0)
            elif path == "/api/auto":
                s["auto"] = bool(body.get("on"))
            elif path == "/api/rework":
                w = self.L.rw
                if not w["ask"]:
                    return no("지금은 고를 하우징이 없습니다")
                w.update(ask="", fill=0 if body.get("fill") == "new" else int(body["fill"]), back=body.get("fill") != "new")
                s["auto"], s["err"] = True, False
                m.update(M404=0, D400=0)
            elif path == "/api/fresh" and not self.r1_old:
                s.update(slot=1, err=False, pack=None, home=0)
                m.update(M404=0, D400=0)
            else:
                return 404, {}
        return 200, {"ok": True}

    def r2_status(self) -> dict:
        s = self.L.r2
        return {"plc": {"enabled": True, "connected": True, "state": {k: self.L.m["130"].get(k, 0) for k in ("M101", "M421", "M424")}}, "cycle_running": s["busy"] or bool(s["done"]), "stage_id": "PICK_MOVE" if s["busy"] else "IDLE", "camera": {"connected": True},
                "vision": {"lids": [{"station": n, "lid_type": "4cell"} for n, on in zip(("S1_BL", "S2_BR", "S3_FR", "S4_FL"), self.lidbox) if on] + ([{"station": "CENTER", "lid_type": "6cell"}] if self.lid6 else [])},
                "robot": {"connected": True, "op_state": 8 if self.crash.get("R2") else 6 if s["busy"] or time.time() < getattr(self, "homing", 0) else 5, "q": [round(12 * math.sin(time.time() + i), 1) if s["busy"] else 3.0 for i in range(6)],
                          "p": self._robot_xyz(s["busy"], 2), "gripper_closed": s["grip"]}}

    def r2_post(self, path: str, body: dict):
        s, m = self.L.r2, self.L.m["130"]
        with self.lock:
            self.pen_posts.append(("R2", path, body))
            if path == "/robot/recover":
                self.crash["R2"] = False
            elif path == "/plc/pass_current":
                if s["busy"]:
                    return 409, {"detail": "사이클 실행 중에는 강제 통과할 수 없습니다."}
                m.update(M424=0, D420=0, M422=0, D421=2, M423=1, M518=0)      # 비전 2 프로그램도 M141 로 알람을 지운다
                s.update(err=False, done=1, home=True)
            elif path == "/camera/reset":
                pass
            elif path == "/robot/stop":
                if s["busy"]:
                    s["abort"] = True
            elif path == "/cycle/resume":
                if s["busy"]:
                    return 409, {"detail": "이미 R2 사이클이 실행 중입니다."}
                self.L.r2_start(True)
            elif path == "/robot/home":
                s.update(home=True, err=False)
                self.homing = time.time() + 1.5
            elif path == "/plc/clear_error":
                m.update(M424=0, D420=0)
                s["err"] = False
            elif path == "/robot/gripper":
                s["grip"] = bool(body.get("close"))
                m["D253"] = int(s["grip"])
            else:
                return 404, {"detail": "Not Found"}
        return 200, {"ok": True}

    def r3_state(self) -> dict:
        s, j, c = self.L.r3, self.L.r3["job"], self.crash.get("R3")
        return {"robot": {"q": [round(9 * math.sin(time.time() + i), 1) if s["busy"] else 4.0 for i in range(6)], "p": self._robot_xyz(s["busy"], 1), "op_state": "COLLISION (8)" if c else "MOVING (6)" if s["busy"] else "IDLE (5)", "ok": not c},
                "mode": "AUTO" if self.pen["auto3"] else "MANUAL", "stop": bool(self.pen.get("stop3")), "speed": self.pen["R3"] / 100, "error": "", "busy": "", "now": time.time(), "signals": {"M300": bool(self.L.m["110"].get("M300"))},
                "state": {"job": j and {**j, "code": j["code"]}, "boxes": {"good": self.boxes.get(101, 0), "final_ng": self.boxes.get(102, 0), "retry_ng": len(self.L.rng), "good_6p": self.boxes.get(111, 0)}}}

    def r3_post(self, path: str, body: dict):
        self.pen_posts.append(("R3", path, body))
        with self.lock:
            if path == "/api/cancel_job":
                self.L.r3.update(job=None)
            elif path == "/api/stop":
                self.pen["stop3"] = True
                s, m = self.L.r3, self.L.m["110"]
                if s["busy"]:
                    s.update(busy=False, err=True)
                    m.update(M442=0, M444=1, D440=10)
                self.pen["auto3"] = False
            elif path == "/api/speed":
                self.pen["R3"] = round(body["value"] * 100)
            elif path == "/api/auto":
                if body["on"] and self.pen.get("stop3"):
                    return 400, {"ok": False, "error": "STOP 상태 - 리셋을 먼저 누르세요"}
                self.pen["auto3"] = bool(body["on"])
                if body["on"]:
                    self.L.r3["err"] = False
                    self.L.m["110"].update(M444=0, D440=0)
            elif path == "/api/reset":
                self.crash["R3"] = self.pen["stop3"] = False
            elif path == "/api/counts":
                k = {"good": 101, "final_ng": 102, "good_6p": 111}.get(body["key"])
                if k:
                    self.boxes[k] = body["value"]
                    self.L.m["110"].update(D160=self.boxes[101], D161=self.boxes[102])
            else:
                return 404, {}
        return 200, {"ok": True}

    def _web(self, port: int, get, post) -> None:
        bench = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def out(self, code, body, ct="application/json"):
                b = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ct)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                x = get(self)
                if x is not None:
                    self.out(*x)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                bench.hands.append((port, self.path, time.time(), dict(self.headers)))
                self.out(*post(self.path, body))
        s = ThreadingHTTPServer(("127.0.0.1", port + self.off), H)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.web.append(s)

    def _photo(self, tag: str, box=None) -> bytes:
        return self.pic(tag, box) if self.pic else b"\xff\xd8" + tag.encode() + b"\xff\xd9"

    def start(self) -> "Bench":
        def r1(h):
            p = h.path.split("?")[0]
            if p == "/api/state":
                with self.lock:
                    return 200, self.r1_state()
            if p == "/api/frame":
                b = re.search(r"box=([\d.,]+)", h.path)
                return 200, self._photo(f"QR-{self.qr_n}", None if self.r1_old or not b else [float(x) for x in b[1].split(",")]), "image/jpeg"
            return 404, {}

        def v1(h):
            if h.path.startswith("/api/bridge/history"):
                n = self.verdict["V1"]
                return 200, {"items": [{"time": f"2026-12-22T10:00:{n:03d}", "photo": True}] if n else []}
            return (200, self._photo(f"V1-{self.verdict['V1']}"), "image/jpeg") if h.path.startswith("/api/bridge/photo/") else (404, {})

        def v2(h):
            if h.path == "/api/r2/status":
                with self.lock:
                    return 200, self.r2_status()
            if h.path.startswith("/api/logs/ng?"):
                n = self.verdict["V2"]
                return 200, {"latest": {"relpath": f"1222/{n}.jpg"} if n else None}
            if h.path.startswith("/api/logs/ng/image/"):
                return 200, self._photo(f"V2-{self.verdict['V2']}"), "image/jpeg"
            if h.path == "/api/r2/stream":
                h.send_response(200)
                h.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                h.end_headers()
                try:
                    while not self.stop_ev.is_set():
                        h.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + self._photo(f"R2-{int(time.time() * 10) % 100000}") + b"\r\n")
                        time.sleep(0.2)
                except OSError:
                    pass
                return None
            return 404, {}
        self._web(8785, r1, self.r1_post)
        self._web(8500, v1, lambda p, b: (404, {}))
        self._web(8510, v2, lambda p, b: self.r2_post(p.replace("/api/r2", "", 1), b))
        self._web(8780, lambda h: (200, self.r3_state()) if h.path.startswith("/api/state") else (404, {}),
                  self.r3_post)
        for s in self.srv:
            s.start()
        self.L.start()
        threading.Thread(target=self._scan, name="ladders", daemon=True).start()
        a, v, c, d = (f"http://127.0.0.1:{x + self.off}" for x in (8785, 8500, 8510, 8780))
        args = [["--name", "V1_QR", "--cam", f"V1=verdict1:{v}", "--cam", f"QR=qr:{a}", "--robot", f"R1={a}/api/state"],
                ["--name", "V2_R2", "--cam", f"R2={c}/api/r2/stream", "--cam", f"V2=verdict2:{c}", "--robot", f"R2={c}/api/r2/status"],
                ["--name", "R3", "--robot", f"R3={d}/api/state"]]
        self.rel_args = args
        self.relays = [self._relay(i) for i in range(3)]
        return self

    def _relay(self, i: int):
        run = [RELAY] if not self.off else ["-c", "import sys, importlib.util as u; s = u.spec_from_file_location('station_share', sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m); "
                                                   f"m.R1_AT, m.R2_AT, m.R3_AT = ['http://127.0.0.1:%d' % (x + {self.off}) for x in (8785, 8510, 8780)]; sys.argv = sys.argv[1:]; m.main()", RELAY]
        return subprocess.Popen([sys.executable, *run, *self.rel_args[i], "--host", "127.0.0.1", "--port", str(self.relay_port + i)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---- 고장 내기 (시험용) ----
    def fault(self, path: str) -> dict:
        """/down/plc/0 ~ 4 랜선 뽑기 · /up/plc/n 다시 · /down/relay/0 ~ 2 긴빠이모듈 끄기 · /up/relay/n · /lag/<ms> PLC 가 느려짐 · /pin/<래더>/<번지>/<값> 붙잡기 · /unpin"""
        x = path.strip("/").split("/")
        if x[0] in ("down", "up") and x[1] == "plc":
            i = int(x[2])
            self.srv[i].stop()
            if x[0] == "up":
                p = ("r1", "v1", "r2", "vt", "main")[i]
                self.srv[i] = McServer("127.0.0.1", self.base + i, self.mem[p])
                self.srv[i].start()
        elif x[0] in ("down", "up"):
            i = int(x[2])
            self.relays[i].kill()
            if x[0] == "up":
                self.relays[i] = self._relay(i)
        elif x[0] == "lag":
            for m in self.mem.values():
                m.lag = int(x[1]) / 1000
        elif x[0] == "pin":
            self.pins[x[1], x[2]] = int(x[3])
        elif x[0] == "unpin":
            with self.lock:
                for k, d in self.pins:
                    self.L.m[k][d] = 0
                self.pins.clear()
        return {"ok": True, "pins": [f"{k} {d} = {v}" for (k, d), v in self.pins.items()]}

    def panel(self, root: Path, port: int = 0) -> tuple:
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib
        pcfg = tomllib.loads((ROOT / "panel/panel.toml").read_text(encoding="utf-8"))
        hcfg = tomllib.loads((ROOT / "bridge/config/pack_line.toml").read_text(encoding="utf-8"))
        pcfg["panel"]["log_dir"] = "logs"
        pcfg["stations"] = {"enabled": True, "hosts": [f"127.0.0.1:{self.relay_port + i}" for i in range(3)]}
        p = Panel(hcfg, pcfg, root, fake_base=self.base)
        p.start()
        h = Http(p, ROOT / "panel" / "static", "127.0.0.1", port)
        threading.Thread(target=h.serve_forever, daemon=True).start()
        return p, h, f"http://127.0.0.1:{h.server_address[1]}"

    def close(self) -> None:
        self.stop_ev.set()
        for r in getattr(self, "relays", []):
            r.kill()
        for s in self.web:
            s.shutdown()
            s.server_close()
        for s in self.srv:
            s.stop()


def picture(tag: str, box=None) -> bytes:
    """가짜 사진 (Pillow). QR 은 1920 × 1080 안에 작게 있는 것을, box 가 오면 그 둘레만 잘라서"""
    from PIL import Image, ImageDraw
    k, n = tag.split("-")
    if k == "QR":
        im = Image.effect_noise((480, 270), 30).resize((1920, 1080)).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rectangle((760, 420, 1010, 1080), fill=(235, 190, 40))
        x, y = int(0.44 * 1920), int(0.47 * 1080)
        d.rectangle((x - 12, y - 10, x + 96, y + 104), fill="white")
        import random
        r = random.Random(int(n))
        for i in range(21):
            for j in range(21):
                edge = (i < 7 and j < 7) or (i < 7 and j > 13) or (i > 13 and j < 7)
                a, b = (i if i < 7 else i - 14), (j if j < 7 else j - 14)
                on = (a in (0, 6) or b in (0, 6) or (2 <= a <= 4 and 2 <= b <= 4)) if edge else r.random() < 0.5
                if on:
                    d.rectangle((x + j * 4, y + i * 4, x + j * 4 + 3, y + i * 4 + 3), fill="black")
        if box:
            im = im.crop((int(box[0] * 1920), int(box[1] * 1080), int(box[2] * 1920), int(box[3] * 1080)))
        im.thumbnail((960, 960))
    else:
        im = Image.effect_noise((160, 120), 40).resize((640, 480)).convert("RGB")
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((170, 90, 470, 390), 30, fill={"V1": (40, 90, 200), "V2": (30, 140, 90), "R2": (120, 40, 140)}[k])
        for i in range(int(n) % 9 + 1):
            x, y = 220 + (i % 3) * 80, 140 + (i // 3) * 80
            d.ellipse((x, y, x + 50, y + 50), fill=(245, 200, 40) if i % 2 == 0 else (90, 160, 250))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return b.getvalue()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    PORT = 18790 + 100 * int(os.environ.get("BENCH", 0))
    b = Bench(pic=picture, r1_old="--r1-old" in sys.argv, tidy="--tidy" in sys.argv, **({"wants": ("miss", "ok")} if "--rework" in sys.argv else {}))
    if "--known" in sys.argv:                                 # 허브 기록이 있는 것으로 (평소): R1 이 묻지 않는다
        b.L.known = True
    if "--slow" in sys.argv:
        for m_ in b.mem.values():
            m_.lag = 0.018
    if "--six" in sys.argv:
        b.L.m["150"].update(M612=0, M613=1)
    b.start()
    d = Path(tempfile.mkdtemp(prefix="panel_bench_"))
    p, h, url = (None, None, "서버 없이 PLC · 로봇 · 중계만") if "--no-panel" in sys.argv else b.panel(d, PORT)
    def clean(p_, b_=None):                       # 사람이 벨트를 비움 (시험용 :18791/clean)
        with b.lock:
            b.L.packs.clear()
            b.L.r3["pack"] = None
            b.next_at = time.time() + 5
        return 200, {"ok": True}
    def aux(x):
        if x.path.startswith("/hands"):
            return 200, [list(map(str, y[:2])) for y in b.hands[-12:]]
        if x.path.startswith("/auto/"):                      # 새 팩을 그만 올림 / 다시
            b.auto = x.path.endswith("on")
            return 200, {"auto": b.auto, "packs": len(b.L.packs), "rng": len(b.L.rng), "err": b.L.err, "sorted": b.L.sorted[-3:]}
        if x.path.startswith("/pen"):
            return 200, b.pen_posts[-8:]
        if x.path.startswith("/take/"):                      # 사람이 그 구역의 팩을 뺌
            z = x.path[6:9]
            with b.lock:
                b.L.packs[:] = [q for q in b.L.packs if q.zone != z]
                if z == "150":
                    b.L.r1["pack"] = None
            return 200, {"ok": True}
        if x.path.startswith("/crash/"):                     # 충돌: 로봇이 서고 ERROR
            n = x.path[7:9]
            with b.lock:
                b.crash[n] = True
                s, m, e = (b.L.r1, b.L.m["150"], "M404") if n == "R1" else (b.L.r2, b.L.m["130"], "M424") if n == "R2" else (b.L.r3, b.L.m["110"], "M444")
                s.update(busy=False, err=True)
                m.update({e: 1, "M402" if n == "R1" else "M422" if n == "R2" else "M442": 0})
            return 200, {"ok": True}
        if x.path.startswith("/man3"):
            b.pen["auto3"] = False
            return 200, {}
        if x.path.startswith("/esp"):
            return 200, b.L.esp[-40:]
        if x.path.startswith("/shelf"):
            if x.path.endswith("empty"):
                b.L.shelf.update({1: None, 2: None, 3: None})
            return 200, {"shelf": b.L.shelf, "floor": b.L.servo["floor"], "err": b.L.err, "sorted": len(b.L.sorted)}
        if x.path.startswith(("/down/", "/up/", "/lag/", "/pin/", "/unpin")):
            return 200, b.fault(x.path)
        if x.path.startswith("/mem"):
            k, d = x.path.split("/")[2:4]
            return 200, b.L.m[k].get(d, 0)
        return clean(x.path)
    b._web(18791, aux, clean)
    print(url, d, flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if p:
            p.stop()
        b.close()
