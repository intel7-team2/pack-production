"""진짜 서버 + 진짜 긴빠이모듈 + 실제 래더로 긴급 정지 · 이어서 · 처음 상태로를 눌러 본다 (실물 없음, 4분쯤).
    py -3 -m unittest panel.test_line_e2e -v"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from .sim_bench import Bench
from .sim_ladder import KEY, WANT

PL = ("r1", "v1", "r2", "vt", "main")


def wait(pred, s=8.0, dt=0.01):
    end = time.time() + s
    while time.time() < end:
        if pred():
            return True
        time.sleep(dt)
    return False


class E2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Bench(wants=("ok", "volt", "ok", "vis"), gap_s=9, tidy=True).start()
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def up(i):
            try:
                return json.load(opener.open(f"http://127.0.0.1:{cls.b.relay_port + i}/health", timeout=3))
            except OSError:
                return None
        assert wait(lambda: all(up(i) for i in range(3)), 25, 0.3), "중계 안 켜짐"
        cls.p, cls.h, cls.url = cls.b.panel(Path(cls.tmp.name))
        assert wait(lambda: all(cls.p.online(n) for n in PL), 10)
        assert wait(lambda: len([1 for r in ("R1", "R2", "R3") if cls.p.arms.info(r)]) == 3, 30, 0.1), "로봇 상태 안 옴"

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()
        cls.b.close()

    def post(self, path):
        with urllib.request.urlopen(urllib.request.Request(self.url + path, data=b"", method="POST", headers={"X-Panel": "1"}), timeout=10) as r:
            return json.load(r)

    def m(self, plc, dev):
        return self.b.L.m[KEY[plc]].get(dev, 0)

    def st(self):
        return self.p.state()["estop"]

    def stop(self):
        t0 = time.time()
        self.assertTrue(self.post("/api/estop")["ok"])
        self.assertTrue(wait(lambda: all(not self.m(n, "M101") for n in PL) and self.m("main", "M300"), 2, 0.002))
        belts = time.time() - t0
        self.assertTrue(wait(lambda: not self.b.L.r1["busy"] and not self.b.L.r2["busy"] and not self.b.L.r3["busy"], 4, 0.002), "로봇이 안 섬")
        arms = time.time() - t0
        self.assertTrue(wait(lambda: all(r["belt"] == "stop" and r.get("arm", "stop") == "stop" for r in self.st()["rows"]), 5), self.st()["rows"])
        print(f"\n  정지: 벨트 다섯 · R3 신호 {belts * 1000:.0f} ms · 로봇 셋 {arms * 1000:.0f} ms · 화면에 모두 '멈춤' {(time.time() - t0) * 1000:.0f} ms")
        self.assertLess(belts, 0.6)
        self.assertLess(arms, 1.5)

    def still(self, s):
        L = self.b.L
        time.sleep(0.6)
        with self.b.lock:
            a = [(p.name, p.zone, p.x) for p in L.packs]
        time.sleep(s)
        with self.b.lock:
            self.assertEqual(a, [(p.name, p.zone, p.x) for p in L.packs], "정지 중에 팩이 움직임")
        self.assertFalse(self.m("vt", "Y120"), "측정 실린더가 내려옴")

    def go(self):
        self.b.L.r3["pack"] = self.b.L.r3["pack"]
        with self.b.lock:                                   # 사람: R3 뒤 벨트의 팔레트를 치움
            self.b.L.shelf.update({1: None, 2: None, 3: None})
            self.b.L.packs[:] = [p for p in self.b.L.packs if not (p.zone == "110" and p.at_r3 and (p.x > 1.7 or p.got))]
        time.sleep(0.4)
        t0 = time.time()
        r = self.post("/api/line/go")
        self.assertTrue(r["ok"], r)
        self.assertTrue(wait(lambda: not self.st()["doing"] and not self.st()["on"], 40), self.st())
        self.assertEqual(self.st()["msg"], "", self.st()["steps"])
        self.assertTrue(all(self.m(n, "M101") for n in PL))
        print(f"  이어서 돌리기: {time.time() - t0:.1f}초  {[x['name'] + ' ' + x['msg'] for x in self.st()['steps']]}")

    def finish(self, n, s=150):
        self.assertTrue(wait(lambda: len(self.b.L.sorted) >= n, s, 0.1), f"{len(self.b.L.sorted)} / {n}  {self.st()}  {[(p.name, p.zone, round(p.x, 2)) for p in self.b.L.packs]}")
        self.assertEqual(self.b.L.err, [])
        self.assertEqual([(a, w, c) for a, w, c in self.b.L.sorted if WANT[w] != c], [], "다른 상자로 감")

    def test_1_go_while_all_busy(self):
        """R1 이 셀을 넣는 중일 때"""
        L = self.b.L
        self.assertTrue(wait(lambda: L.r1["busy"] and L.r1["slot"] >= 2 and len(L.packs) >= 2, 150, 0.02))
        slot = L.r1["slot"]
        self.stop()
        self.assertEqual(self.m("r1", "M404"), 1)
        self.still(3)
        self.assertIn("정지해 있음", self.p.press("r1Start")["msg"])
        with self.b.lock:                                   # 누가 현장 시작 버튼을 누름 → 곧바로 또 세운다
            L.m["140"]["X100"] = 1
        self.assertTrue(wait(lambda: self.m("v1", "M101"), 1, 0.002))
        with self.b.lock:
            L.m["140"]["X100"] = 0
        t0 = time.time()
        self.assertTrue(wait(lambda: not self.m("v1", "M101"), 1, 0.002))
        print(f"  현장 시작을 눌러도 {(time.time() - t0) * 1000:.0f} ms 뒤 다시 섬")
        n = len(L.sorted)
        self.go()
        self.assertGreaterEqual(L.r1["slot"], slot)
        self.finish(n + 3)

    def test_2_go_r3_busy(self):
        L = self.b.L
        self.assertTrue(wait(lambda: L.r3["busy"] and L.r3["step"] == 2, 150, 0.02))
        self.stop()
        self.assertTrue(wait(lambda: self.m("main", "M444"), 2))
        self.still(1)
        n = len(L.sorted)
        self.go()
        self.finish(n + 2)

    def test_3_reset(self):
        L = self.b.L
        self.assertTrue(wait(lambda: L.r2["busy"] and L.r2["grip"] and len(L.packs) >= 2, 150, 0.02))
        self.assertIn("먼저 세우기", self.post("/api/line/reset")["msg"])
        self.stop()
        r = self.post("/api/line/reset")
        self.assertFalse(r["ok"])
        self.assertIn("아직 팩이 있음", r["msg"])
        with self.b.lock:
            L.packs.clear()
            L.r3["pack"] = None
        self.assertTrue(wait(lambda: not self.st()["belt"], 3))
        r = self.post("/api/line/reset")
        self.assertIn("R2 가 뚜껑을 물고 있음", r["msg"])
        self.assertTrue(self.post("/api/line/open/R2")["ok"])
        self.assertTrue(wait(lambda: not self.st()["hold"] and not self.st()["doing"], 6), self.st())
        self.assertTrue(self.post("/api/line/reset")["ok"])
        self.assertTrue(wait(lambda: self.st()["fresh"], 15), self.st())
        print("  처음 상태로:", [x["name"] + " " + x["msg"] for x in self.st()["steps"]])
        for plc, ds in __import__("panel.line_ctl", fromlist=["ZERO"]).ZERO.items():
            self.assertEqual([d for d in ds if self.m(plc, d)], [], plc)
        self.assertEqual([self.m(n, "M101") for n in PL], [0] * 5, "저절로 돌면 안 됨")
        self.assertEqual(L.r1["slot"], 1)
        self.b.next_at = 0
        L.sorted.clear()
        self.b.sorted_n = 0
        self.go()
        self.finish(3)

    def test_4_guards(self):
        for path in ("/api/estop", "/api/line/go", "/api/line/reset"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(urllib.request.Request(self.url + path, data=b"", method="POST"))
        for plc, dev, v in (("r1", "M101", 1), ("vt", "M134", 1), ("r2", "D710", 3), ("main", "D724", 7), ("main", "M700", 0), ("r1", "M612", 0)):
            with self.assertRaises(PermissionError, msg=f"{plc} {dev}={v}"):
                self.p.put(plc, dev, [v])
        with self.assertRaises(PermissionError):
            self.p.put("main", "M104", [0, 0])               # 이어진 번지로 넘어가도 막힌다
        self.assertEqual(self.p.stations.do("R1", "resume"), (False, "이 중계가 세운 로봇이 아님 · 로봇 화면에서"))
        self.assertFalse(self.p.stations.do("R1", "jog")[0])

    def test_5_now(self):
        d = json.load(urllib.request.urlopen(self.url + "/api/state"))
        self.assertAlmostEqual(d["now"], time.time(), delta=1)
        e = json.load(urllib.request.urlopen(self.url + "/api/state?sig=" + d["sig"]))
        self.assertIn("now", e)
        self.assertEqual(e.get("tz", d["tz"]), d["tz"])


if __name__ == "__main__":
    unittest.main()
