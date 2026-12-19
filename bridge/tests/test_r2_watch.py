"""R2's screen (ROBOT/r2_watch.py) must not change what r2.py and r2_topplace.py do.
python -m unittest bridge.tests.test_r2_watch -v   (no PLC or robot needed)"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ROBOT"))
import r2  # noqa: E402
import r2_topplace as top  # noqa: E402
import r2_watch  # noqa: E402
from common import FakeRobot, StationError  # noqa: E402
from robot_watch import TapOut  # noqa: E402


class Robot(FakeRobot):
    def __init__(self, calls, fail_at=None):
        self.calls, self.fail_at, self.n = calls, fail_at, 0

    def move_l(self, pose, speed):
        self.n += 1
        self.calls.append(("move", tuple(pose), speed))
        if self.n == self.fail_at:
            raise StationError(9, "collision")
        self.last = tuple(pose)

    move_j = move_l

    def grip(self, close):
        self.calls.append(("grip", close))


def broken(cls):
    def boom(*a, **k):
        raise RuntimeError("broken screen")
    names = ("log", "on_plc", "on_print", "on_grip", "on_move", "on_held", "at_pick", "on_cycle", "on_cycle_end", "set_step")
    return type("Broken", (cls,), {n: boom for n in names})


def drive(cls=None, fail_at=None, judge=1, mag=20, cycles=2):
    """Two housings; after an error the operator presses RESUME (M255)."""
    calls = []
    plc, linked = r2.make_fake_plc()
    plc.mem.update({r2.V1_JUDGE: judge, r2.MAG_CNT: mag})
    ladder = plc.on_set

    def on_set(p, dev, v):
        calls.append(("plc", dev, v))
        ladder(p, dev, v)
        if dev == r2.HS["ERROR"]:
            p.mem.update({"M244": v, "M255": v})
            p.mem[r2.HS["START"]] = 0 if v else 1
            if v and p.mem[r2.MAG_CNT] == 0:
                p.mem[r2.MAG_CNT] = 5
    plc.on_set = on_set
    robot, w, snaps = linked(plc, Robot(calls, fail_at)), None, []
    if cls:
        with mock.patch.object(r2_watch, "Watch", cls), mock.patch.object(cls, "go", lambda self, port, p: r2_watch.TapPLC(p, self)):
            w, plc = r2_watch.start(plc, 0, r2, {"speed": 1})
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(r2, GRIP_TIME=0, LOG_FILE=Path(tmp) / "a"), \
            redirect_stdout(TapOut(out, w) if w else out):
        st = r2.R2(plc, robot, r2.HS, r2.HOME)
        if w:
            w.attach(st)
            real = plc._real.on_set

            def spy(p, dev, v):
                real(p, dev, v)
                if dev == r2.HS["DONE"] and v:
                    snaps.append(w.snapshot(0))
            plc._real.on_set = spy
        st.run(cycles)
    return calls, out.getvalue(), snaps


def drive_top(cls=None, fail_at=None):
    calls, out = [], io.StringIO()
    job = top.TopPlace(Robot(calls, fail_at), 1.0)
    w = cls and cls({"script": "r2_topplace.py", "dev": {}, "conn": {}, "picks": r2_watch.lid_box(top.PICK)})
    with mock.patch.object(top, "GRIP_TIME", 0), redirect_stdout(TapOut(out, w) if w else out):
        if w:
            w.attach_top(job, top, 2)
        try:
            job.cycle()
            job.cycle()
            mid = w and w.snapshot(0)
            job.move_joint("HOME", top.HOME)
        except StationError as e:
            return calls, str(e), w
    return calls, out.getvalue(), (mid, w.snapshot(0)) if w else None


class SameCommandsTest(unittest.TestCase):
    def test_screen_on_off_or_broken(self):
        for kw in ({}, {"fail_at": 3}, {"fail_at": 7}, {"fail_at": 9}, {"judge": 2}, {"mag": 0}, {"mag": 1}):
            with self.subTest(**kw):
                off = drive(**kw)[:2]
                self.assertEqual(off, drive(r2_watch.Watch, **kw)[:2])
                self.assertEqual(off, drive(broken(r2_watch.Watch), **kw)[:2])

    def test_topplace_on_off_or_broken(self):
        for fail_at in (None, 4):
            off = drive_top(None, fail_at)[:2]
            self.assertEqual(off, drive_top(r2_watch.Watch, fail_at)[:2])
            self.assertEqual(off, drive_top(broken(r2_watch.Watch), fail_at)[:2])


class PageTest(unittest.TestCase):
    def test_lid_on(self):
        s = drive(r2_watch.Watch)[2][0]
        self.assertEqual((s["count"], s["placed"], s["held"], s["result"]), (1, True, False, 1))
        self.assertEqual(sorted(s["times"]), list("123456"))
        self.assertTrue(all(t[1] for t in s["times"].values()) and s["t1"])
        self.assertEqual((s["seen"][r2.V1_JUDGE], s["seen"][r2.SEAT]), (1, 1))
        json.dumps(s)

    def test_vision_ng_has_no_lid(self):
        s = drive(r2_watch.Watch, judge=2)[2][0]
        self.assertEqual((s["placed"], s["result"], sorted(s["times"])), (False, 2, ["1", "2", "6"]))

    def test_resume_holding_the_lid_is_the_same_housing(self):
        s = drive(r2_watch.Watch, fail_at=6)[2][0]
        self.assertEqual((s["count"], s["placed"], s["error"]), (1, True, ""))

    def test_lid_box(self):
        self.assertEqual([p[:2] for p in r2_watch.lid_box((224, -302, 213))], [(224, -302), (344, -302), (224, -447), (344, -447)])
        w = r2_watch.Watch({"dev": {}, "picks": r2_watch.lid_box((224, -302, 213))})
        taken = []
        for x, y in ((224, -302), (346, -300), (224, -447), (343, -447), (224, -302)):
            w.step = r2_watch.PICK
            w.at_pick((x, y, 263))
            w.on_held(True)
            taken.append(sorted(w.taken))
            w.on_held(False)
        self.assertEqual(taken, [[1], [1, 2], [1, 2, 3], [1, 2, 3, 4], [1]])

    def test_topplace_steps(self):
        mid, end = drive_top(r2_watch.Watch)[2]
        self.assertEqual((mid["count"], mid["placed"], mid["step"], sorted(mid["times"])), (2, True, 0, ["3", "4", "5"]))
        self.assertEqual((end["step"], sorted(end["times"]), bool(end["t1"])), (0, ["3", "4", "5", "6"], True))


if __name__ == "__main__":
    unittest.main()
