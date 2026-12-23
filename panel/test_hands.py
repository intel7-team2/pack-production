"""긴빠이모듈(tools/station_share)의 로봇 정지 문만 따로 시험한다.  py -3 -m unittest panel.test_hands"""
from __future__ import annotations

import importlib.util
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

spec = importlib.util.spec_from_file_location("station_share", Path(__file__).resolve().parents[1] / "tools" / "station_share" / "station_share.py")
ss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ss)


class App:
    """비전 2 · R1 관제 대역. moves = 정지를 이만큼 받아야 선다 (정지 신호와 이동 명령이 엇갈린 경우)"""

    def __init__(self):
        self.moves, self.stops, self.posts, self.unhalt_no, self.halt = 0, 0, [], 0, False
        app = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def out(self, code, d):
                b = json.dumps(d).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                if self.path == "/api/r2/status":
                    return self.out(200, {"cycle_running": app.moves > 0, "robot": {"op_state": 6 if app.moves > 0 else 5}})
                self.out(200, {"halt": {"on": app.halt}, "auto": {"on": True, "want": True}, "cur": None, "rework": {}, "signals": {}, "cam": {}})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                app.posts.append((self.path, json.loads(self.rfile.read(n) or b"{}"), self.headers.get("X-R1")))
                if self.path.endswith("/robot/stop"):
                    app.moves = max(0, app.moves - 1)
                if self.path == "/api/stop":
                    app.halt = True
                if self.path == "/api/unhalt":
                    if app.unhalt_no:
                        app.unhalt_no -= 1
                        return self.out(409, {"ok": False, "error": "하던 작업이 아직 정리되는 중입니다"})
                    app.halt = False
                if self.path == "/api/fresh":
                    return self.out(404, {})
                self.out(200, {"ok": True})
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"


class HandsTest(unittest.TestCase):
    def setUp(self):
        self.app = App()
        ss.R1_AT = ss.R2_AT = ss.R3_AT = self.app.url

        class Src:
            value, ok_at = {"auto": True}, time.time()
        self.h = ss.Hands({"R1": Src(), "R2": Src(), "R3": Src()})

    def tearDown(self):
        self.app.srv.shutdown()
        self.app.srv.server_close()

    def paths(self):
        return [p for p, *_ in self.app.posts]

    def test_only_stop_when_not_held(self):
        for r, a in (("R1", "resume"), ("R1", "auto"), ("R2", "resume"), ("R2", "home"), ("R2", "open"), ("R2", "fresh"), ("R1", "jog"), ("R3", "stop"), ("R9", "stop")):
            self.assertFalse(self.h.do(r, a)["ok"], (r, a))
        self.assertEqual(self.app.posts, [], "세우지 않은 로봇에 명령이 나감")

    def test_r2_stop_repeats_until_still(self):
        self.app.moves = 3
        t = time.time()
        self.assertEqual(self.h.do("R2", "stop"), {"ok": True, "msg": ""})
        self.assertEqual(self.app.moves, 0)
        self.assertGreaterEqual(self.paths().count("/api/r2/robot/stop"), 3)
        self.assertLess(time.time() - t, 2.5)

    def test_r2_never_stops(self):
        self.app.moves = 999
        d = self.h.do("R2", "stop")
        self.assertFalse(d["ok"])
        self.assertIn("움직임", d["msg"])

    def test_r1(self):
        self.assertTrue(self.h.do("R1", "stop")["ok"])
        self.assertEqual(self.app.posts[0], ("/api/stop", {}, "1"))
        self.app.unhalt_no = 3                             # 하던 동작이 정리될 때까지 거절
        self.assertTrue(self.h.do("R1", "resume")["ok"])
        self.assertEqual(self.paths()[-2:], ["/api/unhalt", "/api/resume"])
        self.assertFalse(self.h.do("R1", "resume")["ok"], "한 번만 이어 준다")

    def test_r1_auto_only_if_it_was_on(self):
        self.h.robots["R1"].value = {"auto": False}
        self.h.do("R1", "stop")
        self.assertTrue(self.h.do("R1", "auto")["ok"])
        self.assertNotIn("/api/auto", self.paths())
        self.h.robots["R1"].value = {"auto": True}
        self.h.do("R1", "stop")
        self.assertTrue(self.h.do("R1", "auto")["ok"])
        self.assertEqual(self.app.posts[-1][:2], ("/api/auto", {"on": True}))

    def test_program_off(self):
        ss.R1_AT = "http://127.0.0.1:9"
        d = self.h.do("R1", "stop")
        self.assertEqual((d["ok"], d["msg"]), (False, "로봇 프로그램이 꺼져 있음"))


if __name__ == "__main__":
    unittest.main()
