"""리워크를 실제 래더 다섯 개로 끝까지 (PLC 접속 없음): 셀 하나 빠진 팩 → R-NG 상자 → 리워크 시작 → 거꾸로 → R1 이 그 칸만 → 다시 검사 → OK 상자."""
import tempfile
import unittest
from pathlib import Path

from panel import keep, line_ctl, rack, rework
from panel.sim_ladder import Line, SimArms, SimIO


class Arms:
    """긴빠이모듈 대신: R1 관제의 리워크 정보 · 답"""
    def __init__(self, L):
        self.L, self.sent = L, []

    def info(self, r):
        w, s = self.L.rw, self.L.r1
        return {"rework": {"ask": w["ask"], "same": False, "hint": None, "out": 0, "back": w["back"], "kind": w["kind"], "fill": [w["fill"]] if w["fill"] else []}} if r == "R1" else None

    def ask(self, r, act):
        self.sent.append((r, act))
        n = act[5:]
        self.L.rw.update(ask="", fill=0 if n == "new" else int(n), back=n != "new")
        self.L.r1["err"] = False
        self.L.m["150"].update(M404=0, D400=0)
        return {"done": True, "ok": True, "msg": ""}


class T(unittest.TestCase):
    def setUp(self):
        self.L = Line(3)
        self.arms = Arms(self.L)
        rd = {p: list(dict.fromkeys(ds + (rework.READ if p == "main" else []))) for p, ds in line_ctl.READ.items()}
        self.io = SimIO(self.L, rd, {"main": rework.WRITE}, lag=2)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(keep.flush)                           # 적는 일은 따로 도는 줄이 한다: 다 적은 뒤에 폴더를 지운다
        self.rw = rework.Rework(self.io, self.arms, Path(self.tmp.name) / "rework.json", clock=lambda: self.L.t / 10)
        self.seen = []
        self.L.start()

    def run_(self, s, until=None):
        for _ in range(int(s * 10)):
            self.L.scan()
            self.io.tick()
            self.rw.step()
            if not self.seen or self.seen[-1] != self.rw.st:
                self.seen.append(self.rw.st)
            if until and until():
                return True
        return False

    def one_rng(self):
        self.L.add("P0", "miss")
        self.assertTrue(self.run_(200, lambda: self.L.sorted and not self.L.packs))
        self.assertEqual(self.L.sorted[-1][2], 103)
        self.run_(3)

    def test_ask(self):
        """R1 이 빈 칸을 모름 → 묻고, 고른 칸 하나만 채운다"""
        self.assertIn("R-NG 상자가 비었음", self.rw.start())
        self.one_rng()
        self.assertEqual(self.rw.start(), "", [c for c in self.rw.conds() if not c["ok"]])
        self.assertIn("리워크 중" if self.rw.st != "idle" else "보내는 중", self.rw.start() or "")
        self.assertTrue(self.run_(120, lambda: self.rw.st == "ask"), (self.seen, self.rw.msg))
        self.assertEqual(self.rw.fill("1-3"), "칸이 잘못됨")
        self.assertEqual(self.rw.fill("2"), "")
        self.assertTrue(self.run_(240, lambda: self.rw.hist), (self.seen, self.rw.msg, [(p.name, p.zone, p.x) for p in self.L.packs], self.L.err))
        self.assertEqual((self.rw.hist[-1]["fill"], self.rw.hist[-1]["v1"], self.rw.hist[-1]["res"]), ([2], "OK", "OK"))
        self.assertEqual([x for x in self.seen if x != "r1"], ["idle", "pull", "back", "ask", "fill", "check", "idle"])
        self.assertEqual(self.L.err, [])
        self.assertEqual([c for *_, c in self.L.sorted], [103, 101])
        self.assertEqual(self.arms.sent, [("R1", "fill-2")])
        self.assertEqual(self.L.m["110"].get("M285"), 0)

    def test_known_and_auto(self):
        """허브가 빈 칸을 앎 + 자동: 사람이 누르지 않아도 끝까지"""
        self.one_rng()
        self.L.rw["hint"] = 2
        self.L.m["110"]["M285"] = 1                             # 12/22 실제 라인처럼 요청 비트가 켜진 채 남아 있어도
        self.rw.auto(True)
        self.assertTrue(self.run_(300, lambda: self.rw.hist), (self.seen, self.rw.msg))
        self.assertEqual(self.rw.hist[-1]["res"], "OK")
        self.assertNotIn("ask", self.seen)
        self.assertEqual(self.L.err, [])
        self.rw.auto(False)

    def test_done_missed(self):
        """12/23 실물: R1 의 완료 신호가 짧아 서버가 못 읽어도 '멈췄음' 이라고 하지 않고 끝까지 따라간다. 넣다가 에러로 섰을 때 하우징을 빼면 그때는 알린다"""
        self.one_rng()
        self.L.rw["hint"] = 2
        real = self.io.get
        self.io.get = lambda p, d: 0 if d == "M403" else real(p, d)
        self.assertEqual(self.rw.start(), "")
        self.assertTrue(self.run_(300, lambda: self.rw.hist), (self.seen, self.rw.msg))
        self.assertNotIn("fail", self.seen)
        self.assertEqual((self.rw.hist[-1]["fill"], self.rw.hist[-1]["v1"], self.rw.hist[-1]["res"]), ([2], "OK", "OK"))
        self.L.sorted.clear()
        self.one_rng()
        self.L.rw["hint"] = 2
        self.assertEqual(self.rw.start(), "")
        self.assertTrue(self.run_(120, lambda: self.rw.st == "fill"), self.seen)
        self.L.r1.update(busy=False, err=True)
        self.L.m["150"].update(M402=0, M404=1, D400=1)
        self.run_(1)
        self.L.packs.clear()
        self.L.m["150"]["M202"] = 0
        self.assertTrue(self.run_(20, lambda: self.rw.st == "fail"), (self.seen, self.rw.st))
        self.assertIn("하우징이 빠졌음", self.rw.msg)

    def test_stuck_bit(self):
        self.L.m["110"]["M285"] = 1
        self.one_rng()
        self.L.rw["hint"] = 2
        self.assertEqual(self.rw.st, "idle")
        self.assertEqual(self.rw.start(), "")
        self.assertTrue(self.run_(5, lambda: self.rw.st == "pull"), self.rw.msg)

    def test_not_empty(self):
        """라인에 다른 팩이 있으면 시작하지 않고 어디인지 알려 준다"""
        self.one_rng()
        self.L.add("P1", "ok")
        self.assertTrue(self.run_(60, lambda: self.L.m["150"].get("X101")))
        self.run_(0.5)
        self.assertIn("R1 자리에 하우징 있음", self.rw.start())

    def test_stop_in_back(self):
        """거꾸로 도는 중에 라인이 서면 '멈춤' 을 알리고, 하우징을 빼면 실패로 끝난다"""
        self.one_rng()
        self.rw.start()
        self.assertTrue(self.run_(60, lambda: self.rw.st == "back"))
        self.run_(1)
        for k in ("150", "140", "130", "120", "110"):
            self.L.m[k]["M101"] = 0
        self.run_(4)
        self.assertEqual((self.rw.st, self.rw.msg), ("back", "라인이 서서 멈춤"))
        self.L.packs.clear()
        self.L.start()
        self.run_(5)
        self.assertEqual(self.rw.st, "fail")
        self.rw.clear()
        self.assertEqual(self.rw.st, "idle")

    def test_estop_in_back(self):
        """거꾸로 도는 중에 화면의 긴급 정지 → 팩을 빼고 이어서 → 라인은 다시 돌고, 리워크는 되살아나지 않는다"""
        self.one_rng()
        self.L.add("P9", "ok")                                  # 정지한 뒤에도 다음 팩이 제대로 가는지 보려고
        self.L.packs.pop()
        rd = {p: list(dict.fromkeys(ds + (rework.READ + rack.READ if p == "main" else []))) for p, ds in line_ctl.READ.items()}
        wr = {p: dict(v) for p, v in line_ctl.WRITE.items()}
        wr["main"].update(rework.WRITE)
        self.io = SimIO(self.L, rd, wr, lag=2)
        self.rw.io, arms = self.io, SimArms(self.L)
        ctl = line_ctl.LineCtl(self.io, arms, clock=lambda: self.L.t / 10)
        ctl.rack = rack.Rack(self.io, None, clock=lambda: self.L.t / 10)

        def go(s, until=None):
            for _ in range(int(s * 10)):
                self.run_(0.1)
                arms.tick()
                ctl.step()
                if until and until():
                    return True
            return False
        go(1)
        self.assertEqual(self.rw.start(), "")
        self.assertTrue(go(60, lambda: self.rw.st == "back"))
        go(3)
        ctl.stop()
        go(4)
        x = self.L.packs[0].x
        go(3)
        self.assertEqual(self.L.packs[0].x, x, "정지 중에 벨트가 돎")
        self.assertIn("리워크하던 팩을 벨트에서 뺐음", ctl.need()["ask"])
        self.L.packs.clear()
        self.L.shelf = {1: None, 2: None, 3: None}
        self.assertEqual(ctl.go(), "")
        self.assertTrue(go(30, lambda: not ctl.on and not ctl.doing), (ctl.msg, ctl.steps))
        go(4)
        m = self.L.m["110"]
        self.assertEqual((m.get("M470"), m.get("M471"), m.get("D312"), self.rw.st), (0, 0, 0, "fail"))
        self.L.rw.update(back=False, ask="")
        self.L.add("P5", "ok")
        self.assertTrue(go(200, lambda: len(self.L.sorted) == 2), (self.L.err, [(p.name, p.zone, p.x) for p in self.L.packs], ctl.msg))
        self.assertEqual((self.L.sorted[-1][2], self.L.err), (101, []))

    def test_empty_box(self):
        """R3 가 '상자가 비었다'(코드 6) 고 하면 까닭을 보인다"""
        self.one_rng()
        self.L.rng.clear()
        self.rw.start()
        self.assertTrue(self.run_(30, lambda: self.rw.st == "fail"), self.seen)
        self.assertIn("비어 있다", self.rw.msg)


if __name__ == "__main__":
    unittest.main()
