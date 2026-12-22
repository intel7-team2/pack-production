"""Packs taken off by hand, and R3's box checked against the pack's own results. Runs on the shipped config."""
from __future__ import annotations

import tempfile
import tomllib
import unittest

from bridge.collect import Collector, alarm_devices
from bridge.line import Line
from bridge.tests.test_bridge import CONFIG, MemLine
from bridge.tracker import PalletTracker

ORDER = ["r1", "v1", "r2", "v2", "vt", "r3"]
SENSOR = {"r1": ("r1", "X101"), "v1": ("v1", "X102"), "r2": ("r2", "X100"), "v2": ("r2", "X101"), "vt": ("vt", "X101"), "r3": ("main", "X100")}
LEAVE = {"r1": ("r1", "M204", 1, 0), "v1": ("v1", "D700", 4, 0), "r2": ("r2", "D710", 4, 5), "v2": ("r2", "D710", 8, 0),
         "vt": ("vt", "M136", 1, 0), "r3": ("main", "M104", 1, 0)}
BELTS = [("v1", "Y120"), ("r2", "Y120"), ("vt", "Y123"), ("main", "Y123")]


class LineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        for p in self.cfg["plc"]:
            p["backend"] = "mem"
        self.col = {**self.cfg["collector"], "outbox_path": f"{self.tmp.name}/o.sqlite3", "send": False}
        self.ml = MemLine(self.cfg, alarm_devices(self.cfg))
        self.t = None
        self.boot()
        for plc in self.ml.drivers:
            self.poke(plc, "M101", 1)
        self.belts(1)
        self.run_s(0.3)

    def boot(self):
        """Start (or restart) the bridge on the same outbox and the same PLC memory."""
        if self.t is not None:
            self.c.outbox.db.close()
        self.now = getattr(self, "now", 100.0)
        self.t = PalletTracker(self.ml.line, self.cfg["tracker"])
        self.t.clock = lambda: self.now
        self.c = Collector(self.ml.line, self.col, self.t)
        self.addCleanup(self.c.outbox.db.close)
        for r in self.c.rules:
            r.attach = None         # no station programs here
        for z in self.t.zones:
            z.last_edge = self.now - 10

    def poke(self, plc, dev, v):
        self.ml.drivers[plc].poke(dev, v)

    def belts(self, on):
        for plc, dev in BELTS:
            self.poke(plc, dev, on)

    def run_s(self, s):
        for _ in range(round(s / 0.1)):
            self.now += 0.1
            self.c.observe(self.ml.scan())

    def arrive(self, z, stay=4.0):
        self.poke(*SENSOR[z], 1)
        self.run_s(stay)

    def leave(self, z):
        plc, dev, on, off = LEAVE[z]
        self.poke(plc, dev, on)
        self.run_s(0.4)
        self.poke(*SENSOR[z], 0)
        self.run_s(0.4)
        self.poke(plc, dev, off)
        self.run_s(0.2)

    def go(self, *zones, travel=3.0):
        for z in zones:
            self.arrive(z)
            self.leave(z)
            self.run_s(travel)

    def events(self, *types):
        return [e for e in reversed(self.c.outbox.recent(500)) if e["event_type"] in types]

    def alarms(self):
        return [a["code"] for a in self.c.status()["alarms_active"]]

    def pulse(self, plc, dev, v=1):
        self.poke(plc, dev, v)
        self.run_s(0.3)
        self.poke(plc, dev, 0)
        self.run_s(0.3)


class MissingPackTest(LineCase):
    def test_a_normal_pack_goes_through_and_travel_times_are_learned(self):
        self.go(*ORDER)
        self.pulse("main", "X102")
        self.assertEqual([self.t.stats[k] for k in ("created", "released", "missing", "lost", "phantom")], [1, 1, 0, 0, 0])
        self.assertAlmostEqual(self.t.by_name["v1"].transits[0], 3.6, delta=0.5)

    def test_taken_off_between_any_two_stations_is_noticed_and_the_next_pack_keeps_its_number(self):
        for i, z in enumerate(ORDER[:-1]):
            with self.subTest(after=z):
                self.setUp()
                self.go(*ORDER[:i + 1])                 # pack 1 leaves z and never arrives
                self.run_s(25)
                ev = self.events("pack.missing")
                self.assertEqual([(e["entity"], e["payload"]["last_zone"], e["payload"]["reason"]) for e in ev], [("#1", z, "transit")])
                self.assertEqual(self.alarms(), ["A-TRK-02"])
                self.go(*ORDER)                         # pack 2
                self.assertEqual(self.alarms(), [])     # it passed the same section
                self.assertEqual(self.t.status()["zones"][5]["pallets"], [2])
                self.assertEqual((self.t.stats["lost"], self.t.stats["phantom"]), (0, 0))

    def test_a_slow_move_from_r2_to_vision_2_keeps_the_number(self):
        self.go("r1", "v1")
        self.go("r2", travel=15)                        # .130 T11 allows 20 s since 12/21; the hub gave up at 9.5
        self.go("v2", "vt", "r3")
        self.assertEqual(self.events("pack.missing"), [])
        self.assertEqual(self.t.status()["zones"][5]["pallets"], [1])

    def test_emergency_stop_is_not_a_missing_pack_until_the_line_runs_again(self):
        self.go("r1", "v1", travel=1.0)
        self.poke("r2", "M300", 1)
        self.belts(0)
        self.run_s(120)                                 # taken off during the stop
        self.assertEqual(self.events("pack.missing"), [])
        stop = [e for e in self.events("alarm.raised") if e["payload"]["code"] == "A-SYS-01"]
        self.assertEqual(stop[0]["payload"]["packs"], {"v1": [1]})
        self.poke("r2", "M300", 0)
        self.belts(1)
        self.run_s(12)
        self.assertEqual([e["entity"] for e in self.events("pack.missing")], ["#1"])

    def test_lifted_off_a_stopper_is_noticed_even_while_the_line_is_stopped(self):
        self.go("r1")
        self.arrive("v1", stay=5)
        for plc in self.ml.drivers:
            self.poke(plc, "M101", 0)
        self.belts(0)
        self.run_s(1)
        self.poke(*SENSOR["v1"], 0)
        self.run_s(3)
        ev = self.events("pack.missing")
        self.assertEqual([(e["entity"], e["payload"]["reason"]) for e in ev], [("#1", "station")])
        self.poke(*SENSOR["v1"], 1)                     # put back: the same pack
        self.run_s(1)
        self.assertEqual([e["entity"] for e in self.events("pack.found")], ["#1"])
        self.assertEqual((self.t.at("v1"), self.alarms()), (1, []))

    def test_a_pack_that_rocks_under_its_sensor_is_still_the_same_pack(self):
        self.go("r1")
        self.arrive("v1")
        self.arrive("r1")                               # pack 2 is behind it
        for _ in range(3):
            self.poke(*SENSOR["v1"], 0)
            self.run_s(1.2)
            self.poke(*SENSOR["v1"], 1)
            self.run_s(1.2)
        self.assertEqual((self.t.at("r1"), self.t.at("v1")), (2, 1))
        self.assertEqual(self.t.stats["missing"], 0)

    def test_a_vision_1_ng_pack_skips_r2_and_is_let_go_at_once_at_the_tester(self):
        self.go("r1", "v1")
        self.poke(*SENSOR["r2"], 1)
        self.poke("r2", "D710", 1)
        self.run_s(0.3)
        self.poke("r2", "D710", 7)                      # waits for the tester here, then 8
        self.run_s(10)
        self.poke("r2", "D710", 8)
        self.run_s(1)
        self.poke(*SENSOR["r2"], 0)
        self.run_s(3)
        self.arrive("v2", stay=1)
        self.poke(*SENSOR["v2"], 0)
        self.run_s(1)
        self.poke("r2", "D710", 0)
        self.run_s(3)
        self.poke(*SENSOR["vt"], 1)
        self.poke("vt", "M136", 1)                      # .120: M138 and M130 -> M136 in the same scan
        self.run_s(1)
        self.assertEqual(self.t.stats["missing"], 0)
        self.assertEqual(self.t.status()["zones"][4]["moving"], [1])
        self.poke(*SENSOR["vt"], 0)
        self.run_s(32)
        self.assertEqual([e["payload"]["last_zone"] for e in self.events("pack.missing")], ["vt"])

    def test_a_late_pack_comes_back_with_its_own_number(self):
        self.go("r1", "v1")
        self.run_s(12)
        self.assertEqual(self.alarms(), ["A-TRK-02"])
        self.arrive("r2")
        self.assertEqual((self.t.at("r2"), self.alarms()), (1, []))

    def test_two_packs_on_one_belt_and_the_first_was_taken_during_a_stop(self):
        for _ in range(4):
            self.go("r1", "v1", travel=3.0)
            self.go("r2", "v2", "vt", "r3")
            self.pulse("main", "X102")
        self.go("r1", travel=7.0)                       # pack 5 leaves R1 and is taken off
        self.go("r1", travel=3.0)                       # pack 6 right behind it
        self.arrive("v1")
        self.assertEqual(self.t.at("v1"), 6)
        self.assertEqual([e["entity"] for e in self.events("pack.missing")], ["#5"])

    def test_station_results_go_to_the_pack_at_the_station_not_the_one_on_the_belt(self):
        self.go("r1", travel=1.0)
        self.arrive("r1")                               # pack 1 still on the way to vision 1
        self.assertEqual(self.t.at("r1"), 2)

    def test_the_bridge_restarts_with_packs_on_the_line(self):
        self.go("r1", "v1", "r2", travel=1.0)
        self.arrive("r1")
        self.run_s(2)
        self.c._book_saved = 0
        self.c.observe(self.ml.scan())
        self.boot()
        self.run_s(1)
        self.assertEqual((self.t.at("r1"), self.t.next_no), (2, 2))
        self.arrive("v2")
        self.assertEqual(self.t.at("v2"), 1)
        self.assertEqual(self.t.stats["phantom"], 0)

    def test_link_loss_while_a_pack_moves_on_is_not_a_lift(self):
        self.go("r1")
        self.arrive("v1", stay=5)
        self.ml.drivers["v1"].fail = True
        self.run_s(3)
        self.poke(*SENSOR["v1"], 0)                     # it left while the hub could not see
        self.ml.drivers["v1"].fail = False
        self.run_s(3)
        self.assertEqual(self.t.stats["missing"], 0)
        self.arrive("r2")
        self.assertEqual(self.t.at("r2"), 1)

    def test_an_empty_carrier_overtaken_by_the_next_one_is_not_missing(self):
        for _ in range(3):                      # belt times to the end sensor are known
            self.go(*ORDER, travel=2.0)
            self.pulse("main", "X102")
        self.go("r1", "v1", "r2", "v2", "vt")
        self.arrive("r3")                       # pack 4 at R3
        self.go("r1", "v1", "r2", "v2")
        self.arrive("vt")                       # pack 5 waits at the voltage station
        self.leave("r3")                        # carrier 4 is taken off after this
        self.run_s(5.0)
        self.leave("vt")
        self.run_s(2.0)
        self.arrive("r3", 1.0)
        self.leave("r3")
        self.run_s(2.0)
        self.assertEqual(list(self.t.by_name["r3"].pallets), [4, 5])
        self.pulse("main", "X102")              # carrier 5
        self.assertEqual((self.events("pack.missing"), self.t.stats["released"]), ([], 5))

    def test_an_empty_carrier_that_never_reaches_the_end_sensor_is_not_missing(self):
        self.go(*ORDER)
        self.run_s(40)
        self.assertEqual((self.t.stats["missing"], self.t.stats["released"], self.alarms()), (0, 1, []))

    def test_reset_clears_everything(self):
        self.go("r1")
        self.run_s(20)
        self.t.reset()
        self.run_s(0.2)
        self.assertEqual((self.alarms(), self.t.status()["missing_now"]), ([], []))
        self.assertEqual(self.c.hub_alarms, {})


    def test_taken_before_r3_while_the_tester_keeps_its_handed_bit(self):
        """.120 M136 goes off only when the pack reaches R3 (B123)."""
        self.go("r1", "v1", "r2", "v2")
        self.arrive("vt", 1.0)
        self.poke(*SENSOR["vt"], 0)
        self.run_s(5)
        self.poke("vt", "M136", 1)                      # pack 1 sent to R3, then taken off
        self.run_s(32)
        self.assertEqual([e["entity"] for e in self.events("pack.missing")], ["#1"])
        self.go("r1", "v1", "r2", "v2")
        self.arrive("vt", 1.0)
        self.poke(*SENSOR["vt"], 0)
        self.run_s(8)
        self.arrive("r3")
        self.assertEqual((self.t.at("r3"), self.events("pack.found")), (2, []))
        self.assertEqual(self.alarms(), [])

    def test_taken_during_a_stop_and_the_belt_stands_until_the_next_pack(self):
        """After a stop .130 turns its belt only for the next pack: both clocks run together."""
        for _ in range(2):
            self.go(*ORDER)
            self.pulse("main", "X102")
        self.go("r1", "v1", travel=1.5)                 # pack 3 on the way to R2
        self.belts(0)
        self.run_s(60)                                  # taken off; after the restart the belt stands
        self.poke("v1", "Y120", 1)
        self.go("r1")
        self.arrive("v1")
        self.belts(1)                                   # it turns for pack 4
        self.leave("v1")
        self.run_s(3.0)
        self.arrive("r2")
        self.assertEqual(self.t.at("r2"), 4)
        self.assertEqual([e["entity"] for e in self.events("pack.missing")], ["#3"])

    def test_left_on_the_belt_during_a_stop_is_still_itself(self):
        for _ in range(2):
            self.go(*ORDER)
            self.pulse("main", "X102")
        self.go("r1", "v1", travel=1.5)
        self.belts(0)
        self.run_s(60)
        self.poke("v1", "Y120", 1)
        self.go("r1")
        self.arrive("v1")
        self.belts(1)
        self.leave("v1")
        self.run_s(1.0)                                 # pack 3 only had the rest of the way to go
        self.arrive("r2")
        self.assertEqual((self.t.at("r2"), self.t.stats["missing"]), (3, 0))

    def test_r1_sensor_goes_off_when_the_housing_touches_the_stopper(self):
        self.arrive("r1", 4.0)
        self.poke(*SENSOR["r1"], 0)
        self.run_s(60)
        self.assertEqual((self.t.at("r1"), self.alarms()), (1, []))

    def test_an_old_state_is_not_put_on_a_line_that_was_emptied(self):
        self.go("r1", travel=25)
        self.arrive("r1")
        self.run_s(1)
        self.c._book_saved = 0
        self.c.observe(self.ml.scan())
        self.assertEqual(self.alarms(), ["A-TRK-02"])
        self.c.outbox.set_meta("alive_at", 0)           # the hub was off overnight
        self.poke(*SENSOR["r1"], 0)
        for _ in range(2):                              # and started twice before the first pack
            self.boot()
            self.run_s(5)
            self.assertEqual((self.alarms(), self.t.status()["missing_now"], self.t.at("r1")), ([], [], None))
        self.arrive("r1")
        self.assertEqual(self.t.at("r1"), 3)

    def test_the_hub_stalling_while_a_pack_leaves_is_not_a_lift(self):
        self.go("r1")
        self.arrive("v1", stay=5)
        self.now += 8                                   # it left and the belt ran while nobody looked
        self.poke(*SENSOR["v1"], 0)
        self.run_s(4)
        self.assertEqual(self.t.stats["missing"], 0)
        self.arrive("r2")
        self.assertEqual(self.t.at("r2"), 1)


class VerdictTest(LineCase):
    def through(self, v1=1, v2=1, volt=1, box=101, skip_v2=False):
        self.arrive("r1")
        no = self.t.at("r1")
        for slot in (1, 2, 3, 4):
            self.c._add("pack.cell_placed", "PACK-R1", f"#{no}", {"slot": slot}, 0)
        self.leave("r1")
        self.run_s(2)
        self.arrive("v1")
        # the vision PC clears DONE and PASS ~20 ms after the PLC takes them: only D153 is still there
        self.poke("v1", "D153", 2 if v1 else 3)
        self.leave("v1")
        self.poke("v1", "D153", 0)
        self.run_s(2)
        self.arrive("r2")
        self.poke("r2", "D421", 1)
        self.pulse("r2", "M423")
        self.leave("r2")
        self.run_s(2)
        self.arrive("v2")
        if not skip_v2:
            self.poke("r2", "D155", 2 if v2 == 1 else 3)
        self.leave("v2")
        self.poke("r2", "D155", 0)
        self.run_s(2)
        self.arrive("vt")
        self.poke("vt", "D803", volt)
        self.poke("vt", "D802", 15000)
        self.poke("vt", "D801", self.ml.drivers["vt"].read("D", 801, 1)[0] + 1)
        self.run_s(0.4)
        self.leave("vt")
        self.run_s(2)
        self.arrive("r3")
        self.poke("main", "D441", box)
        self.pulse("main", "M443")
        self.leave("r3")
        return self.events("pack.sorted")[-1]

    def test_right_boxes_are_ok(self):
        self.assertEqual(self.through()["payload"]["check"], "ok")
        self.assertEqual(self.through(volt=2, box=102)["payload"]["check"], "ok")
        self.assertEqual(self.alarms(), [])

    def test_an_ng_pack_in_the_good_box_is_an_alarm_until_r3_is_reset(self):
        e = self.through(volt=2, box=101)
        self.assertEqual((e["payload"]["check"], e["payload"]["check_why"]), ("mismatch", "전압 NG인데 GOOD 박스로 감"))
        self.assertEqual(self.alarms(), ["A-QC-01"])
        self.boot()                                     # still open after a restart
        self.run_s(0.3)
        self.assertEqual(self.alarms(), ["A-QC-01"])
        self.pulse("main", "M141")
        self.assertEqual(self.alarms(), [])
        a = [x for x in self.events("alarm.raised", "alarm.cleared") if x["payload"]["code"] == "A-QC-01"]
        self.assertEqual([(x["event_type"], x["entity"]) for x in a], [("alarm.raised", "#1"), ("alarm.cleared", "#1")])

    def test_a_good_pack_in_the_ng_box_is_told_too(self):
        self.assertEqual(self.through(box=102)["payload"]["check"], "mismatch")

    def test_a_bypassed_vision_is_not_a_record(self):
        self.poke("r2", "M508", 1)
        e = self.through()
        self.assertEqual(e["payload"]["check_why"], "기록 없음: 비전2")

    def test_r3_without_a_result_is_not_ok(self):
        self.assertEqual(self.through(box=0)["payload"]["check"], "incomplete")

    def test_a_good_pack_without_every_record_is_marked(self):
        e = self.through(skip_v2=True)
        self.assertEqual((e["payload"]["check"], e["payload"]["check_why"]), ("incomplete", "기록 없음: 비전2"))
        self.assertEqual(self.alarms(), [])


class ConfigTest(unittest.TestCase):
    def test_zone_options_need_leave(self):
        cfg = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        del cfg["tracker"]["zone"][1]["leave"]
        with self.assertRaises(ValueError):
            PalletTracker(Line(cfg, None), cfg["tracker"])


if __name__ == "__main__":
    unittest.main()
