"""팔레트 선반 · R3 만 세우기를 실제 래더로 시험한다.  py -3 -m unittest panel.test_rack"""
from __future__ import annotations

import unittest

from panel import line_ctl, rack
from panel.sim_ladder import KEY, Line, SimIO


class Hold:
    """server.py 의 R3 세우기와 같은 규칙: 쉬는 때 M444(로봇 ERROR)를 켠다. 벨트 · 팩 기억은 그대로"""

    def __init__(self, L):
        self.L, self.want, self.since = L, False, 0

    def stop(self):
        self.want = True

    def held(self):
        return bool(self.L.m["110"].get("M444"))

    def go(self):
        self.want = False
        self.L.m["110"]["M444"] = 0
        self.L.m["110"]["M141"] = 1
        self.off = self.L.t + 5

    def tick(self):
        m = self.L.m["110"]
        if getattr(self, "off", 0) and self.L.t >= self.off:
            m["M141"], self.off = 0, 0
        self.since = self.since + 1 if not m.get("M442") and not m.get("M441") else 0
        if self.want and self.since > 4:
            m["M444"], self.want = 1, False


class Rig:
    def __init__(self, seed=1):
        self.L = Line(seed)
        self.hold = Hold(self.L)
        rd = {p: list(ds) for p, ds in line_ctl.READ.items()}
        rd["main"] = list(dict.fromkeys(rd["main"] + rack.READ))
        wr = {p: dict(v) for p, v in line_ctl.WRITE.items()}
        for d, v in rack.WRITE.items():
            wr["main"][d] = tuple(set(wr["main"].get(d, ()) + v))
        self.io = SimIO(self.L, rd, wr)
        self.rack = rack.Rack(self.io, self.hold, clock=lambda: self.L.t / 10)
        self.plan, self.n, self.next_at = 0, 0, 0
        self.L.start()

    def run(self, s, until=None):
        L = self.L
        for _ in range(int(s * 10)):
            if self.plan and L.t >= self.next_at and L.m["150"].get("M101") and not any(p.zone == "150" for p in L.packs):
                L.add(f"P{self.n}", "ok")
                self.n, self.plan, self.next_at = self.n + 1, self.plan - 1, L.t + 170
            L.scan()
            self.io.tick()
            self.hold.tick()
            self.rack.step(False)
            if until and until():
                return True
        return False


class T(unittest.TestCase):
    def test_counts_and_warns(self):
        g = Rig()
        g.plan = 4
        self.assertTrue(g.run(200, lambda: sum(map(bool, g.rack.got)) == 1))
        self.assertEqual([bool(x) for x in g.rack.got], [True, False, False])
        self.assertEqual(g.rack.full(), "")
        self.assertTrue(g.run(200, lambda: all(g.rack.got)))
        self.assertEqual(g.L.err, [])
        self.assertIn("다 찼음", g.rack.full())
        g.run(120)
        self.assertTrue(any("이미 찬 1칸" in e for e in g.L.err), "안 빼면 겹친다 (래더는 멈추지 않는다)")

    def test_take_while_running(self):
        """도는 중에 꺼내기: R3 가 서고, 선반이 올라오고, 다 빼면 제자리로 가서 이어 돈다. 분류 안 된 팩이 지나가지 않는다"""
        for n in (1, 2, 3):
            g = Rig(n)
            g.plan = 7
            self.assertTrue(g.run(260, lambda: sum(map(bool, g.rack.got)) == n))
            self.assertEqual(g.rack.take(), "")
            self.assertTrue(g.run(120, lambda: g.rack.st == "out"), (n, g.rack.st, g.rack.msg, g.rack.transit))
            self.assertEqual((g.rack.at(), g.L.servo["floor"]), (1, 1), "가장 높은 자리(1층)로 올라와야 뺄 수 있다")
            before = dict(g.L.shelf)
            g.run(25)                                    # 사람이 빼는 동안: 선반 · 뒤 벨트가 움직이면 안 된다
            self.assertEqual(g.L.shelf, before, "빼는 동안 팔레트가 들어옴")
            self.assertEqual(g.L.servo["busy"], 0)
            self.assertEqual(g.L.servo["floor"], 1, "빼는 동안 선반이 움직임")
            g.L.shelf.update({1: None, 2: None, 3: None})      # 사람이 다 뺌 → 한 번만 누른다
            self.assertEqual(g.rack.close(), "")
            self.assertEqual(g.rack.got, [None] * 3)
            self.assertTrue(g.run(30, lambda: g.rack.st == "idle"), g.rack.msg)
            self.assertEqual(g.rack.msg, "")
            self.assertEqual(g.L.servo["floor"], 1)

            def tidy():                                  # 그 뒤로는 찰 때마다 뺀다
                if all(g.rack.got):
                    g.rack.empty()
                    g.L.shelf.update({1: None, 2: None, 3: None})
                return len(g.L.sorted) == 7
            self.assertTrue(g.run(400, tidy), (n, len(g.L.sorted), [(p.name, p.zone, round(p.x, 2)) for p in g.L.packs]))
            self.assertEqual({c for *_, c in g.L.sorted}, {101})
            self.assertEqual(g.L.err, [], n)

    def test_take_stopped(self):
        """라인이 서 있을 때는 1층 버튼(M606)으로. 세어 둔 수가 틀려 화면에 비었다고 나와도 올라온다 · 안 뺀 칸은 남긴다"""
        g = Rig()
        g.plan = 2
        self.assertTrue(g.run(260, lambda: sum(map(bool, g.rack.got)) == 2 and not g.L.packs))
        for k in KEY.values():
            g.L.m[k]["M101"] = 0
        g.run(3)
        g.L.servo.update(floor=3)
        got, g.rack.got = g.rack.got, [None] * 3
        g.run(1)
        self.assertEqual(g.rack.take(), "")
        self.assertTrue(g.run(20, lambda: g.rack.st == "out"), g.rack.msg)
        self.assertEqual(g.L.servo["floor"], 1)
        self.assertEqual([g.L.m["110"].get(d, 0) for d in ("M605", "M606", "M607")], [0, 0, 0])
        g.rack.got = got
        g.rack.close("2")
        self.assertEqual([bool(x) for x in g.rack.got], [False, True, False])
        self.assertTrue(g.run(5, lambda: g.rack.st == "idle"))

    def test_hold_keeps_pack(self):
        """R3 를 M444 로 세우면 팩이 스토퍼에서 기다린다. 공정 정지(M280 → READY 꺼짐)였다면 5초 뒤 그냥 지나간다"""
        for ready, want in ((1, True), (0, False)):
            g = Rig(2)
            g.plan = 1
            self.assertTrue(g.run(200, lambda: any(p.zone == "110" and p.x < 0.5 for p in g.L.packs)))
            if ready:
                g.hold.stop()
            else:
                g.L.m["110"]["M440"] = 0
                g.L.r3["err"] = True
            g.run(30)
            self.assertEqual(any(p.zone == "110" and abs(p.x - 1.48) < 0.1 for p in g.L.packs), want, f"READY={ready}")
            self.assertEqual(g.L.sorted, [])
            if ready:                                    # 풀면 그 팩을 제 상자에
                self.assertEqual((g.L.m["110"].get("M101"), g.L.m["110"].get("M102")), (1, 1), "세워 두는 사이 벨트가 서거나 팩을 잊음")
                g.hold.go()
                self.assertTrue(g.run(60, lambda: g.L.sorted))
                self.assertEqual([c for *_, c in g.L.sorted], [101])

    def test_m300_forgets_pack(self):
        """왜 M300 으로 R3 를 잡으면 안 되나 (12/22 19:42 래더): 벨트가 서고 팩 기억이 지워진다"""
        g = Rig(2)
        g.plan = 1
        self.assertTrue(g.run(200, lambda: g.L.m["110"].get("M102")))
        g.L.m["110"]["M300"] = 1
        g.run(1)
        self.assertEqual((g.L.m["110"].get("M101"), g.L.m["110"].get("M102")), (0, 0))


if __name__ == "__main__":
    unittest.main()
