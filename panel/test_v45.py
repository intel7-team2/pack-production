"""V4.5 (12/23): 전체 정지 · 전체 시작, 끊김 알람, 전압 단계, 판정 까닭, 뚜껑 자리, 기억 파일.  실제 래더 다섯 개 + 진짜 서버 · 긴빠이모듈로 본다.
    py -3 -m unittest panel.test_v45"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from panel import alarm, keep, watch
from panel.sim_bench import Bench
from panel.sim_ladder import KEY, WANT
from panel.test_line_e2e import PL, wait


class All(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Bench(wants=("ok", "volt", "miss", "vis", "ok"), gap_s=12, tidy=True).start()
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.p, cls.h, cls.url = cls.b.panel(Path(cls.tmp.name))
        assert wait(lambda: all(cls.p.online(n) for n in PL), 10)
        assert wait(lambda: len([1 for r in ("R1", "R2", "R3") if cls.p.arms.info(r)]) == 3, 40, 0.1), "로봇 상태 안 옴"

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()
        cls.b.close()

    def post(self, path):
        with urllib.request.urlopen(urllib.request.Request(self.url + path, data=b"", method="POST", headers={"X-Panel": "1"}), timeout=60) as r:
            return json.load(r)

    def m(self, plc, dev):
        return self.b.L.m[KEY[plc]].get(dev, 0)

    def z(self):
        return [self.p.zone_state(k)["st"] for k in ("r1", "r2", "r3")]

    def tags(self):
        return [a["tag"] for a in self.p.state()["alarms"]]

    def belts(self):
        return [self.m(n, "M101") for n in PL]

    def clear(self):
        with self.b.lock:                                    # 사람: 선반을 비움
            self.b.L.shelf.update({1: None, 2: None, 3: None})
        self.p.rack.empty()

    def test_0_r1_alone(self):
        '''R1 만 세워도 전압 · R3 에 있던 팩은 제 상자로 간다 (12/23 09:43 래더: .150 이 서면 .120 · .110 도 서고 R3 앞 팩의 판정이 지워진다)'''
        L = self.b.L
        for name, cond in (("전압을 재는 중", lambda: self.m("vt", "M132")), ("R3 자리로 들어오는 중", lambda: self.m("main", "M102") and not self.m("main", "M103")), ("R3 가 옮기는 중", lambda: L.r3["busy"])):
            self.assertTrue(wait(cond, 200, 0.02), name)
            self.assertTrue(self.post("/api/zone/r1/stop")["ok"], name)
            low = []
            self.assertTrue(wait(lambda: low.append(min(self.belts())) or self.z()[0] == "stop", 60, 0.05), (name, self.z()))
            self.assertTrue(wait(lambda: low.append(min(self.belts())) or not [p for p in L.packs if p.zone != "150"], 120, 0.05), (name, [(p.name, p.zone, round(p.x, 2)) for p in L.packs], self.p.state()["alarms"]))
            self.assertEqual(min(low), 1, name + ": 벨트가 섬")
            self.assertTrue(wait(lambda: self.m("r1", "M202"), 40), name + ": 다음 하우징이 R1 자리까지 안 옴")
            time.sleep(2)
            self.assertFalse(L.r1["busy"], name + ": 세웠는데 R1 이 움직임")
            self.assertEqual((self.z(), [t for t in self.tags() if t.startswith("r1.")]), (["stop", "run", "run"], ["r1.held"]), name)
            self.assertTrue(self.post("/api/zone/r1/go")["ok"], name)
            self.assertTrue(wait(lambda: L.r1["busy"], 20), name + ": 이어서 했는데 R1 이 시작 안 함")
            self.assertTrue(wait(lambda: self.z() == ["run"] * 3, 5), self.z())
            print(f"\n  {name} R1 정지: 나머지 팩 다 나감 {len(L.sorted)}", end="", flush=True)
        self.assertEqual((L.err, [(a, w, c) for a, w, c in L.sorted if WANT[w] != c]), ([], []))

    def test_1_stop_start_anytime(self):
        """일하는 도중 아무 때나 전체 정지 → 하던 것까지 하고 셋 다 섬 → 전체 시작 → 모든 팩이 제 상자로"""
        L = self.b.L
        whens = [("R1 이 셀을 넣는 중", lambda: L.r1["busy"] and L.r1["slot"] == 2), ("R2 가 뚜껑을 덮는 중", lambda: L.r2["busy"] and L.r2["grip"]),
                 ("R3 가 옮기는 중", lambda: L.r3["busy"] and L.r3["step"] == 2), ("비전 1 로 넘어가는 중", lambda: self.m("v1", "M520")),
                 ("전압을 재는 중", lambda: self.m("vt", "M132")), ("R1 하우징이 막 온 때", lambda: self.m("r1", "M401")),
                 ("R1 은 다 채웠고 비전 1 이 차 있음", lambda: self.m("r1", "M207") and self.m("v1", "D700"))]
        for name, cond in whens:
            self.assertTrue(wait(cond, 150, 0.02), name)
            r = self.post("/api/all/stop")
            self.assertTrue(r["ok"], (name, r))
            t0 = time.time()
            self.assertTrue(wait(lambda: self.z() == ["stop"] * 3, 60, 0.05), (name, self.z()))
            t1 = time.time() - t0
            self.assertFalse(L.r1["busy"] or L.r2["busy"] or L.r3["busy"])
            self.assertTrue(wait(lambda: not any(self.belts()) and self.p.ctl.rest, 40, 0.05), (name, "벨트가 안 섬", self.belts(), self.p.rack.state()))
            t2 = time.time() - t0
            time.sleep(6)
            self.assertEqual(self.belts(), [0] * 5, name)
            self.assertFalse(L.r1["busy"] or L.r2["busy"] or L.r3["busy"], name + ": 세운 뒤에 로봇이 움직임")
            self.assertFalse([t for t in self.tags() if not t.endswith((".held", "rack_full", ".full", ".rest", "pc.mem", "pc.disk"))], (name, self.p.state()["alarms"]))
            n = len(L.sorted)
            if any("선반" in t for t in self.p.estop_state()["need"]["ask"]):      # 선반이 다 찼을 때만 사람이 비운다. 그때는 바로 켜지지 않고 창이 열린다
                r = self.post("/api/all/start")
                self.assertEqual((r["ok"], r.get("open")), (False, 1), (name, r))
                self.clear()
            t0 = time.time()
            why = self.p.estop_state()
            r = self.post("/api/all/start")
            self.assertTrue(r["ok"], (name, r, why["need"], self.p.pen_state(), self.p.ctl.keep, self.p.rack.state(), [(p.name, p.zone, round(p.x, 2)) for p in L.packs]))
            self.assertTrue(wait(lambda: self.z() == ["run"] * 3, 5), (name, self.z()))
            self.assertEqual(self.belts(), [1] * 5, name)
            print(f"\n  {name}: 로봇 셋이 서기까지 {t1:.1f}초 · 벨트까지 {t2:.1f}초 · 다시 켜기 {time.time() - t0:.1f}초 · 선반 {[bool(x) for x in self.p.rack.got]}", end="", flush=True)
            self.assertTrue(wait(lambda: len(L.sorted) >= n + 2, 120, 0.1), (name, "다시 켰는데 안 나감", [(p.name, p.zone, round(p.x, 2)) for p in L.packs], self.p.state()["alarms"]))
            self.assertEqual(L.err, [], name)
        self.assertEqual([(a, w, c) for a, w, c in L.sorted if WANT[w] != c], [], "다른 상자로 감")

    def test_2_start_twice_and_cancel(self):
        """멈추는 중에 전체 시작 = 그냥 계속. 두 화면이 같이 눌러도 한 번만"""
        L = self.b.L
        self.assertTrue(wait(lambda: L.r1["busy"] and L.r1["slot"] == 1, 100, 0.02))
        self.post("/api/all/stop")
        self.assertIn("end", self.z())
        self.assertTrue(self.post("/api/all/start")["ok"])
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3, 5), self.z())
        time.sleep(2)
        self.assertEqual(self.z(), ["run"] * 3)
        self.assertTrue(self.post("/api/all/stop")["ok"])
        self.assertTrue(wait(lambda: self.z() == ["stop"] * 3, 60, 0.05))
        import threading
        out = []
        ts = [threading.Thread(target=lambda: out.append(self.post("/api/all/start"))) for _ in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual((sorted(r["msg"] for r in out).count("켜는 중"), [r for r in out if r.get("open")]), (2, []), out)
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3, 5), self.z())
        self.assertTrue(self.post("/api/all/stop")["ok"])       # 켜는 도중에 세움: 세우는 것이 이긴다
        self.assertTrue(wait(lambda: self.z() == ["stop"] * 3, 60, 0.05))
        self.clear()
        threading.Thread(target=lambda: self.post("/api/all/start")).start()
        time.sleep(0.15)
        self.assertTrue(self.post("/api/all/stop")["ok"])
        self.assertTrue(wait(lambda: self.p.ctl.rest and not self.p.ctl.doing and not any(self.belts()), 90, 0.05), (self.z(), self.belts()))
        time.sleep(3)
        self.assertEqual((self.z(), self.belts()), (["stop"] * 3, [0] * 5), "세웠는데 뒤늦게 켜짐")
        self.clear()
        self.assertTrue(self.post("/api/all/start")["ok"])
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3, 5), self.z())

    def test_2b_server_restart_while_resting(self):
        '''전체 정지로 세워 둔 채 서버를 껐다 켬: 끈 동안에는 R3 를 막는 신호가 없고, 켜면 이어받아 그대로 다시 돌린다'''
        L, cls = self.b.L, type(self)
        self.assertTrue(wait(lambda: self.m("main", "M103") and not L.r3["busy"] or L.r3["busy"], 200, 0.02))
        self.assertTrue(self.post("/api/all/stop")["ok"])
        self.assertTrue(wait(lambda: self.p.ctl.rest and not any(self.belts()), 90, 0.05), (self.z(), self.belts()))
        time.sleep(1.5)
        n = len(L.sorted)
        cls.p.stop()
        cls.h.shutdown()
        cls.h.server_close()
        self.assertEqual((self.m("main", "M300"), self.m("main", "M444"), self.belts()), (0, 0, [0] * 5))
        time.sleep(1)
        cls.p, cls.h, cls.url = self.b.panel(Path(cls.tmp.name))
        self.assertTrue(wait(lambda: self.p.ctl.on and self.p.ctl.rest and self.m("main", "M300"), 25, 0.05), (self.p.ctl.on, self.p.ctl.rest))
        self.assertTrue(wait(lambda: len([1 for r in ("R1", "R2", "R3") if self.p.arms.info(r)]) == 3, 40, 0.1))
        time.sleep(1)
        if any("선반" in t for t in self.p.estop_state()["need"]["ask"]):
            self.clear()
        r = self.post("/api/all/start")
        self.assertTrue(r["ok"], (r, self.p.estop_state()))
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3 and self.belts() == [1] * 5, 8), (self.z(), self.belts()))
        self.assertTrue(wait(lambda: len(L.sorted) >= n + 2, 150, 0.1), ("다시 켰는데 안 나감", [(p.name, p.zone, round(p.x, 2)) for p in L.packs], self.p.state()["alarms"]))
        self.assertEqual((L.err, [(a, w, c) for a, w, c in L.sorted if WANT[w] != c]), ([], []))

    def test_2c_reset_after_all_stop(self):
        '''전체 정지 → 벨트를 비우고 처음 상태로 → 라인 시작: 다 지워졌다고 나오고, R1 은 첫 칸부터'''
        L = self.b.L
        self.assertTrue(wait(lambda: L.r1["busy"] and L.r1["slot"] == 2, 150, 0.02))
        self.assertTrue(self.post("/api/all/stop")["ok"])
        self.assertTrue(wait(lambda: self.p.ctl.rest and not any(self.belts()), 90, 0.05), (self.z(), self.belts()))
        with self.b.lock:
            L.packs.clear()
            L.r3["pack"] = None
            L.r2["grip"] = False
            L.m["130"]["D253"] = 0
        time.sleep(1.2)
        self.assertTrue(self.post("/api/line/reset")["ok"])
        self.assertTrue(wait(lambda: self.p.ctl.fresh, 20), self.p.estop_state())
        self.assertEqual([x for x in self.p.ctl.steps if x["st"] != "ok"], [])
        self.clear()
        n, self.b.next_at = len(L.sorted), 0
        r = self.post("/api/all/start")                         # 처음 상태로 만든 뒤에는 창에서 켠다
        self.assertEqual((r["ok"], r.get("open")), (False, 1))
        self.assertTrue(self.post("/api/line/go")["ok"])
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3 and self.belts() == [1] * 5, 20), (self.z(), self.belts(), self.p.estop_state()))
        self.assertTrue(wait(lambda: L.r1["busy"], 60))
        self.assertEqual(L.r1["slot"], 1)
        # R2 가 에러로 서 있는 채 전체 정지 → 창에서 이어서 돌리면 R2 까지 풀린다
        self.assertTrue(self.post("/api/all/stop")["ok"])
        self.assertTrue(wait(lambda: self.p.ctl.rest and not any(self.belts()), 90, 0.05), (self.z(), self.belts()))
        with self.b.lock:
            L.r2["err"] = True
            L.m["130"].update(M424=1, D420=2)
        time.sleep(1)
        self.assertEqual(self.post("/api/all/start").get("open"), 1)
        self.assertTrue(self.post("/api/line/go")["ok"])
        self.assertTrue(wait(lambda: self.z() == ["run"] * 3 and self.belts() == [1] * 5 and not self.p.ctl.doing, 40), (self.z(), self.belts(), self.p.estop_state()))
        self.assertEqual(self.p.ctl.msg, "", self.p.ctl.steps)
        self.assertTrue(wait(lambda: len(L.sorted) >= n + 2, 170, 0.1), ([(p.name, p.zone, round(p.x, 2)) for p in L.packs], self.p.state()["alarms"]))
        self.assertEqual((L.err, [(a, w, c) for a, w, c in L.sorted if WANT[w] != c]), ([], []))

    def test_3_while_stopped(self):
        """긴급 정지 뒤의 전체 시작: 막는 대신 화면이 창을 열게 한다 (12/22 현장에서 여덟 번 막힘)"""
        self.post("/api/zone/r3/stop")                          # R3 를 따로 세워 둔 채로 긴급 정지
        self.assertTrue(wait(lambda: self.z()[2] == "stop", 40), self.z())
        self.post("/api/estop")
        self.assertTrue(wait(lambda: all(not self.m(n, "M101") for n in PL), 3))
        r = self.post("/api/all/start")
        self.assertEqual((r["ok"], r.get("open")), (False, 1))
        self.assertEqual([self.m(n, "M101") for n in PL], [0] * 5)
        time.sleep(2)
        self.assertTrue(self.post("/api/line/off")["ok"])       # 돌리지 않고 정지만 풀기 → 전체 시작
        time.sleep(1.5)
        self.assertEqual((self.m("main", "M300"), self.m("main", "M444")), (0, 0))
        time.sleep(1.5)
        self.assertEqual(self.m("main", "M444"), 0, "정지를 풀었는데 R3 를 다시 잡음")
        with self.b.lock:
            self.b.L.packs.clear()
            self.b.L.r3["pack"] = None
        time.sleep(1)
        self.clear()

    def test_4_links(self):
        """PLC · 긴빠이모듈이 끊기면 그 화면에 뜬다"""
        self.p.alarm.t0 -= 30
        self.b.fault("/down/plc/0")
        self.assertTrue(wait(lambda: any(a["tag"] == "r1.link" and a["page"] == "02" and a["lv"] == "a" for a in self.p.state()["alarms"]), 8))
        self.b.fault("/up/plc/0")
        self.assertTrue(wait(lambda: "r1.link" not in self.tags(), 10))
        self.b.fault("/down/relay/1")
        self.assertTrue(wait(lambda: any(a["tag"] == "r2.arm" and "긴급 정지가 R2 팔에 안 닿음" in a["text"] for a in self.p.state()["alarms"]), 25), self.p.state()["alarms"])
        self.b.fault("/up/relay/1")
        self.assertTrue(wait(lambda: "r2.arm" not in self.tags(), 40))
        rows = [r["text"] for r in self.p.alarm.rows if r["e"]]
        self.assertTrue(any("R1 PLC" in t for t in rows) and any("R2 PC" in t for t in rows), rows)
        again = alarm.Alarms(self.p)                           # 서버를 다시 켜도 남는다
        self.assertIn("R1 PLC 가 끊겼음 · 값이 멈춰 있음", [r["text"] for r in again.rows])


class IO:
    def __init__(self):
        self.d, self.v, self.i = {}, {}, {}

    def get(self, plc, dev):
        return self.d.get((plc, dev), 0)

    def val(self, q):
        return self.v.get(q, 0)

    def info(self, n):
        return self.i.get(n)


class SlowDisk(unittest.TestCase):
    """디스크가 바빠 한 번 적는 데 3초가 걸려도 긴급 정지는 바로 (12/23: 자물쇠를 쥔 채 디스크를 기다려 벨트가 5초 늦게 선 일)"""

    def test_estop(self):
        b = Bench(wants=("ok", "miss"), gap_s=6, tidy=True).start()
        old = keep.write
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            p, h, url = b.panel(Path(d))
            post = lambda path: json.load(urllib.request.urlopen(urllib.request.Request(url + path, data=b"", method="POST", headers={"X-Panel": "1"}), timeout=60))
            m = lambda plc, dev: b.L.m[KEY[plc]].get(dev, 0)
            try:
                self.assertTrue(wait(lambda: all(p.online(n) for n in PL), 10))
                keep.write = lambda *a: (time.sleep(3), old(*a))[1]
                worst = 0.0
                for i in range(6):
                    self.assertTrue(wait(lambda: all(m(n, "M101") for n in PL), 60))
                    p.rack.mark(i % 3 + 1)                       # 선반 칸을 고침 = 기억 파일을 적음
                    p.press("trayP", "시험")
                    t = time.time()
                    self.assertTrue(post("/api/estop")["ok"])
                    self.assertTrue(wait(lambda: not any(m(n, "M101") for n in PL), 10, 0.002))
                    worst = max(worst, time.time() - t)
                    t = time.time()
                    json.load(urllib.request.urlopen(url + "/api/state", timeout=30))
                    self.assertLess(time.time() - t, 0.5, "화면 값이 늦음")
                    self.assertTrue(wait(lambda: not any(r.get("arm") == "wait" for r in p.estop_state()["rows"]), 20))
                    with b.lock:
                        b.L.shelf.update({1: None, 2: None, 3: None})
                    p.rack.empty()
                    self.assertTrue(wait(lambda: post("/api/line/go")["ok"], 20, 0.5), p.estop_state()["need"])
                    self.assertTrue(wait(lambda: not p.ctl.doing and not p.ctl.on, 40), p.estop_state())
                print(f"\n  디스크가 한 번에 3초 걸릴 때 긴급 정지 → 벨트 다섯이 서기까지 가장 늦은 것 {worst * 1000:.0f} ms", end="")
                self.assertLess(worst, 0.6)
            finally:
                keep.write = old
                p.stop()
                b.close()


class Look(unittest.TestCase):
    def setUp(self):
        self.io = IO()
        self.io.d[("vt", "M101")] = 1
        self.w = watch.Watch(self.io, self.io.val, self.io)

    def test_volt_steps(self):
        """팩이 재는 자리(끝단)에 있는 동안: 뒤 센서 X101 은 이미 꺼져 있다"""
        s, d = [], self.io.d
        for ch in ({}, {"M130": 1}, {"M132": 1}, {"X106": 1}, {"D800": 1}, {"M134": 1, "D800": 0}, {"M130": 0, "M132": 0, "M134": 0, "X106": 0, "M136": 1}, {"M136": 0}, {"M130": 1, "M138": 1}):
            d.update({("vt", k): v for k, v in ch.items()})
            s.append(self.w.volt())
        self.assertEqual(s, ["", "in", "down", "meas", "meas", "done", "out", "", "skip"])
        d[("vt", "M101")] = None
        self.assertEqual(self.w.volt(), "off")

    def test_judge(self):
        v, d = self.io.v, self.io.d
        for j, m, want in ((2, 0, "ok"), (3, 1, "rng"), (3, 0, "fng")):
            v["v1.judge_state"] = 1
            self.w.step()
            v["v1.judge_state"], d[("v1", "M529")] = j, m
            self.w.step()
            self.w.step()
            self.assertEqual(self.w.hist["v1"][-1]["r"], want)
        self.assertEqual(len(self.w.hist["v1"]), 3)

    def test_lids(self):
        """카메라가 본 자리. 팔이 가린 동안은 믿지 않고, 집는 순간에는 바로 하나 뺀다"""
        i, v = self.io.i, self.io.v
        see = lambda ok, seat, six=1: i.update(R2={"lids": {"ok": ok, "seat": seat, "six": six}})
        see(True, [1, 1, 1, 1])
        self.w.step()
        self.assertIsNone(self.w.lid)
        self.w.step()
        self.assertEqual((self.w.lid["seat"], self.w.left()), ([1, 1, 1, 1], 4))
        see(False, [0, 0, 0, 1])                               # 팔이 가림
        self.w.step(); self.w.step()
        self.assertEqual(self.w.lid["seat"], [1, 1, 1, 1])
        v["r2.holding"] = 1
        self.w.step()
        self.assertEqual(self.w.lid["seat"], [0, 1, 1, 1])
        v["r1.pack_6p"] = 1
        self.assertEqual(self.w.left(), 1)
        i["R2"] = {"grip": 0}                                  # 옛 긴빠이모듈: 모르면 모른다고 한다
        self.w.step()
        self.assertIsNone(self.w.left())

    def test_save_keeps_old(self):
        """적다가 실패해도 앞 내용이 남고, 디스크가 느려도 부른 쪽은 기다리지 않는다"""
        with tempfile.TemporaryDirectory() as t:
            f, real = Path(t) / "a.json", keep.os.fsync
            keep.save(f, "1")
            self.assertEqual(keep.load(f), "1")

            def full(fd):
                raise OSError(28, "No space left on device")
            keep.os.fsync = full
            try:
                keep.save(f, "2222")
                self.assertTrue(keep.flush())
            finally:
                keep.os.fsync = real
            self.assertEqual(keep.load(f), "1")
            keep.os.fsync = lambda fd: (time.sleep(0.5), real(fd))[1]
            try:
                t0 = time.time()
                for k in range(50):
                    keep.save(f, str(k))
                    keep.add(Path(t) / "b.jsonl", str(k))
                self.assertLess(time.time() - t0, 0.1, "부른 쪽이 디스크를 기다림")
                self.assertEqual(keep.load(f), "49")
                self.assertEqual(keep.load(Path(t) / "b.jsonl").split(), [str(k) for k in range(50)])
                keep.drop(f)
                keep.flush()
                self.assertFalse(f.exists())
            finally:
                keep.os.fsync = real


if __name__ == "__main__":
    unittest.main()
