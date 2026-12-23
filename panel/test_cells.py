"""R1 이 셀을 넣는 그림: 한 칸씩, 마지막 셀까지, 6P 도 여섯 칸 다 (12/22). 실제 래더로.  py -3 -m unittest panel.test_cells"""
from __future__ import annotations

import unittest

from panel.cells import READ, Cells
from panel.sim_ladder import KEY, Line, SimIO


class Rig:
    def __init__(self, six=False, home=30):
        self.L = Line(3)
        self.L.r1_time, self.L.r1_home = 12, home
        if six:
            self.L.m["150"].update(M612=0, M613=1)
        self.io = SimIO(self.L, {"r1": list(READ)}, {})
        self.back = None
        self.c = Cells(self.io, lambda: self.back, clock=lambda: self.L.t / 10)
        self.L.start()
        self.seen: list[tuple] = []                      # (화면에 보이는 칸들, 전 방법으로 센 수, 하우징이 R1 자리에 있나)

    def run(self, s, until=None):
        m = self.L.m["150"]
        for _ in range(int(s * 10)):
            self.L.scan()
            self.io.tick()
            self.c.step()
            here = bool(m.get("X101") or m.get("M402"))
            self.seen.append((tuple(self.c.state()["in"]), max(0, min(4 if not m.get("M613") else 6, (m.get("D152") or 1) - 1)), here))
            if until and until():
                return True
        return False

    def pack(self, name):
        """하우징 하나를 올려 R1 자리를 떠날 때까지 화면에 보인 것"""
        self.seen.clear()
        self.L.add(name, "ok")
        assert self.run(20, lambda: self.L.m["150"].get("X101"))
        assert self.run(60, lambda: not self.L.m["150"].get("X101") and not self.L.m["150"].get("M402")), "R1 자리를 안 떠남"
        return [x for x in self.seen if x[2]]


class T(unittest.TestCase):
    def test_every_cell(self):
        for six, n in ((False, 4), (True, 6)):
            g = Rig(six)
            for name in ("A", "B", "C"):
                rows = g.pack(name)
                steps = [k for i, k in enumerate(r[0] for r in rows) if i == 0 or k != rows[i - 1][0]]
                self.assertEqual(steps, [tuple([1] * k + [0] * (n - k)) for k in range(n + 1)], f"{n}P {name}: 한 칸씩 차지 않음")
                full, old = sum(sum(r[0]) == n for r in rows) / 10, sum(r[1] == n for r in rows) / 10
                self.assertGreater(full, 3.0, "마지막 셀이 잠깐만 보임")
                if name == "B":
                    print(f"\n  {n}P: 다 찬 그림이 보인 시간 {full:.1f}초 (전 방법 {old:.1f}초), 전 방법으로 보인 수 {sorted({r[1] for r in rows})}")
                g.run(12)
            self.assertEqual(g.L.err, [])

    def test_now(self):
        """지금 넣는 칸: 6P 의 5 · 6번째도 제 칸"""
        g = Rig(True)
        g.L.add("A", "ok")
        now = []
        g.run(60, lambda: now.append(g.c.state()["now"]) or sum(g.c.state()["in"]) == 6)
        self.assertEqual([x for x in dict.fromkeys(now) if x], [1, 2, 3, 4, 5, 6])

    def test_refeed(self):
        """리워크로 돌아온 하우징: 빈 칸만 비어 있다. R1 관제가 알려 주든 (긴빠이모듈 v4.2), 모르든"""
        for tell in (True, False):
            g = Rig()
            g.pack("A")
            g.run(12)
            g.L.rw.update(back=True, hint=3)
            g.back = [3] if tell else None
            g.L.add("B", "ok")
            p = g.L.packs[-1]
            p.cells, p.hole = 3, 3
            self.assertTrue(g.run(20, lambda: g.L.r1["busy"] and g.L.r1["left"] < 6))
            self.assertEqual(g.c.state(), {"of": 4, "in": [1, 1, 0, 1], "now": 3}, tell)
            self.assertTrue(g.run(20, lambda: sum(g.c.state()["in"]) == 4), tell)
            self.assertEqual(g.L.err, [])

    def test_stop_and_server_restart(self):
        """바로 정지했다 이어서 해도 줄지 않고, 도중에 서버를 켜도 지금 칸 앞까지는 찬 것으로 보인다. 하우징을 빼면 빈다"""
        g = Rig(True)
        g.L.add("A", "ok")
        self.assertTrue(g.run(60, lambda: g.L.r1["slot"] == 5 and g.L.r1["left"] < 6))
        self.assertEqual(g.c.state()["in"], [1, 1, 1, 1, 0, 0])
        g.L.r1["halt"] = True
        g.run(3)
        self.assertEqual(g.c.state(), {"of": 6, "in": [1, 1, 1, 1, 0, 0], "now": 5})
        g.c = Cells(g.io, clock=lambda: g.L.t / 10)             # 서버를 껐다 켬
        g.L.r1.update(halt=False, err=False)
        g.L.m["150"].update(M404=0)
        self.assertTrue(g.run(10, lambda: g.L.r1["busy"]))
        g.run(0.5)
        self.assertEqual(g.c.state()["in"], [1, 1, 1, 1, 0, 0])
        self.assertTrue(g.run(30, lambda: sum(g.c.state()["in"]) == 6))
        g.run(10)
        g.L.packs.clear()
        g.run(3)
        self.assertEqual(sum(g.c.state()["in"]), 0)


if __name__ == "__main__":
    unittest.main()
