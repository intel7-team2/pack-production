"""판정 순간 사진 · 긴급 정지 시험 (PLC · 카메라 없이): py -3 -m unittest panel.test_shots -v

가짜 PLC 5대 + 가짜 비전 프로그램 + 진짜 중계 프로그램(tools/station_share)을 붙여서 본다.
RELAY=<옛 station_share.py> 를 주면 옛 중계로도 되는지 본다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
try:
    import tomllib
except ImportError:
    import tomli as tomllib
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge.devices import Device

from .fake import FakePanelLine
from .server import Http, Panel

ROOT = Path(__file__).resolve().parent.parent
RELAY = os.environ.get("RELAY") or str(ROOT / "tools" / "station_share" / "station_share.py")
OLD = "RELAY" in os.environ
BASE, VIS, REL = 16210, 18600, 18610


def jpg(tag: str) -> bytes:
    return b"\xff\xd8" + tag.encode() + b"\xff\xd9"


class Vision:
    """비전 1 · 비전 2 · R1 관제 · R2 영상 흉내 (주소와 답 모양은 실제 프로그램과 같게)"""

    def __init__(self, port: int, pic=jpg):
        self.v1, self.v2, self.phase, self.asked, self.pic = 1, 1, "", {}, pic
        vis = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def out(self, b, ct="application/json"):
                self.send_response(200)
                self.send_header("Content-Type", ct)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                p = self.path
                k = p.split("?")[0].rsplit("/", 1)[0]
                vis.asked[k] = vis.asked.get(k, 0) + 1
                if p.startswith("/api/bridge/history"):
                    return self.out(json.dumps({"items": [{"time": f"2026-12-22T10:00:{vis.v1:03d}", "photo": True}]}).encode())
                if p.startswith("/api/bridge/photo/"):
                    return self.out(vis.pic(f"V1-{vis.v1}"), "image/jpeg")
                if p.startswith("/api/logs/ng?"):
                    return self.out(json.dumps({"latest": {"relpath": f"1222/판정_{vis.v2}.jpg"}}).encode())
                if p.startswith("/api/logs/ng/image/"):
                    return self.out(vis.pic(f"V2-{vis.v2}"), "image/jpeg")
                if p == "/api/frame":
                    return self.out(vis.pic(f"QR-{time.time():.2f}"), "image/jpeg")
                if p.startswith("/api/state"):
                    return self.out(json.dumps({"robot": {"q": [0] * 6, "p": [0] * 6, "op": 5}, "phase": vis.phase, "slot": 1}).encode())
                if p == "/api/r2/stream":
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                    self.end_headers()
                    try:
                        while True:
                            self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + vis.pic(f"R2-{time.time():.2f}") + b"\r\n")
                            time.sleep(0.1)
                    except OSError:
                        return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
        self.srv = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


def wait(pred, s=8.0):
    end = time.time() + s
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


class ShotsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ROOT / "panel" / "panel.toml", "rb") as f:
            pcfg = tomllib.load(f)
        with open(ROOT / "bridge" / "config" / "pack_line.toml", "rb") as f:
            hcfg = tomllib.load(f)
        cls.tmp = tempfile.TemporaryDirectory()
        pcfg["panel"]["log_dir"] = "logs"
        pcfg["stations"] = {"enabled": True, "hosts": [f"127.0.0.1:{REL}", f"127.0.0.1:{REL + 1}"]}
        cls.vis = Vision(VIS)
        v = f"http://127.0.0.1:{VIS}"
        arg = [["--name", "V1_QR", "--cam", f"V1=verdict1:{v}", "--cam", f"QR={v}/api/frame", "--robot", f"R1={v}/api/state"],
               ["--name", "V2_R2", "--cam", f"R2={v}/api/r2/stream", "--cam", f"V2=verdict2:{v}"]]
        cls.relays = [subprocess.Popen([sys.executable, RELAY, *a, "--port", str(REL + i)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                      for i, a in enumerate(arg)]
        def up(i):
            try:
                return urllib.request.urlopen(f"http://127.0.0.1:{REL + i}/health", timeout=2).status == 200
            except OSError:
                return False
        assert wait(lambda: up(0) and up(1), 40), "중계가 안 켜짐"          # OpenCV 를 읽느라 몇 초 걸릴 수 있다
        cls.p = Panel(hcfg, pcfg, Path(cls.tmp.name), fake_base=BASE)
        cls.fake = FakePanelLine(cls.p.cfg, cls.p.line, base=BASE)
        for s in cls.fake.servers:                       # 팩은 저절로 안 흘린다. 시험이 비트를 직접 켠다
            s.start()
        threading.Thread(target=cls.fake._stops, daemon=True).start()
        for n in cls.p.line.plcs:
            cls.fake.set(f"{n}.running", 1)
        cls.p.start()
        cls.http = Http(cls.p, ROOT / "panel" / "static", "127.0.0.1", 0)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.http.server_address[1]}"
        assert wait(lambda: all(cls.p.online(n) for n in cls.p.line.plcs)), "가짜 PLC 연결 안 됨"
        assert wait(lambda: all(c.n for c in cls.p.shots.cams.values()), 20), f"첫 사진 안 옴 {cls.p.shots.status()}"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.p.stop()
        cls.fake.stop()
        for r in cls.relays:
            r.kill()
        cls.vis.srv.shutdown()
        cls.tmp.cleanup()

    def got(self, cam):
        with urllib.request.urlopen(f"{self.url}/api/shot/{cam}.jpg") as r:
            return r.read()

    def judge(self, cam, trig, done, attr, save_s=0.15):
        """찍기 → 완료 → (비전이 사진을 조금 뒤에 저장) → 사진이 올 때까지 걸린 시간"""
        c = self.p.shots.cams[cam]
        n = c.n
        self.fake.set(trig, 1)                       # 완료 비트는 가짜 라인이 0.06초 뒤에 끈다 (실제처럼)
        self.assertTrue(wait(lambda: c.st == "wait", 3), "'찍는 중' 이 안 됨")
        time.sleep(0.6)
        self.assertEqual(c.n, n, "판정 전에 사진이 바뀜")
        t0 = time.time()
        self.fake.set(done, 1)
        time.sleep(save_s)
        setattr(self.vis, attr, getattr(self.vis, attr) + 1)
        self.assertTrue(wait(lambda: c.n == n + 1, 6), f"사진 안 옴 {c.st}")
        took = time.time() - t0
        self.assertEqual(self.got(cam), jpg(f"{cam}-{getattr(self.vis, attr)}"), "다른 팩의 사진")
        self.assertEqual(c.st, "ok")
        time.sleep(0.5)
        self.fake.set("v1.arrive" if cam == "V1" else "r2.rear", 0)
        time.sleep(0.5)
        self.assertEqual((c.n, c.st), (n + 1, "ok"), "팩이 떠날 때 또 받음")
        return took

    def test_1_v1(self):
        t = [self.judge("V1", "v1.trigger", "v1.done", "v1") for _ in range(4)]
        print(f"\n  비전 1: 완료 → 서버에 사진 {[round(x * 1000) for x in t]} ms (비전 저장 150 ms 포함)")
        self.assertLess(max(t), 2.5 if OLD else 0.8)

    def test_2_v2(self):
        t = [self.judge("V2", "r2.v2_trigger", "r2.v2_done", "v2") for _ in range(4)]
        print(f"\n  비전 2: 완료 → 서버에 사진 {[round(x * 1000) for x in t]} ms (비전 저장 150 ms 포함)")
        self.assertLess(max(t), 3.0 if OLD else 0.8)

    def test_3_late(self):
        """비전이 사진을 안 남김: '사진 안 옴' 이 되고, 다음 판정은 다시 된다"""
        c = self.p.shots.cams["V1"]
        n = c.n
        self.fake.set("v1.done", 1)
        self.assertTrue(wait(lambda: c.st == "late", 9))
        self.assertEqual(c.n, n)
        self.fake.set("v1.arrive", 0)
        time.sleep(0.4)
        self.fake.set("v1.trigger", 1)               # 찍다가 결과 없이 끝남 (멈춤): '찍는 중' 이 남지 않는다
        self.assertTrue(wait(lambda: c.st == "wait", 3))
        self.fake.set("v1.arrive", 0)
        self.assertTrue(wait(lambda: c.st == "ok", 3), c.st)
        self.judge("V1", "v1.trigger", "v1.done", "v1")

    def test_4_lid_and_qr(self):
        c = self.p.shots.cams["R2"]
        n = c.n
        self.fake.set("r2.rstep", 1)
        self.assertTrue(wait(lambda: c.st == "wait", 3))
        time.sleep(0.5)
        t0 = time.time()
        self.fake.set("r2.rstep", 2)
        self.assertTrue(wait(lambda: c.n == n + 1, 5))
        at = float(self.got("R2")[2:-2].decode().split("-")[1])
        self.assertGreater(at, t0 - 0.5, "묵은 장면")
        self.fake.set("r2.rstep", 0)
        self.fake.set("r1.robot_busy", 1)                                   # 로봇이 일하는 동안은 0.2초마다 본다
        q = self.p.shots.cams["QR"]
        n = q.n
        self.vis.phase = "scan"
        self.assertTrue(wait(lambda: q.st == "wait", 5))
        t0 = time.time()
        self.vis.phase = "place"
        self.assertTrue(wait(lambda: q.n == n + 1, 5))
        print(f"\n  QR: 읽음 → 서버에 사진 {(time.time() - t0) * 1000:.0f} ms")
        self.assertGreater(float(self.got("QR")[2:-2].decode().split("-")[1]), t0 - 0.3, "묵은 장면")
        self.vis.phase = ""
        self.fake.set("r1.robot_busy", 0)

    def test_4b_lid_live(self):
        """R2 가 뚜껑을 집어서 덮는 동안(M422)은 실시간. 끝나면 마지막 장면이 남고, 장면이 안 오면 '실시간' 이라고 하지 않는다"""
        c, st = self.p.shots.cams["R2"], lambda: self.p.state()["shots"]["R2"]
        shot = lambda: float(self.got("R2")[2:-2].decode().split("-")[1])
        self.fake.set("r2.robot_busy", 1)
        self.assertTrue(wait(lambda: st()["st"] == "live", 4), st())
        time.sleep(1.0)
        seen, late, end = set(), [], time.time() + 4
        while time.time() < end:
            t = shot()
            late.append(time.time() - t)
            seen.add(t)
            self.assertEqual(st(), {"n": 0, "st": "live", "t": 0}, "장면마다 전체 값이 바뀌면 화면 네 대에 다시 보내게 된다")
            time.sleep(0.05)
        print(f"\n  R2 실시간: 1초에 {len(seen) / 4:.1f}장 · 늦음 보통 {sorted(late)[len(late) // 2] * 1000:.0f} ms, 가장 큼 {max(late) * 1000:.0f} ms")
        self.assertGreater(len(seen), 12)
        self.assertLess(max(late), 1.2)
        pic, self.vis.pic = self.vis.pic, lambda tag: jpg("R2-1.00")          # 카메라가 굳어서 같은 장면만 준다
        self.assertTrue(wait(lambda: st()["st"] == "get", 5), "굳은 화면을 실시간이라고 함")
        self.vis.pic = pic
        self.assertTrue(wait(lambda: st()["st"] == "live", 5))
        self.fake.set("r2.robot_busy", 0)
        self.assertTrue(wait(lambda: st()["st"] == "ok", 3))
        time.sleep(0.5)
        n = c.n
        self.assertEqual((st()["n"], st()["st"]), (n, "ok"))
        time.sleep(1.5)
        self.assertEqual(c.n, n, "끝났는데 계속 받음")

    @unittest.skipIf(OLD, "옛 중계는 화면이 물은 뒤 10초 동안 1초마다 본다")
    def test_5_quiet(self):
        """판정이 없을 때 비전 PC에 묻지 않는다"""
        time.sleep(1.0)
        a = dict(self.vis.asked)
        time.sleep(4.0)
        b = dict(self.vis.asked)
        for k in ("/api/bridge", "/api/logs"):
            self.assertEqual(a.get(k), b.get(k), f"{k} 를 쉬는 동안에도 물음")

    # ---- 긴급 정지 ----
    def post(self, path):
        with urllib.request.urlopen(urllib.request.Request(self.url + path, method="POST", headers={"X-Panel": "1"})) as r:
            return json.load(r)

    def bit(self, plc, dev):
        return self.fake.models[plc].read(Device.parse(dev), 1, True)[0]

    # 긴급 정지 · 이어서 · 처음 상태로는 실제 래더로 본다: test_line_ctl.py (시뮬레이터) · test_line_e2e.py (서버 + 중계까지)
    def all_run(self, on=1):
        return all(self.bit(n, "M101") == on for n in ("r1", "v1", "r2", "vt", "main"))

    def clean(self):
        for q in ("r1.robot_busy", "r1.housing", "r1.stopper_hold", "r1.robot_error", "r2.robot_busy", "r2.step", "r2.robot_error", "main.robot_busy", "main.robot_error", "vt.p_rear", "vt.p_stop", "vt.p_in"):
            self.fake.set(q, 0)
        for n in ("r1", "v1", "r2", "vt", "main"):
            self.fake.set(f"{n}.running", 1)
        time.sleep(0.5)

    def test_9_double_lid(self):
        """뚜껑 덮던 팩이 있으면 어느 버튼으로도 R2 를 그냥 켜지 않는다. 로봇 에러로 선 것은 재개할 수 있다"""
        self.clean()
        self.fake.set("r2.running", 0)
        self.fake.set("r2.step", 3)
        time.sleep(0.4)
        self.assertIn("처음 상태로", self.p.press("r2Start")["msg"])
        self.assertFalse(self.post("/api/zone/r2/go")["ok"])
        self.assertEqual(self.bit("r2", "M101"), 0)
        self.fake.set("r2.robot_error", 1)
        self.fake.set("r2.perm", 1)
        time.sleep(0.4)
        self.post("/api/zone/r2/go")
        self.assertTrue(wait(lambda: self.bit("r2", "M101") == 1, 3))
        self.clean()

    def zone(self, k):
        return self.p.state()["zones"][k]["st"]

    def test_a_zone_r1(self):
        """R1 정지(V4.5.1)는 R1 관제의 자동 운전만 끈다. 관제가 대답하지 않으면 거절하고 벨트는 건드리지 않는다. 되는 쪽은 test_v45 가 진짜 중계로 본다"""
        self.clean()
        self.fake.set("r1.robot_busy", 1)
        self.fake.set("r1.housing", 1)
        time.sleep(0.4)
        r = self.post("/api/zone/r1/stop")
        self.assertFalse(r["ok"], r)
        self.assertIn("긴급 정지", r["msg"])
        time.sleep(1.0)
        self.assertEqual((self.zone("r1"), self.bit("r1", "M101")), ("run", 1), "R1 정지가 벨트를 세움")
        self.fake.set("r1.robot_busy", 0)
        self.fake.set("r1.housing", 0)

    def test_b_zone_r2_r3(self):
        self.clean()
        self.fake.set("r2.step", 3)
        self.fake.set("r2.robot_busy", 1)
        time.sleep(0.4)
        self.post("/api/zone/r2/stop")
        time.sleep(0.8)
        self.assertEqual((self.zone("r2"), self.bit("r2", "M101")), ("end", 1), "덮는 중에 섬")
        self.fake.set("r2.robot_busy", 0)
        time.sleep(0.5)
        self.assertEqual(self.bit("r2", "M101"), 1, "로봇은 끝났지만 래더가 아직 3 단계인데 섬")
        self.fake.set("r2.step", 4)
        self.assertTrue(wait(lambda: self.zone("r2") == "stop", 4))
        self.post("/api/zone/r2/go")
        self.assertTrue(wait(lambda: self.zone("r2") == "run", 3))
        # R3: 하던 분류를 끝낸 뒤에 세운다. READY(M440)가 살아 있고 벨트도 그대로여야 한다 → M280(READY 꺼짐) · M300(벨트까지 섬)이 아니라 M444
        self.fake.set("main.robot_busy", 1)
        time.sleep(0.4)
        self.post("/api/zone/r3/stop")
        time.sleep(4.0)
        self.assertEqual((self.zone("r3"), self.bit("main", "M444")), ("end", 0), "하던 팩을 끝내기 전에 세움")
        self.fake.set("main.robot_busy", 0)
        self.assertTrue(wait(lambda: self.zone("r3") == "stop", 3))
        self.assertEqual((self.bit("main", "M101"), self.bit("main", "M300"), self.bit("main", "M280"), self.bit("main", "M444")), (1, 0, 0, 1))
        self.assertFalse([a for a in self.p.state()["alarms"] if a["tag"] == "main.robot_error"], "세워 둔 것을 에러라고 하면 안 됨")
        self.fake.set("main.robot_error", 0)                                # R3 프로그램을 다시 켜서 지워짐 → 화면에서 풀 때까지 다시 잡는다
        self.assertTrue(wait(lambda: self.bit("main", "M444") == 1, 4), "잡아 둔 것이 풀림")
        r = self.post("/api/zone/r3/go")
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: self.zone("r3") == "run", 4))
        self.assertEqual(self.bit("main", "M444"), 0)
        time.sleep(1.5)
        self.assertEqual(self.bit("main", "M444"), 0, "풀었는데 또 잡음")

    def test_7_estop_guard(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(self.url + "/api/estop", method="POST"))
        self.assertEqual(e.exception.code, 403)
        with self.assertRaises(PermissionError):
            self.p._write("r2", "M300", 1)                                  # .130 M300 은 래더 코일(X103) → 쓰지 않는다
        for n in ("vt", "main"):
            with self.assertRaises(PermissionError):
                self.p._write(n, "M101", 1)                                 # 운전 비트는 끄기만. 화면이 라인을 돌리지 못한다


if __name__ == "__main__":
    unittest.main()
