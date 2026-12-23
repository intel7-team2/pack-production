"""긴급 정지 · 이어서 돌리기 · 처음 상태로 를 실제 래더 다섯 개로 시험한다 (PLC 접속 없음).
    py -3 -m unittest panel.test_line_ctl            빠른 확인 (30번)
    py -3 -m panel.test_line_ctl 400                 아무 순간에나 400번 (여러 코어)
한 번마다: 팩 5개를 섞어 흘리다가 아무 순간에 정지 → 3 ~ 60초 뒤 이어서(또는 처음 상태로) → 모든 팩이 제 상자로 갔는지, 셀 · 뚜껑을 또 넣지 않았는지,
정지한 동안 벨트 · 실린더 · 승강기 · 로봇이 움직이지 않았는지 본다."""
from __future__ import annotations

import collections
import random
import sys
import unittest

from panel import line_ctl, rack
from panel.sim_ladder import KEY, WANT, Line, SimArms, SimIO

ALARM = {"150": ("M304", "M301", "M614"), "140": ("M306", "M518", "M519"), "130": ("M517", "M518", "M519", "M309", "M307", "M308"), "120": ("M313", "M314", "M316"),
         "110": ("M315", "M301", "M450", "M451")}


class Rig:
    def __init__(self, seed: int, link=("R1", "R2", "R3")):
        self.r = random.Random(seed)
        self.L = Line(seed)
        rd = {p: list(dict.fromkeys(ds + (rack.READ if p == "main" else []))) for p, ds in line_ctl.READ.items()}
        wr = {p: dict(d) for p, d in line_ctl.WRITE.items()}
        for d, v in rack.WRITE.items():                        # 서버처럼: 선반이 쓰는 번지도 더한다
            wr["main"][d] = tuple(set(wr["main"].get(d, ()) + v))
        self.io = SimIO(self.L, rd, wr, lag=1 + seed % 4)      # 실제 라인은 읽은 값이 0.1 ~ 0.3초 묵어 있다
        self.arms = SimArms(self.L, link)
        self.ctl = line_ctl.LineCtl(self.io, self.arms, clock=lambda: self.L.t / 10)
        self.ctl.rack = rack.Rack(self.io, None, clock=lambda: self.L.t / 10)
        self.plan: list = []
        self.next_at = 0

    def feed(self, wants) -> None:
        for i, w in enumerate(wants):
            self.plan.append((f"P{len(self.plan) + i}{w}", w))

    def tick(self) -> None:
        L = self.L
        if self.plan and not self.ctl.on and L.t >= self.next_at and L.m["150"].get("M101") and not any(p.zone == "150" for p in L.packs):
            L.add(*self.plan.pop(0))
            self.next_at = L.t + self.r.randint(120, 260)
        L.scan()
        if all(L.shelf.values()) and all(self.ctl.rack.got):  # 사람: 팔레트 선반이 차면 비운다
            self.empty()
        self.io.tick()
        self.arms.tick()
        self.ctl.rack.step(self.ctl.on or bool(self.ctl.doing))
        self.ctl.step()

    def empty(self) -> None:
        self.L.shelf = {1: None, 2: None, 3: None}
        self.ctl.rack.empty()

    def run(self, s: float, until=None) -> bool:
        for _ in range(int(s * 10)):
            self.tick()
            if until and until():
                return True
        return False


def one(seed: int, mode: str = "go", at: float | None = None, times: int = 1, field: bool | None = None, link=("R1", "R2", "R3")) -> dict:
    g = Rig(seed, link)
    r, L, c = g.r, g.L, g.ctl
    L.start()
    wants = [r.choice(("ok", "ok", "ok", "volt", "vis", "miss", "lid")) for _ in range(5)]
    g.feed(wants)
    names = [n for n, _ in g.plan]
    why, holds, removed, kept = "", [], [], 0
    t_end = None
    for k in range(times):
        g.run(at if at is not None and k == 0 else r.uniform(3, 95))
        L.stopped_at = L.t
        c.stop()
        snap = {"D700": L.m["140"].get("D700"), "D710": L.m["130"].get("D710"), "vt": [L.m["120"].get(f"M{n}", 0) for n in range(130, 137)],
                "main": [L.m["110"].get(f"M{n}", 0) for n in (102, 103, 104)], "r1": L.r1["slot"] if L.r1["busy"] else 0, "r2": L.r2["step"] if L.r2["busy"] else 0,
                "r3": L.r3["step"] if L.r3["busy"] else 0, "packs": [(p.name, p.zone, round(p.x, 2)) for p in L.packs], "t": L.t / 10}
        hold = r.uniform(3, 45)
        push = field if field is not None else r.random() < 0.3
        if push:                                             # 누가 현장 시작 버튼을 누름
            g.run(hold / 2)
            for kk, dev in (("150", "X103"), ("140", "X100"), ("130", "X102"), ("120", "X102"), ("110", "X103")):
                L.m[kk][dev] = 1
            g.run(0.4)
            for kk, dev in (("150", "X103"), ("140", "X100"), ("130", "X102"), ("120", "X102"), ("110", "X103")):
                L.m[kk][dev] = 0
            g.run(1.0)
            L.moves.clear()
            if L.err and "움직이는 선반" in L.err[-1]:           # 선반에 반쯤 들어간 팔레트 + 멈춘 사이 현장 시작: 래더가 켜지는 순간 선반을 옮긴다. PC 로는 막을 수 없다 (문서에 적어 둠)
                L.err.pop()
            hold /= 2
        g.run(hold)
        moves = list(L.moves)
        L.stopped_at = None
        L.moves.clear()
        # 사람: 화면이 시키는 것만 치운다
        n = c.need()
        say = n["ask"] + [x["t"] for x in n["bad"]]
        rear, front = any("선반" in t for t in say), any("R3 앞의 빈 팔레트" in t for t in say)
        for p in [p for p in L.packs if p.zone == "110" and p.at_r3 and (p.x > 1.7 and rear or p.x <= 1.7 and p.got and front)]:
            L.packs.remove(p)
        if rear:
            g.empty()
        kept = max(kept, 0 if mode == "reset" else sum(map(bool, L.shelf.values())))
        g.run(0.5)
        if mode == "reset":
            removed += [p.name for p in L.packs]
            L.packs.clear()
            L.r2["grip"] = False
            L.m["130"]["D253"] = 0
            if L.r3["job"] and L.r3["job"]["holding"]:
                L.r3["job"] = None
            L.r3["pack"] = None
            g.run(1.0)
            why = c.reset()
            if why:
                return {"seed": seed, "why": "처음 상태로 거절: " + why, "snap": snap}
            g.run(12, lambda: not c.doing)
            if c.msg:
                return {"seed": seed, "why": "처음 상태로 실패: " + c.msg, "snap": snap}
            left = {p: [d for d in line_ctl.ZERO[p] if L.m[KEY[p]].get(d)] for p in line_ctl.PLCS}
            if any(left.values()):
                return {"seed": seed, "why": f"남은 기억 {left}", "snap": snap}
            g.empty()
        why = c.go()
        if why and "팩 순서를 모름" in why and push:
            return {"seed": seed, "why": "", "snap": snap, "sec": 0, "slip": 1}
        if why:
            return {"seed": seed, "why": "이어서 거절: " + why, "snap": snap}
        t0 = L.t
        g.run(45, lambda: not c.doing)
        holds.append((L.t - t0) / 10)
        if c.msg or c.doing:
            return {"seed": seed, "why": f"이어서 실패: {c.msg or '안 끝남'} {c.steps}", "snap": snap}
    g.run(16, lambda: not c.gen)
    al = []

    def watch():
        for kk, ds in ALARM.items():
            for d in ds:
                if L.m[kk].get(d) and (kk, d) not in al:
                    al.append((kk, d))
        return not g.plan and not L.packs

    g.run(420, watch)
    got = {n: code for n, _, code in L.sorted}
    want = {n: WANT[n.lstrip("P0123456789")] for n in names}
    wrong = [f"{n}→{got[n]}" for n in got if got[n] != want[n]]
    lost = [n for n in names if n not in got and n not in removed]
    bad = []
    if L.err:
        bad.append("로봇: " + " / ".join(L.err))
    if wrong:
        bad.append(f"다른 상자 {wrong}")
    if lost:
        bad.append(f"안 끝남 {lost}")
    if moves:
        bad.append(f"정지 중 움직임 {moves[:3]}")
    if al:
        bad.append(f"알람 {al}")
    return {"seed": seed, "why": " | ".join(bad), "snap": snap, "sec": max(holds), "kept": kept, "where": [(p.name, p.zone, round(p.x, 2)) for p in L.packs]}


class Store:
    """기억 파일 대신"""
    def __init__(self, text=None):
        self.text = text

    def write_text(self, t, encoding=None):
        self.text = t

    def read_text(self, encoding=None):
        return self.text

    def exists(self):
        return self.text is not None

    def unlink(self, missing_ok=False):
        self.text = None


class T(unittest.TestCase):
    def restart_server(self, g, store):
        g.ctl = line_ctl.LineCtl(g.io, g.arms, store=store, clock=lambda: g.L.t / 10)
        g.ctl.rack = rack.Rack(g.io, None, clock=lambda: g.L.t / 10)

    def test_server_restart(self):
        """정지 중에 서버가 꺼졌다 켜져도 이어서 돌린다. 그사이 사람이 라인을 돌려 놓았으면 세우지 않는다"""
        g, st = Rig(5), Store()
        self.restart_server(g, st)
        g.L.start()
        g.feed(["ok", "volt", "ok"])
        g.run(41)
        self.assertFalse(g.ctl.on)
        g.ctl.stop()
        g.run(4)
        self.restart_server(g, st)
        g.run(3)
        self.assertTrue(g.ctl.on)
        self.assertEqual(g.ctl.go(), "")
        self.assertTrue(g.run(20, lambda: not g.ctl.doing and not g.ctl.on), g.ctl.msg)
        self.assertIsNone(st.text)
        self.assertTrue(g.run(300, lambda: not g.plan and not g.L.packs))
        self.assertEqual([(w, c) for _, w, c in g.L.sorted], [("ok", 101), ("volt", 102), ("ok", 101)])
        # 옛 기억 파일이 남아 있고 라인은 도는 중
        g.ctl.stop()
        g.run(2)
        old = st.text
        g.ctl.go()
        g.run(10)
        self.restart_server(g, Store(old))
        g.run(5)
        self.assertFalse(g.ctl.on)
        self.assertEqual([g.L.m[k].get("M101") for k in KEY.values()], [1] * 5, "도는 라인을 세움")
        # 파일 없이 PLC만 정지 중 → 처음 상태로만
        g.ctl.stop()
        g.run(2)
        self.restart_server(g, Store())
        g.run(2)
        self.assertTrue(g.ctl.on)
        self.assertIn("기억이 없음", g.ctl.go())

    def test_reset_with_old_r1(self):
        """R1 관제가 옛 판이면 첫 팩만 셀이 덜 들어가 NG 로 빠지고, 그 뒤는 정상"""
        g = Rig(4)
        g.arms.old = True
        g.L.start()
        g.feed(["ok"])
        self.assertTrue(g.run(60, lambda: g.L.r1["busy"] and g.L.r1["slot"] == 3))
        g.ctl.stop()
        g.run(2)
        g.L.packs.clear()
        g.run(1)
        self.assertEqual(g.ctl.reset(), "")
        self.assertTrue(g.run(10, lambda: g.ctl.fresh), g.ctl.steps)
        self.assertEqual(g.ctl.go(), "")
        self.assertTrue(g.run(10, lambda: not g.ctl.on))
        g.feed(["ok", "ok"])
        self.assertTrue(g.run(200, lambda: len(g.L.sorted) == 2))
        self.assertEqual([c for *_, c in g.L.sorted], [102, 101])

    def test_stop_while_going(self):
        """이어서 돌리는 도중 아무 때나 또 정지 → 서고, 다시 이어서 돌려도 모든 팩이 제 상자로 간다"""
        for i, d in enumerate((0.1, 0.5, 0.9, 1.3, 1.7, 2.1, 2.6, 3.2)):
            g = Rig(60 + i)
            g.L.start()
            g.feed(["ok", "volt", "vis", "ok"])
            g.run(35 + 9 * i)
            for _ in range(3):
                g.ctl.stop()
                g.run(3)
                for p in [p for p in g.L.packs if p.zone == "110" and p.at_r3 and (p.x > 1.7 or p.got)]:
                    g.L.packs.remove(p)
                g.run(0.5)
                g.empty()
                self.assertEqual(g.ctl.go(), "")
                g.run(d)
            g.ctl.stop()
            g.run(1.5)
            self.assertEqual([g.L.m[k].get("M101") for k in KEY.values()], [0] * 5, f"{d}초 뒤 정지가 안 들음")
            self.assertFalse(g.L.r1["busy"] or g.L.r2["busy"] or g.L.r3["busy"])
            g.ctl.stop()                                     # 서 있는데 또 누름
            g.run(1)
            for p in [p for p in g.L.packs if p.zone == "110" and p.at_r3 and (p.x > 1.7 or p.got)]:
                g.L.packs.remove(p)
            g.run(0.5)
            g.empty()
            self.assertEqual(g.ctl.go(), "")
            self.assertTrue(g.run(30, lambda: not g.ctl.on and not g.ctl.doing), g.ctl.msg)
            self.assertTrue(g.run(350, lambda: len(g.L.sorted) == 4), (d, [(p.name, p.zone, p.x) for p in g.L.packs], g.ctl.msg))
            self.assertEqual([(w, c) for _, w, c in g.L.sorted if WANT[w] != c], [], d)
            self.assertEqual(g.L.err, [], d)

    def test_pack_taken(self):
        """멈춘 사이에 스토퍼에 있던 팩을 빼면 이어서 돌리지 않는다"""
        g = Rig(3)
        g.L.start()
        g.feed(["ok"])
        self.assertTrue(g.run(120, lambda: g.L.m["140"].get("D700") == 2))
        g.run(0.5)
        g.ctl.stop()
        g.run(2)
        g.L.packs.clear()
        g.run(1)
        self.assertIn("비전 1 자리 팩이 빠졌음", g.ctl.go())

    def test_no_stop(self):
        g = Rig(1)
        g.L.start()
        g.feed(["ok", "volt", "vis", "miss", "lid"])
        self.assertTrue(g.run(400, lambda: not g.plan and not g.L.packs))
        self.assertEqual([(w, c) for _, w, c in g.L.sorted], [("ok", 101), ("volt", 102), ("vis", 102), ("miss", 103), ("lid", 102)])
        self.assertEqual(g.L.err, [])

    def test_go(self):
        for s in range(15):
            r = one(s, "go")
            self.assertEqual(r["why"], "", r)

    def test_reset(self):
        for s in range(10):
            r = one(s, "reset")
            self.assertEqual(r["why"], "", r)


def _job(a):
    try:
        return a[1], one(*a)
    except Exception as e:  # noqa: BLE001
        import traceback
        return a[1], {"seed": a[0], "why": "예외 " + traceback.format_exc()[-400:], "snap": {}}


if __name__ == "__main__":
    from multiprocessing import Pool
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    modes = sys.argv[2].split(",") if len(sys.argv) > 2 else ["go", "reset"]
    times = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    base = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    c, secs, kept = collections.Counter(), [], 0
    with Pool(4) as p:                                       # 라인 서버와 같은 PC 에서 돌린다: 메모리를 아낀다
        for mode, r in p.imap_unordered(_job, [(base + s, m, None, times) for m in modes for s in range(n)]):
            c[mode, "문제" if r["why"] else "통과"] += 1
            secs.append(r.get("sec", 0))
            kept += bool(r.get("kept"))
            if r["why"] and c[mode, "문제"] <= 12:
                print(mode, r["seed"], r["why"][:600], "\n     ", r["snap"], r.get("where", ""))
    print(dict(c), f"다시 도는 데 최대 {max(secs):.1f}초 · 선반에 팔레트를 둔 채 다시 켠 것 {kept}번")
