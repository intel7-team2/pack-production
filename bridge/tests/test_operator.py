"""Operator buttons: what the robots do with them (ROBOT/common.py) and what the hub records. No PLC or robot needed."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ROBOT"))
import common  # noqa: E402

from bridge.collect import Collector, alarm_devices  # noqa: E402
from bridge.tests.test_bridge import MemLine, small_cfg  # noqa: E402

HS = dict(READY="M400", START="M401", BUSY="M402", DONE="M403", ERROR="M404", CODE="D400")


class Robot(common.FakeRobot):
    def ok(self):
        return True


class ButtonStation(common.Station):
    perm = "M203"
    always = ("M220",)

    def __init__(self, plc):
        super().__init__(plc, Robot(), HS, [0] * 6)
        self.did, self.told = [], []

    def buttons(self):
        return {"M220": lambda: self.did.append("tray"), "M227": lambda: self.did.append("home"),
                "M228": self.bad}

    def bad(self):
        raise common.StationError(9, "no")

    def on_button(self, dev, result, reason=""):
        self.told.append((dev, result))


class StationButtonTest(unittest.TestCase):
    def setUp(self):
        self.plc = common.FakePLC()
        self.s = ButtonStation(self.plc)

    def press(self, dev):
        self.plc.mem[dev] = 1
        self.s.manual()

    def test_tray_confirm_works_without_manual_permission_and_motion_does_not(self):
        self.s.manual()
        self.press("M220")
        self.press("M227")
        self.assertEqual(self.s.did, ["tray"])
        self.assertEqual(self.s.told, [("M220", "done"), ("M227", "blocked")])

    def test_motion_works_with_permission_and_a_failure_is_told(self):
        self.s.manual()
        self.plc.mem["M203"] = 1
        self.press("M227")
        self.press("M228")
        self.assertEqual(self.s.did, ["home"])
        self.assertEqual(self.s.told, [("M227", "done"), ("M228", "failed")])

    def test_held_button_acts_once_and_is_switched_off_after_the_hub_could_see_it(self):
        with mock.patch.object(common.time, "time") as now:
            now.return_value = 100.0
            self.s.manual()
            self.press("M220")
            now.return_value = 100.2
            self.s.manual()
            self.assertEqual(self.plc.mem["M220"], 1)
            now.return_value = 100.7
            self.s.manual()
            self.assertEqual(self.plc.mem["M220"], 0)
            self.s.manual()
            self.press("M220")
        self.assertEqual(self.s.did, ["tray", "tray"])

    def test_pressed_before_start_confirm_counts_but_motion_is_refused(self):
        self.plc.mem.update(M220=1, M227=1, M203=1)
        self.s.manual()
        self.assertEqual(self.s.did, ["tray"])
        self.assertIn(("M227", "blocked"), self.s.told)


    def test_pressed_during_a_cycle_or_estop_is_refused_even_if_permission_comes_on(self):
        self.s.manual()
        self.plc.mem.update(M220=1, M227=1)                # set-bits pressed while the arm moved
        self.s.drop_stale()
        self.plc.mem["M203"] = 1                           # the error turns permission on
        self.s.manual()
        self.assertEqual(self.s.did, [])
        self.assertEqual(self.s.told, [("M220", "blocked"), ("M227", "blocked")])
        self.plc.mem["M227"] = 0
        self.s.manual()
        self.press("M227")                                 # pressed again: now it counts
        self.assertEqual(self.s.did, ["home"])

    def test_a_press_before_the_error_is_dropped_and_one_after_it_counts(self):
        def cycle(start):
            self.plc.mem["M227"] = 1
            raise common.StationError(1, "grip")

        def ladder(plc, dev, value):
            if dev == "M404" and value:
                plc.mem.update(M401=0, M203=1, M220=1)     # error lamp on, START off, operator confirms the tray
        self.s.run_dev, self.s.cycle, self.plc.on_set = None, cycle, ladder
        self.plc.mem["M401"] = 1
        self.s.run(max_cycles=1)
        self.s.manual()
        self.assertEqual(self.s.did, ["tray"])
        self.assertIn(("M227", "blocked"), self.s.told)

    def test_the_main_loop_drops_presses_made_in_the_cycle_and_in_the_estop(self):
        def cycle(start):
            self.plc.mem.update(M227=1, M401=0)
            return 1
        self.s.run_dev, self.s.cycle = None, cycle
        self.plc.mem.update(M401=1, M203=1)
        self.s.run(max_cycles=1)
        self.s.manual()
        self.assertEqual((self.s.did, self.s.told), ([], [("M227", "blocked")]))

        self.s.prev, self.s.told = {"M227": False}, []
        self.plc.mem.update(M300=1, M227=0, M401=0)

        def release(_):                                    # someone presses during the E-stop, then it is released
            if self.plc.mem.get("M300"):
                self.plc.mem.update(M227=1, M300=0)
            else:
                raise KeyboardInterrupt
        with mock.patch.object(common.time, "sleep", release):
            self.s.run()
        self.assertEqual((self.s.did, self.s.told), ([], [("M227", "blocked")]))

    def test_presses_made_while_a_button_moves_the_arm_are_dropped(self):
        for fails in (False, True):
            with self.subTest(fails=fails), mock.patch.object(common.time, "time") as now:
                self.setUp()
                now.return_value = 100.0

                def home():
                    self.plc.mem["M229"] = 1               # someone presses resume during the move
                    now.return_value = 105.0
                    if fails:
                        raise common.StationError(3, "stuck")
                self.s.buttons = lambda: {"M227": home, "M229": lambda: self.s.did.append("resume")}
                self.s.manual()
                self.plc.mem["M203"] = 1
                self.press("M227")
                self.s.manual()
                self.assertEqual((self.s.did, self.s.told),
                                 ([], [("M227", "failed" if fails else "done"), ("M229", "blocked")]))
                self.plc.mem["M229"] = 0
                self.s.manual()
                self.press("M229")                         # pressed again after the move: counts
                self.assertEqual(self.s.did, ["resume"])


class RobotButtonTest(unittest.TestCase):
    def r3(self):
        import r3_gripper as r3
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s = r3.R3Gripper(common.FakePLC(), r3.FakeR3Robot(r3.HOME), r3.State(Path(tmp.name) / "s.json"))
        s.manual()
        return s

    def tap(self, s, dev):
        s.plc.mem[dev] = 1
        s.manual()
        s.plc.mem[dev] = 0
        s.manual()

    def test_r3_hmi_pause_can_be_undone_from_the_hmi(self):
        s = self.r3()
        self.tap(s, "M280")
        self.assertTrue(s.paused)
        self.tap(s, "M279")
        self.assertFalse(s.paused)

    def test_r3_hmi_resume_is_refused_once_someone_used_the_pendant(self):
        import r3_dashboard as d
        s = self.r3()
        dash = d.Dash.__new__(d.Dash)
        dash.s = s
        self.tap(s, "M280")
        with mock.patch.object(d.threading, "Thread"):     # the jog itself is not needed, only that it took the arm
            dash._run("jog", lambda: None)
        self.tap(s, "M279")                                # while it moves
        self.assertTrue(s.paused)
        s.motion.release()
        self.tap(s, "M279")                                # and between two jogs
        self.assertTrue(s.paused)

    def test_r3_counts_and_resume_are_refused_while_the_arm_moves(self):
        import r3_gripper as r3
        s = self.r3()
        s.state.set_count(r3.GOOD, 2)
        s.state.d["pallets"] = 0
        self.tap(s, "M280")
        with s.motion:
            for dev in ("M281", "M284", "M279"):
                self.tap(s, dev)
        self.assertEqual((s.state.count(r3.GOOD), s.state.d["pallets"], s.paused), (2, 0, True))
        self.tap(s, "M281")
        self.assertEqual(s.state.count(r3.GOOD), 0)

    def test_r3_hmi_resume_does_not_take_the_dashboard_out_of_manual(self):
        s = self.r3()
        s.paused = True                                    # dashboard MANUAL
        s.plc.mem["M266"] = 1
        self.tap(s, "M280")
        self.tap(s, "M279")
        self.assertTrue(s.paused)

    def test_r3_resume_after_an_error_still_needs_permission(self):
        s = self.r3()
        self.tap(s, "M280")
        s.plc.mem["M444"] = 1
        self.tap(s, "M279")
        self.assertEqual((s.paused, s.plc.mem["M444"]), (True, 1))

    def test_r1_raises_the_hmi_alarm_bits_and_clears_them(self):
        import r1_qr_plc as r1
        plc = common.FakePLC()
        s = r1.R1QRStation.__new__(r1.R1QRStation)
        s.plc, s.hs, s.paused, s.resume_step = plc, r1.HS, False, 1
        s.next_cell = {"yellow": r1.TRAY_CELLS + 1, "blue": 3}
        s.order = {k: list(range(1, r1.TRAY_CELLS + 1)) for k in s.next_cell}
        s.unread, s.cur = {k: [] for k in s.next_cell}, None
        s.on_error(common.StationError(2, "tray"))
        self.assertEqual([plc.mem[d] for d in ("M302", "M303", "M305")], [1, 0, 0])
        with mock.patch.object(s, "save_trays"), mock.patch.object(s, "show_trays"), \
                mock.patch.object(r1, "log_event") as told:
            s.new_tray("yellow")
        kind, payload, entity = told.call_args.args        # the hub's tray record: only after the robot took it
        self.assertEqual((kind, payload, entity[:6]),
                         ("tray.loaded", {"orientation": 1, "capacity": r1.TRAY_CELLS, "bind": "scan"}, "TRAY+:"))
        self.assertEqual(plc.mem["M302"], 0)
        s.on_error(common.StationError(1, "grip"))
        self.assertEqual(plc.mem["M305"], 1)
        s.resume()
        self.assertEqual([plc.mem[d] for d in ("M302", "M303", "M305")], [0, 0, 0])

    def test_r3_shows_box_counts_and_takes_the_pallet_button(self):
        import r3_gripper as r3
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = r3.State(Path(tmp.name) / "s.json")
        state.set_count(r3.GOOD, 3)
        plc = common.FakePLC()
        s = r3.R3Gripper(plc, r3.FakeR3Robot(r3.HOME), state)
        s.show()
        got = {d: plc.mem[d] for d in ("D157", "D160", "D162", "D161", "D163", "D165", "D166")}
        self.assertEqual(got, {"D157": 0, "D160": 3, "D162": 1, "D161": 0, "D163": 0, "D165": 0, "D166": 0})
        s.manual()
        plc.mem["M284"] = plc.mem["M280"] = 1           # no manual permission needed
        s.manual()
        s.show()
        self.assertEqual((plc.mem["D166"], plc.mem["D157"], state.d["pallets"]), (1, 3, 1))


class HubButtonTest(unittest.TestCase):
    def make(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = {"alarms": [{"plc": "b", "station": "PACK-VIS1", "bits": {"M306": {"code": "A-V1-TO", "what": "t"}}}],
               "operator": [{"plc": "b", "station": "PACK-VIS1", "ack": "M140",
                             "buttons": {"X103": "start", "M140": "ack", "M141": "reset"}}]}
        self.ml = MemLine(small_cfg(), alarm_devices({"collector": cfg}))
        self.c = Collector(self.ml.line, {**cfg, "rule": [], "outbox_path": f"{tmp.name}/o.sqlite3", "send": False})
        self.addCleanup(self.c.outbox.db.close)
        self.c.observe(self.ml.scan())

    def step(self, where, value):
        self.ml.poke(where, value)
        self.c.observe(self.ml.scan())

    def events(self):
        return [(e["event_type"], e["payload"].get("what"), e["payload"].get("by")) for e in reversed(self.c.outbox.recent(50))]

    def test_every_press_is_one_event_and_ack_marks_open_alarms(self):
        self.make()
        self.step("b.M140", 1)                       # nothing open yet: no alarm.acked
        self.step("b.M140", 0)
        self.step("b.M306", 1)
        self.step("b.M140", 1)
        self.step("b.M140", 1)                       # held: still one press
        self.step("b.X103", 1)
        self.assertEqual(self.events(), [("operator.action", "ack", "hmi"), ("alarm.raised", "t", None),
                                         ("operator.action", "ack", "hmi"), ("alarm.acked", "t", "hmi"),
                                         ("operator.action", "start", "panel")])


if __name__ == "__main__":
    unittest.main()
