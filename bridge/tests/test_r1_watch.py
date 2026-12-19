"""R1's screen (ROBOT/r1_watch.py) must not change what the robot program does.
python -m unittest bridge.tests.test_r1_watch -v   (no PLC, robot or camera needed)"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ROBOT"))
import r1_qr  # noqa: E402
import r1_qr_plc as r1  # noqa: E402
import r1_watch  # noqa: E402
from common import FakeRobot, StationError  # noqa: E402

META = {"qr_drop": 2, "conn": {}}


class Robot(FakeRobot):
    """Writes down every command; the collision comes at move number `fail_at`."""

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


class Camera:
    """Second cell cannot be read the first time (put back, next cell)."""
    n = 0

    def read(self, timeout=None, keep_on=None):
        self.n += 1
        return None if self.n in (2, 3) else f"Q{self.n}"


def drive(watch=None, fail_at=None, cycles=2):
    calls = []
    plc = r1.make_fake_plc()
    ladder = plc.on_set

    def on_set(p, dev, v):
        calls.append(("plc", dev, v))
        ladder(p, dev, v)
        if dev == "M404" and v:                       # the operator presses RESUME on the HMI
            p.mem.update({"M203": 1, "M228": 1})
        if dev == "M404" and not v:
            p.mem.update({"M203": 0, "M228": 0})
    plc.on_set = on_set
    robot, cam = Robot(calls, fail_at), Camera()
    if watch:
        plc = r1_watch.TapPLC(plc, watch)
    with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(r1_qr, GRIP_TIME=0, QR_WAIT=0, LOG_FILE=Path(tmp) / "a"), \
            mock.patch.multiple(r1, EVENT_FILE=Path(tmp) / "b", STATE_FILE=Path(tmp) / "c"):
        out = io.StringIO()
        with redirect_stdout(r1_watch.TapOut(out, watch) if watch else out):
            st = r1.R1QRStation(plc, robot, cam, 1.0, {"yellow": 1, "blue": 1})
            if watch:
                watch.attach(st, cam, r1_qr.QR_ROI)
            st.run(cycles)
    return calls, out.getvalue()


class SameCommandsTest(unittest.TestCase):
    def test_screen_on_changes_nothing(self):
        for fail_at in (None, 3, 20):
            with self.subTest(fail_at=fail_at):
                w = r1_watch.Watch(META)
                self.assertEqual(drive(None, fail_at), drive(w, fail_at))
                self.assertGreater(w.seq, 50)
                if fail_at == 20:                     # stopped after cell A, resumed: its code is still there
                    self.assertTrue(any(x["x"] == "M404 = 1" for x in w.ev))

    def test_screen_with_every_hook_broken_changes_nothing(self):
        class Broken(r1_watch.Watch):
            def log(self, *a):
                raise RuntimeError("broken screen")
            on_print = on_plc = on_pick = on_scan = on_scanned = on_placed = on_put_back = on_cycle = set_phase = on_grip = log
        self.assertEqual(drive(None, 20), drive(Broken(META), 20))

    def test_resume_keeps_the_cells_already_placed(self):
        w = r1_watch.Watch(META)
        w.slots, w.housing = {1: {"done": True, "code": "Q1"}, 2: {"code": None}}, 1
        w.on_cycle(2)
        self.assertEqual((w.slots, w.housing), ({1: {"done": True, "code": "Q1"}}, 1))
        w.on_cycle(1)
        self.assertEqual((w.slots, w.housing), ({}, 2))

    def test_what_the_page_gets(self):
        w = r1_watch.Watch(META)
        drive(w, cycles=1)
        s = w.snapshot(0)
        self.assertEqual([s["slots"][k]["code"] for k in "1234"], ["Q1", "Q4", "Q5", "Q6"])
        self.assertEqual(s["slots"]["2"]["tries"], 2)
        self.assertEqual((s["failed"], s["next"], s["housing"]), ({"yellow": [], "blue": [1]}, {"yellow": 3, "blue": 4}, 1))
        self.assertTrue(s["t1"] and s["phase"] == "")
        json.dumps(s)


class TapsTest(unittest.TestCase):
    def test_results_and_errors_pass_through(self):
        class Indy:
            def get_robot_data(self, fail=False):
                if fail:
                    raise ConnectionError("gone")
                return {"q": [1] * 6, "p": [2] * 6, "op_state": 5}
        w, indy = r1_watch.Watch(META), Indy()
        r1_watch.tap(indy, "get_robot_data", None, w.on_robot, w.on_robot_fail)
        self.assertEqual(indy.get_robot_data()["op_state"], 5)
        self.assertEqual(w.robot["q"], [1.0] * 6)
        with self.assertRaises(ConnectionError):
            indy.get_robot_data(fail=True)
        self.assertEqual(w.robot["op"], -1)

    def test_server_is_read_only_and_a_taken_port_is_an_error_not_a_second_listener(self):
        w = r1_watch.Watch(META)
        w.serve(18781)
        with self.assertRaises(OSError):
            w.serve(18781)
        with urllib.request.urlopen("http://127.0.0.1:18781/api/state?since=0", timeout=5) as r:
            self.assertEqual(json.load(r)["slot"], 0)
        for bad in (urllib.request.Request("http://127.0.0.1:18781/api/state", data=b"{}"),
                    "http://127.0.0.1:18781/static/..%2fr1_qr.py", "http://127.0.0.1:18781/static/../r1_qr.py"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(bad, timeout=5)


if __name__ == "__main__":
    unittest.main()
