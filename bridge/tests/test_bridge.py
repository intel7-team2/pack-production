"""python -m unittest discover -s bridge/tests -t . -v   (no PLC, no network, no DB needed)"""
from __future__ import annotations

import io
import json
import tempfile
import threading
import time
import tomllib
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge.app import Bridge
from bridge.collect import Collector, alarm_devices
from bridge.core import Link
from bridge.devices import Device
from bridge.drivers.mc import McDriver
from bridge.drivers.mem import MemoryDriver
from bridge.line import Line
from bridge.mc_proto import McServer
from bridge.sim.fake_line import MemModel
from bridge.tracker import PalletTracker

CONFIG = Path(__file__).resolve().parents[1] / "config" / "pack_line.toml"
ROOT = Path(__file__).resolve().parents[2]


def wait(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


class MemLine:
    """A Line on memory drivers: `poke("a.M10", 1)` is what that PLC's ladder would do."""

    def __init__(self, cfg: dict, extra=None):
        self.drivers: dict[str, MemoryDriver] = {}

        def make(pc):
            d = self.drivers.setdefault(pc["name"], MemoryDriver())
            return d
        self.line = Line(cfg, make, extra_devices=extra)
        for p in self.line.plcs.values():
            make(p.cfg)

    def scan(self):
        for p in self.line.plcs.values():
            p.engine.scan_once()
        return self.line.snapshots()

    def poke(self, where: str, value: int):
        plc, dev = where.split(".")
        self.drivers[plc].poke(dev, value)


def small_cfg() -> dict:
    return {
        "line": "PACK",
        "plc": [{"name": "a", "backend": "mem"}, {"name": "b", "backend": "mem"}],
        "tag": [
            {"plc": "a", "name": "in", "device": "X100"},
            {"plc": "a", "name": "done", "device": "M403"},
            {"plc": "a", "name": "busy", "device": "M402"},
            {"plc": "a", "name": "err", "device": "M404"},
            {"plc": "a", "name": "res", "device": "D401", "kind": "word"},
            {"plc": "a", "name": "pa", "device": "D410", "kind": "word"},
            {"plc": "a", "name": "pb", "device": "D411", "kind": "word"},
            {"plc": "b", "name": "in", "device": "X100"},
            {"plc": "b", "name": "ok", "device": "M121"},
            {"plc": "b", "name": "vdone", "device": "M461"},
            {"plc": "b", "name": "volt", "device": "D158", "kind": "word"},
            {"plc": "b", "name": "out", "device": "X102"},
        ],
        "tracker": {"zone": [
            {"name": "za", "enter": "a.in", "create": True, "min_gap_ms": 0},
            {"name": "zb", "enter": "b.in", "min_gap_ms": 0},
            {"name": "out", "enter": "b.out", "release": True, "min_gap_ms": 0},
        ]},
    }


class McDriverTest(unittest.TestCase):
    def test_reads_bits_words_and_hex_devices_over_tcp(self):
        m = MemModel()
        srv = McServer("127.0.0.1", 0, m)
        srv.start()
        try:
            port = srv.server_address[1]
            m.write(Device.parse("X1000"), [1], True)
            m.write(Device.parse("M403"), [1], True)
            m.write(Device.parse("D410"), [3, 4, 0, 12], False)
            d = McDriver("127.0.0.1", port)
            self.assertEqual(d.read("X", 0x1000, 1), [1])
            self.assertEqual(d.read("M", 400, 5), [0, 0, 0, 1, 0])
            self.assertEqual(d.read("D", 410, 4), [3, 4, 0, 12])
            big = d.read("D", 0, 1200)  # split into several requests
            self.assertEqual(len(big), 1200)
            self.assertEqual(big[410:414], [3, 4, 0, 12])
            with self.assertRaises(Exception):
                d.write("D", 410, [1])  # read-only by default
            d.close()
        finally:
            srv.stop()

    def test_plc_closing_the_socket_is_a_driver_error_and_reconnects(self):
        import socket
        from bridge.drivers.base import DriverError
        ls = socket.socket()
        ls.bind(("127.0.0.1", 0))
        ls.listen()

        def hang_up():  # accept, then close without answering (PLC reset / open setting change)
            c, _ = ls.accept()
            c.recv(64)
            c.close()
        threading.Thread(target=hang_up, daemon=True).start()
        d = McDriver("127.0.0.1", ls.getsockname()[1], timeout_s=1)
        with self.assertRaises(DriverError):
            d.read("M", 0, 8)
        ls.close()
        self.assertIsNone(d._client)  # next scan opens a new connection

    def test_engine_survives_an_unexpected_driver_exception(self):
        ml = MemLine(small_cfg())
        ml.drivers["a"].read = lambda *a: (_ for _ in ()).throw(RuntimeError("driver bug"))
        snaps = ml.scan()
        self.assertIs(snaps["a"].link, Link.OFFLINE)
        self.assertIs(snaps["b"].link, Link.ONLINE)

    def test_unreachable_plc_is_a_driver_error(self):
        from bridge.drivers.base import DriverError
        d = McDriver("127.0.0.1", 1, timeout_s=0.3)
        with self.assertRaises(DriverError):
            d.read("M", 0, 1)


class LineTest(unittest.TestCase):
    def test_one_plc_down_leaves_the_others_online(self):
        ml = MemLine(small_cfg())
        ml.poke("b.M121", 1)
        ml.drivers["a"].fail = True
        snaps = ml.scan()
        self.assertIs(snaps["a"].link, Link.OFFLINE)
        self.assertIs(snaps["b"].link, Link.ONLINE)
        self.assertIsNone(ml.line.value("a.in"))
        self.assertTrue(ml.line.value("b.ok"))

    def test_same_device_on_two_plcs_is_two_tags(self):
        ml = MemLine(small_cfg())
        ml.poke("a.X100", 1)
        ml.scan()
        self.assertTrue(ml.line.value("a.in"))
        self.assertFalse(ml.line.value("b.in"))

    def test_unknown_names_fail_early(self):
        cfg = small_cfg()
        cfg["tag"].append({"plc": "zz", "name": "x", "device": "M1"})
        with self.assertRaises(ValueError):
            Line(cfg, lambda pc: MemoryDriver())
        ml = MemLine(small_cfg())
        with self.assertRaises(KeyError):
            ml.line.resolve("a.nope")


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.ml = MemLine(small_cfg())
        self.t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        self.t.observe(self.ml.scan())

    def edge(self, where):
        self.ml.poke(where, 1)
        self.t.observe(self.ml.scan())
        self.ml.poke(where, 0)
        self.t.observe(self.ml.scan())

    def test_pallets_move_first_in_first_out(self):
        self.edge("a.X100")
        self.edge("a.X100")
        self.assertEqual(self.t.status()["zones"][0]["pallets"], [1, 2])
        self.assertEqual(self.t.at("za"), 1)
        self.edge("b.X100")
        self.assertEqual(self.t.at("za"), 2)
        self.assertEqual(self.t.at("zb"), 1)
        self.edge("b.X102")
        self.assertIsNone(self.t.at("zb"))
        self.assertEqual(self.t.stats["released"], 1)

    def test_edge_with_nothing_upstream_is_a_phantom_not_a_guess(self):
        self.edge("b.X100")
        self.assertEqual(self.t.stats["phantom"], 1)
        self.assertIsNone(self.t.at("zb"))

    def test_too_many_in_one_zone_counts_a_lost_pallet(self):
        for _ in range(4):
            self.edge("a.X100")
        self.assertEqual(self.t.stats["lost"], 1)
        self.assertEqual(self.t.status()["zones"][0]["pallets"], [2, 3, 4])

    def test_min_gap_ignores_chatter(self):
        cfg = small_cfg()["tracker"]
        cfg["zone"][0]["min_gap_ms"] = 5000
        t = PalletTracker(self.ml.line, cfg)
        t.observe(self.ml.scan())
        for _ in range(3):
            self.ml.poke("a.X100", 1)
            t.observe(self.ml.scan())
            self.ml.poke("a.X100", 0)
            t.observe(self.ml.scan())
        self.assertEqual(t.stats["created"], 1)

    def test_link_loss_does_not_make_an_edge(self):
        self.ml.poke("a.X100", 1)
        self.ml.drivers["a"].fail = True
        self.t.observe(self.ml.scan())
        self.ml.drivers["a"].fail = False
        self.t.observe(self.ml.scan())  # comes back already on: no rising edge seen
        self.assertEqual(self.t.stats["created"], 0)


class CollectorTest(unittest.TestCase):
    def make(self, rules, alarms=(), cycles=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ml = MemLine(small_cfg(), alarm_devices({"collector": {"alarms": list(alarms)}}))
        self.t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        cfg = {"rule": rules, "alarms": list(alarms), "cycle": list(cycles), "outbox_path": f"{self.tmp.name}/o.sqlite3", "send": False}
        self.c = Collector(self.ml.line, cfg, self.t)
        self.addCleanup(self.c.outbox.db.close)
        self.c.observe(self.ml.scan())

    def step(self, where, value):
        self.ml.poke(where, value)
        self.c.observe(self.ml.scan())
        self.c.observe(self.ml.scan())  # rule events read their values one scan after the edge

    def events(self):
        return [e for e in reversed(self.c.outbox.recent(100))]

    def test_new_pallet_sends_pack_identified_first(self):
        self.make([])
        self.step("a.X100", 1)
        ev = self.events()
        self.assertEqual([e["event_type"] for e in ev], ["pack.identified"])
        self.assertEqual(ev[0]["entity"], "#1")

    def test_each_fans_out_and_skips_empty_slots(self):
        self.make([{"event": "pack.cell_placed", "when": "a.done", "station": "PACK-R1", "entity": "zone:za",
                    "values": {"result": "a.res"}, "skip_zero": "tray_pos",
                    "each": [{"slot": 1, "orientation": 1, "tray_pos": "a.pa"},
                             {"slot": 2, "orientation": 2, "tray_pos": "a.pb"}]}])
        self.step("a.X100", 1)
        self.ml.poke("a.D410", 5)
        self.ml.poke("a.D401", 1)
        self.step("a.M403", 1)
        placed = [e for e in self.events() if e["event_type"] == "pack.cell_placed"]
        self.assertEqual(len(placed), 1)  # slot 2 had tray_pos 0
        self.assertEqual(placed[0]["payload"], {"result": 1, "slot": 1, "orientation": 1, "tray_pos": 5, "pallet_no": 1})
        self.assertEqual(placed[0]["entity"], "#1")
        self.step("a.M403", 1)  # still on: no second event
        self.assertEqual(len([e for e in self.events() if e["event_type"] == "pack.cell_placed"]), 1)

    def test_map_scale_and_missing_pallet(self):
        self.make([{"event": "pack.inspected", "when": "b.vdone", "station": "PACK-VIS1", "entity": "zone:zb",
                    "values": {"result": "b.ok", "mv": "b.volt*10"}, "map": {"result": {"1": "OK", "0": "NG"}}}])
        self.ml.poke("b.D158", 1486)
        self.step("b.M461", 1)
        e = self.events()[-1]
        self.assertEqual(e["payload"]["result"], "NG")
        self.assertEqual(e["payload"]["mv"], 14860)
        self.assertIsNone(e["entity"])
        self.assertIn("pack_missing", e["payload"])

    def test_changed_counter_fires_once_per_change_not_at_start(self):
        # .120 ESP32: a completion counter (D801 here D158) instead of a DONE bit
        self.make([{"event": "pack.voltage", "when": "~b.volt", "station": "PACK-VT", "entity": "zone:zb",
                    "values": {"r": "b.ok"}}])
        self.c.observe(self.ml.scan())     # make() saw the first value (the start): no event
        self.assertEqual(self.events(), [])
        self.step("b.D158", 8)
        self.step("b.D158", 8)             # same value again: nothing
        self.step("b.D158", 9)
        self.assertEqual([e["event_type"] for e in self.events()], ["pack.voltage", "pack.voltage"])
        self.assertEqual(self.c.status()["rules"][0]["when"], "~b.volt")

    def test_r3_job_codes_become_what_the_db_takes(self):
        with open(CONFIG, "rb") as f:                     # the real rule, pointed at the small line's tags
            rule = next(r for r in tomllib.load(f)["collector"]["rule"] if r["event"] == "pack.sorted")
        self.assertTrue(rule["enabled"])
        rule = {**rule, "when": "b.vdone", "entity": "none", "attach": None, "report_alone": {},
                "values": {k: "b.volt" for k in rule["values"]}}
        self.make([rule])
        for code in (101, 102, 103, 201):
            self.ml.poke("b.D158", code)
            self.step("b.M461", 1)
            self.step("b.M461", 0)
        self.assertEqual([(p["job_code"], p["result"], p["destination"]) for p in (e["payload"] for e in self.events())],
                         [(101, "OK", "good"), (102, "NG", "ng"), (103, "NG", "rework")])   # 201 = re-feed: no event

    def test_disabled_rule_does_not_fire(self):
        self.make([{"event": "pack.sorted", "when": "b.vdone", "station": "PACK-R3", "enabled": False}])
        self.step("b.M461", 1)
        self.assertEqual(self.events(), [])

    def test_station_cycle_times_from_start_and_done_edges(self):
        self.make([], cycles=[{"station": "PACK-R1", "start": "a.busy", "done": "a.done", "zone": "za"}])
        self.step("a.M403", 1)              # DONE seen with no start and no earlier DONE: nothing to measure
        self.step("a.M403", 0)
        self.assertEqual(self.events(), [])
        self.step("a.X100", 1)              # pallet #1 arrives
        self.step("a.M402", 1)
        time.sleep(0.05)
        self.step("a.M402", 0)
        self.step("a.M403", 1)
        ev = [e for e in self.events() if e["event_type"] == "station.cycle"]
        self.assertEqual(len(ev), 1)
        p = ev[0]["payload"]
        self.assertGreaterEqual(p["cycle_ms"], 50)
        self.assertGreater(p["interval_ms"], p["cycle_ms"])   # since the first DONE
        self.assertEqual((ev[0]["entity"], p["pallet_no"], p["station"]), ("#1", 1, "PACK-R1"))
        self.assertEqual(self.c.status()["cycles"][0]["count"], 1)

    def robot_cycle(self):
        self.make([], cycles=[{"station": "PACK-R1", "start": "a.busy", "done": "a.done", "result": "a.res", "error": "a.err"}])

    def work(self, result=1, error=0, done=False):
        self.step("a.D401", 0)
        self.step("a.M404", 0)
        self.step("a.M402", 1)
        time.sleep(0.03)
        self.step("a.D401", result)
        self.step("a.M404", error)
        if done:
            self.step("a.M403", 1)
        self.step("a.M402", 0)
        self.step("a.M403", 0)
        self.step("a.M403", 0)

    def cycles(self):
        return [e["payload"] for e in self.events() if e["event_type"] == "station.cycle"]

    def test_a_done_too_short_to_see_still_ends_the_cycle_once(self):
        self.robot_cycle()
        self.work()                                    # DONE never seen
        self.work(done=True)                           # DONE seen: not counted again when BUSY falls
        a, b = self.cycles()
        self.assertGreaterEqual(a["cycle_ms"], 30)
        self.assertEqual((a["plc_edge"], b.get("plc_edge")), ("missed", None))
        self.assertGreaterEqual(b["cycle_ms"], 30)

    def test_a_cycle_resumed_after_an_error_has_no_work_time(self):
        self.robot_cycle()
        self.work()
        self.work(result=0, error=9)                   # stopped half way
        self.assertEqual(len(self.cycles()), 1)
        self.work()                                    # the rest of it
        self.work()
        got = self.cycles()
        self.assertEqual([c["cycle_ms"] is None for c in got], [False, True, False])

    def test_link_drop_forgets_a_half_seen_cycle(self):
        self.make([], cycles=[{"station": "PACK-R1", "start": "a.busy", "done": "a.done"}])
        self.step("a.M402", 1)
        self.ml.drivers["a"].fail = True
        self.step("a.M402", 0)
        self.ml.drivers["a"].fail = False
        self.step("a.M403", 1)               # start was before the drop: no cycle_ms, no earlier DONE
        self.assertEqual([e for e in self.events() if e["event_type"] == "station.cycle"], [])

    def test_alarm_raise_and_clear_with_plc_as_entity(self):
        self.make([], [{"plc": "b", "station": "PACK-VIS1", "bits": {"M300": {"code": "A-SYS-01", "priority": "EMERGENCY"}}}])
        self.step("b.M300", 1)
        self.step("b.M300", 0)
        ev = self.events()
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised", "alarm.cleared"])
        self.assertEqual(ev[0]["entity"], "plc:b")
        self.assertEqual(ev[0]["payload"]["code"], "A-SYS-01")

    def test_result_written_just_after_done_is_the_one_sent(self):
        # robot writes D421 (result) then M423 (DONE); the bridge may read D before M in one scan
        self.make([{"event": "pack.lidded", "when": "a.done", "station": "PACK-R2", "values": {"result": "a.res"}}])
        self.ml.poke("a.M403", 1)               # this scan: DONE on, result still 0
        self.c.observe(self.ml.scan())
        self.assertEqual(self.events(), [])     # waits one scan
        self.ml.poke("a.D401", 2)
        self.c.observe(self.ml.scan())
        self.assertEqual([e["payload"]["result"] for e in self.events()], [2])

    def test_alarm_cleared_while_link_was_down_is_cleared_on_reconnect(self):
        self.make([], [{"plc": "b", "station": "PACK-VIS1", "bits": {"M300": {"code": "A-SYS-01", "priority": "EMERGENCY"}}}])
        self.step("b.M300", 1)
        self.ml.drivers["b"].fail = True
        self.step("b.M300", 0)
        self.ml.drivers["b"].fail = False
        self.c.observe(self.ml.scan())
        self.assertEqual([e["event_type"] for e in self.events()], ["alarm.raised", "alarm.cleared"])
        self.assertEqual(self.c.status()["alarms_active"], [])

    ROBOT_ERR = {"plc": "a", "station": "PACK-R1", "bits": {"M404": {
        "code": "A-R1-ERR", "what": "R1 로봇 에러", "priority": "HIGH", "detail": "a.res",
        "detail_map": {"1": "잡기 실패", "2": "트레이 빔"}}}}

    def test_robot_error_alarm_carries_the_code_written_with_it(self):
        self.make([], [self.ROBOT_ERR])
        self.ml.poke("a.D401", 2)               # robot writes the code, then ERROR
        self.ml.poke("a.M404", 1)
        self.c.observe(self.ml.scan())
        self.assertEqual(self.events(), [])     # waits one scan for the code word
        self.c.observe(self.ml.scan())
        self.step("a.M404", 0)
        ev = self.events()
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised", "alarm.cleared"])
        self.assertEqual((ev[0]["payload"]["detail"], ev[0]["payload"]["what"]), (2, "R1 로봇 에러: 트레이 빔"))
        self.assertEqual(self.c.status()["alarms_active"], [])

    def test_robot_error_that_clears_at_once_is_still_raised_then_cleared(self):
        self.make([], [self.ROBOT_ERR])
        self.ml.poke("a.D401", 7)
        self.ml.poke("a.M404", 1)
        self.c.observe(self.ml.scan())
        self.ml.poke("a.D401", 0)               # robot resume: code 0, then ERROR off
        self.ml.poke("a.M404", 0)
        self.c.observe(self.ml.scan())
        ev = self.events()
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised", "alarm.cleared"])
        self.assertEqual(ev[0]["payload"]["what"], "R1 로봇 에러: 코드 7")   # read from the edge scan

    def test_robot_error_with_no_code_keeps_the_plain_text(self):
        self.make([], [self.ROBOT_ERR])
        self.step("a.M404", 1)
        ev = self.events()
        self.assertEqual((ev[0]["payload"]["detail"], ev[0]["payload"]["what"]), (None, "R1 로봇 에러"))

    def test_robot_error_raised_before_a_link_drop_is_sent_without_the_code(self):
        self.make([], [self.ROBOT_ERR])
        self.ml.poke("a.D401", 1)
        self.ml.poke("a.M404", 1)
        self.c.observe(self.ml.scan())
        self.ml.drivers["a"].fail = True
        self.c.observe(self.ml.scan())
        ev = self.events()
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised"])
        self.assertEqual(ev[0]["payload"]["what"], "R1 로봇 에러: 잡기 실패")   # edge scan's code

    def test_tracking_loss_is_an_alarm_until_reset(self):
        self.make([])
        self.step("b.X100", 1)                  # a pallet at zb that never passed za: phantom
        self.step("b.X100", 0)
        self.step("b.X100", 1)                  # a second break: still one open alarm
        ev = [e for e in self.events() if e["event_type"].startswith("alarm.")]
        self.assertEqual([(e["event_type"], e["payload"]["code"], e["payload"]["priority"]) for e in ev],
                         [("alarm.raised", "A-TRK-01", "MEDIUM")])
        self.assertEqual([a["code"] for a in self.c.status()["alarms_active"]], ["A-TRK-01"])
        self.t.reset()
        self.c.observe(self.ml.scan())
        ev = [e for e in self.events() if e["event_type"].startswith("alarm.")]
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised", "alarm.cleared"])
        self.assertEqual(self.c.status()["alarms_active"], [])

    def test_tracking_alarm_open_before_a_bridge_restart_is_cleared_by_reset(self):
        self.make([])
        self.step("b.X100", 1)                  # phantom: alarm open
        path = f"{self.tmp.name}/o.sqlite3"
        self.c.outbox.db.close()
        t = PalletTracker(self.ml.line, small_cfg()["tracker"])        # bridge restarts, same run
        c = Collector(self.ml.line, {"outbox_path": path, "send": False}, t)
        self.addCleanup(c.outbox.db.close)
        c.observe(self.ml.scan())
        t.reset()
        c.observe(self.ml.scan())
        ev = [e for e in reversed(c.outbox.recent(100)) if e["event_type"].startswith("alarm.")]
        self.assertEqual([e["event_type"] for e in ev], ["alarm.raised", "alarm.cleared"])

    def test_alarm_bits_must_be_polled(self):
        ml = MemLine(small_cfg())
        with self.assertRaises(ValueError):
            Collector(ml.line, {"send": False, "outbox_path": ":memory:",
                                "alarms": [{"plc": "b", "station": "PACK-VIS1", "bits": {"M300": "A"}}]})

    def test_offline_plc_makes_no_events(self):
        self.make([{"event": "pack.lidded", "when": "a.done", "station": "PACK-R2"}])
        self.ml.drivers["a"].fail = True
        self.step("a.M403", 1)
        self.ml.drivers["a"].fail = False
        self.c.observe(self.ml.scan())
        self.assertEqual(self.events(), [])

    def test_entity_ids_when_sent(self):
        self.make([])
        self.c.run_id = 17
        self.assertEqual(self.c._entity_id("#3"), "R0017-PK0003")
        self.assertEqual(self.c._entity_id("%TRAY+:2"), "R0017-TRAY+-002")
        self.assertEqual(self.c._entity_id("plc:b"), "plc:b")


class FakeApi:
    """POST /runs, /events, /collector/health like battery-db, in memory."""

    def __init__(self, refuse_type: str | None = None):
        self.events, self.runs = [], 0
        api = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers.get("Authorization") != "Bearer k":
                    return self.reply(401, {})
                if self.path == "/runs":
                    api.runs += 1
                    return self.reply(201, {"run_id": 40 + api.runs})
                if self.path == "/events":
                    evs = body["events"]
                    if refuse_type and any(e["event_type"] == refuse_type for e in evs):
                        return self.reply(422, {"detail": "refused"})
                    new = [e for e in evs if e["event_id"] not in {x["event_id"] for x in api.events}]
                    api.events += new
                    return self.reply(200, {"inserted": len(new), "duplicates": len(evs) - len(new)})
                return self.reply(201, {})

            def reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"


class SendTest(unittest.TestCase):
    def test_outbox_to_api_with_run_and_pack_ids(self):
        import os
        api = FakeApi(refuse_type="pack.bad")
        self.addCleanup(api.srv.shutdown)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        os.environ["BATTERY_API_URL"], os.environ["BATTERY_API_KEY"] = api.url, "k"
        self.addCleanup(os.environ.pop, "BATTERY_API_URL")
        self.addCleanup(os.environ.pop, "BATTERY_API_KEY")
        ml = MemLine(small_cfg())
        t = PalletTracker(ml.line, small_cfg()["tracker"])
        c = Collector(ml.line, {"outbox_path": f"{tmp.name}/o.sqlite3",
                                "rule": [{"event": "pack.bad", "when": "b.vdone", "station": "PACK-VIS1"}]}, t)
        self.addCleanup(c.outbox.db.close)
        c.observe(ml.scan())
        ml.poke("a.X100", 1)
        c.observe(ml.scan())
        ml.poke("b.M461", 1)
        c.observe(ml.scan())
        c.observe(ml.scan())
        c.send()
        self.assertEqual(c.run_id, 41)
        self.assertEqual([e["entity_id"] for e in api.events], ["R0041-PK0001"])
        self.assertEqual(c.outbox.counts(), {"pending": 0, "sent": 1, "dead": 1})
        c.send()  # nothing left: no duplicate posts
        self.assertEqual(len(api.events), 1)


class ConfigTest(unittest.TestCase):
    def test_shipped_config_builds(self):
        with open(CONFIG, "rb") as f:
            cfg = tomllib.load(f)
        with tempfile.TemporaryDirectory() as tmp:
            cfg["collector"]["outbox_path"] = f"{tmp}/o.sqlite3"
            cfg["live"]["port"] = 0  # any free port: never collide with a bridge running on 8770
            b = Bridge(cfg, driver_factory=lambda pc: MemoryDriver())
            self.addCleanup(b.live.server.server_close)
            self.assertEqual(list(b.line.plcs), ["r1", "v1", "r2", "vt", "main"])
            self.assertEqual(len(b.tracker.zones), 7)
            ov = b.live.overview()  # what the page polls; built without starting the server
            self.assertIn("r1.robot_busy", ov["values"])
            self.assertEqual(ov["units"]["vt.voltage"], "mV")
            self.assertEqual(len(ov["diagram"]["segment"]), 6)
            on = {r.name for r in b.collector.rules if r.enabled}
            self.assertIn("pack.lidded", on)
            self.assertNotIn("pack.cell_placed", on)  # .150 handshake not in the ladder yet
            b.collector.outbox.db.close()

    def test_demo_page_uses_tags_that_exist(self):
        import re
        with open(CONFIG, "rb") as f:
            line = Line(tomllib.load(f), lambda pc: MemoryDriver())
        html = (CONFIG.parent.parent / "static" / "demo.html").read_text(encoding="utf-8")
        names = set(re.findall(r"'((?:r1|v1|r2|vt|main)\.[a-z0-9_]+)'", html))
        self.assertGreater(len(names), 20)
        self.assertEqual([n for n in sorted(names) if not line.has(n)], [])

    def test_diagram_names_are_checked(self):
        from bridge.live import check_diagram
        with open(CONFIG, "rb") as f:
            cfg = tomllib.load(f)
        line = Line(cfg, lambda pc: MemoryDriver())
        d = check_diagram(cfg["diagram"], line, cfg["tracker"])  # shipped config is clean
        self.assertEqual(len(d["segment"]), 6)
        cfg["diagram"]["segment"][1]["station"]["busy"] = "r1.robot_bsy"
        cfg["diagram"]["segment"][2]["zones"][0]["name"] = "nope"
        with self.assertRaises(ValueError) as e:
            check_diagram(cfg["diagram"], line, cfg["tracker"])
        self.assertIn("r1.robot_bsy", str(e.exception))
        self.assertIn("nope", str(e.exception))

    def test_station_watch_keeps_a_one_scan_done_and_its_result(self):
        from bridge.live import StationWatch
        cfg = small_cfg()
        ml = MemLine(cfg)
        diagram = {"segment": [{"key": "a", "plc": "a", "station": {
            "kind": "robot", "busy": "a.in", "done": "a.done", "result": "a.res"}},
            {"key": "b", "plc": "b", "station": {"kind": "camera", "done": "b.vdone", "result": "b.ok"}}]}
        w = StationWatch(diagram, ml.line)
        w.observe(ml.scan())
        ml.poke("a.M403", 1)            # DONE for one scan, result not written yet in that scan
        ml.poke("b.M461", 1)
        ml.poke("b.M121", 1)
        w.observe(ml.scan())
        ml.poke("a.M403", 0)
        ml.poke("a.D401", 2)
        ml.poke("b.M461", 0)
        w.observe(ml.scan())
        ml.poke("b.M121", 0)            # pass bit drops at rest; the latched value must stay 1
        w.observe(ml.scan())
        st = w.status()
        self.assertEqual(st["a"]["result"], 2)
        self.assertLess(st["a"]["done_ago_s"], 1.0)
        self.assertEqual((st["b"]["result"], st["b"]["result_bit"]), (1, True))
        self.assertFalse(st["a"]["result_bit"])

    def test_station_watch_sees_a_robot_finish_when_done_was_too_short(self):
        from bridge.live import StationWatch
        ml = MemLine(small_cfg())
        w = StationWatch({"segment": [{"key": "a", "plc": "a", "station": {
            "kind": "robot", "busy": "a.busy", "done": "a.done", "result": "a.res", "error": "a.err"}}]}, ml.line)

        def work(result, err):
            for dev, v in (("a.D401", 0), ("a.M404", 0), ("a.M402", 1), ("a.D401", result), ("a.M404", err), ("a.M402", 0)):
                ml.poke(dev, v)
                w.observe(ml.scan())
            w.observe(ml.scan())
            return w.status()["a"]
        self.assertIsNone(work(0, 1)["done_ago_s"])         # stopped with an error: not finished
        got = work(1, 0)
        self.assertLess(got["done_ago_s"], 1.0)
        self.assertEqual(got["result"], 1)

    def test_diagram_rejects_bad_kind_and_duplicate_keys(self):
        from bridge.live import check_diagram
        ml = MemLine(small_cfg())
        seg = {"key": "a", "plc": "a", "station": {"kind": "robt"}}
        with self.assertRaises(ValueError) as e:
            check_diagram({"segment": [seg, dict(seg)]}, ml.line, {})
        self.assertIn("robt", str(e.exception))
        self.assertIn("used twice", str(e.exception))


class MesScreenTest(unittest.TestCase):
    """/mes with no API key: the recorded day replays, and replan is refused."""

    def setUp(self):
        import os
        from unittest import mock
        p = mock.patch.dict(os.environ, {"BATTERY_API_URL": "", "BATTERY_API_KEY": ""})
        p.start()
        self.addCleanup(p.stop)
        with open(CONFIG, "rb") as f:
            cfg = tomllib.load(f)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg["collector"]["outbox_path"] = f"{tmp.name}/o.sqlite3"
        cfg["live"]["port"] = 0
        self.b = Bridge(cfg, driver_factory=lambda pc: MemoryDriver())
        self.addCleanup(self.b.collector.outbox.db.close)
        self.b.live.start()
        self.addCleanup(self.b.live.stop)
        self.base = "http://127.0.0.1:%d" % self.b.live.server.server_address[1]

    def call(self, path, body=None, headers=None):
        import urllib.error
        import urllib.request
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, headers=headers or {},
                                     method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_replay_bundle_has_the_page_shape(self):
        mes = self.b.live.mes
        self.assertEqual(mes.mode, "replay")
        status, d = self.call("/mes.json")
        self.assertEqual(status, 200)
        for k in ("active", "advice", "plans", "accuracy", "jobs", "stations"):
            self.assertIn(k, d)
        self.assertEqual(d["mode"], "replay")
        self.assertTrue(0 <= d["progress"] <= 1)
        seen = set()
        for i in range(0, 400):   # walk the recording: a job, its plans and some advice show up
            mes.started = time.monotonic() - i * 0.5
            b = mes.bundle()
            if b["active"]:
                seen.add("active")
                self.assertTrue(all(p["job_id"] == b["active"]["job_id"] for p in b["plans"]))
            if b["advice"]:
                seen.add("advice")
            if b["accuracy"]:
                seen.add("accuracy")
        self.assertEqual(seen, {"active", "advice", "accuracy"})

    def test_replan_is_refused_in_replay_and_bad_posts_are_rejected(self):
        status, d = self.call("/mes/replan", {"job_id": "SIM9-J2", "trigger": "drift"})
        self.assertEqual(status, 409, d)
        self.assertEqual(self.call("/mes/replan", {"job_id": "X", "trigger": "nope"})[0], 422)
        self.assertEqual(self.call("/mes/replan", b"not json")[0], 400)
        self.assertEqual(self.call("/mes/replan", {"trigger": "drift"})[0], 400)
        self.assertEqual(self.call("/mes/replan", {"job_id": "../../work-orders/X/cancel", "trigger": "manual"})[0], 400)
        self.assertEqual(self.call("/mes/replan", b"", headers={"Content-Length": "-1"})[0], 411)
        self.assertEqual(self.call("/mes/replan", b"x" * 5000)[0], 413)
        status, _ = self.call("/mes/restart", {}, headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertEqual(self.call("/mes/restart", {})[0], 200)

    def test_a_broken_replay_file_does_not_stop_the_bridge(self):
        from bridge.mes import Mes
        with tempfile.TemporaryDirectory() as tmp:
            for text in ("[1, 2]", '{"frames": [1]}', "not json"):
                Path(tmp, "r.json").write_text(text, encoding="utf-8")
                m = Mes(self.b, {"replay": f"{tmp}/r.json"})
                self.assertEqual(m.mode, "off")
                self.assertEqual(m.bundle()["mode"], "off")

    def test_page_is_served(self):
        import urllib.request
        with urllib.request.urlopen(self.base + "/mes", timeout=5) as r:
            html = r.read().decode("utf-8")
        self.assertIn("/mes.json", html)


class FakeLineTest(unittest.TestCase):
    def test_pallets_flow_through_the_fake_line_into_the_outbox(self):
        with open(CONFIG, "rb") as f:
            cfg = tomllib.load(f)
        with tempfile.TemporaryDirectory() as tmp:
            cfg["collector"]["outbox_path"] = f"{tmp}/o.sqlite3"
            cfg["live"]["enabled"] = False
            cfg["fake"].update(port_base=16110, speed=4.0, spawn_s=9, max_pallets=2)  # 8x missed pulses under load
            for p in cfg["plc"]:
                p["scan_ms"] = 20
            for z in cfg["tracker"]["zone"]:
                z["min_gap_ms"] = 100  # the gap is wall time; the fake runs 4x
            b = Bridge(cfg, fake=True)
            b.start()
            try:
                self.assertTrue(wait(lambda: b.tracker.stats["released"] >= 2, timeout=40), b.tracker.status())
                ev = list(reversed(b.collector.outbox.recent(200)))
            finally:
                b.stop()
                b.collector.outbox.db.close()
        v2 = [e for e in ev if e["event_type"] == "pack.inspected" and e["station_code"] == "PACK-VIS2"]
        self.assertTrue(v2 and all(e["payload"]["kind"] == "lid_vision" and e["payload"]["result"] in ("OK", "NG")
                                   for e in v2))  # 12/15: from the .130 rule, V2 report attached
        vt = [e for e in ev if e["event_type"] == "pack.voltage"]
        self.assertTrue(vt and all(13000 < e["payload"]["pack_voltage_mv"] < 16000 for e in vt))  # ESP32 D802, mV
        placed = [e for e in ev if e["event_type"] == "pack.cell_placed"]
        self.assertTrue(placed and all(e["payload"].get("phys_cell_id") for e in placed))  # from R1's reports
        v1 = [e for e in ev if e["event_type"] == "pack.inspected" and e["station_code"] == "PACK-VIS1"]
        self.assertTrue(v1 and all("confidence" in e["payload"] for e in v1))  # V1 report attached to the PLC edge
        by_pallet = {}
        for e in ev:
            if e["entity"] and e["entity"].startswith("#"):
                by_pallet.setdefault(e["entity"], []).append(e["event_type"])
        self.assertEqual(sorted(by_pallet), ["#1", "#2"])
        for kinds in by_pallet.values():
            self.assertEqual(kinds[0], "pack.identified")
            self.assertEqual(kinds.count("pack.cell_placed"), 4)
            for k in ("pack.lidded", "pack.voltage", "pack.sorted"):
                self.assertIn(k, kinds)
        self.assertTrue(any(e["event_type"] == "tray.loaded" for e in ev))
        for e in ev:                                                         # the DB takes OK/NG, not the job code
            if e["event_type"] == "pack.sorted":
                self.assertIn((e["payload"]["job_code"], e["payload"]["result"], e["payload"]["destination"]),
                              ((101, "OK", "good"), (102, "NG", "ng")))
        cyc = [e for e in ev if e["event_type"] == "station.cycle"]
        timed = {e["station_code"] for e in cyc if e["payload"]["cycle_ms"]}
        self.assertLessEqual({"PACK-R1", "PACK-R2", "PACK-R3"}, timed, cyc)   # robots: BUSY rise -> DONE rise
        self.assertEqual(b.tracker.stats["lost"] + b.tracker.stats["phantom"], 0)


class CheckTagsTest(unittest.TestCase):
    def test_flags_moved_tags_and_ladder_writing_a_robot_device(self):
        from bridge.check_tags import check
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "R9" / "10.0.0.9" / "2026-12-15"
            snap.mkdir(parents=True)
            (Path(tmp) / "R9" / "10.0.0.9" / "2026-12-01").mkdir()          # older: ignored
            (snap / "c.csv").write_bytes('"COMMENT"\n"디바이스명"\t"코멘트"\n"M400"\t"READY"\n"X100"\t"센서"\n'
                                         .encode("utf-16"))
            (snap / "p.csv").write_text('"P"\n"Step No."\t"Line Statement"\t"Instruction"\t"I/O(Device)"\n'
                                        '"0"\t""\t"LD"\t"X100"\n"1"\t""\t"SET"\t"M400"\n'
                                        '"2"\t""\t"MOV"\t"K1"\n""\t""\t""\t"D400"\n'
                                        '"4"\t""\t"ZRST"\t"M440"\n""\t""\t""\t"M444"\n'
                                        '"6"\t""\t"MOV"\t"K0"\n""\t""\t""\t"K1M450"\n', encoding="utf-8-sig")
            cfg = {"plc": [{"name": "r9", "host": "10.0.0.9"}],
                   "tag": [{"plc": "r9", "name": "entry", "device": "X100"},
                           {"plc": "r9", "name": "ready", "device": "M400", "writer": "robot"},
                           {"plc": "r9", "name": "code", "device": "D400", "writer": "robot"},
                           {"plc": "r9", "name": "result", "device": "D401", "writer": "robot"},
                           {"plc": "r9", "name": "moved", "device": "M999"},
                           {"plc": "r9", "name": "r3_busy", "device": "M442", "writer": "robot"},
                           {"plc": "r9", "name": "r3_bit", "device": "M453", "writer": "robot"}]}
            out = io.StringIO()
            self.assertEqual(check(cfg, Path(tmp), out), 1)
            text = out.getvalue()
        self.assertIn("ready                  M400   ladder writes it (SET)", text)
        self.assertIn("code                   D400   ladder writes it (MOV)", text)
        self.assertIn("· result", text)
        self.assertIn("moved                  M999   not in the program, no comment", text)
        self.assertNotIn("entry", text)
        self.assertIn("r3_busy                M442   ladder writes it (ZRST)", text)
        self.assertIn("r3_bit                 M453   ladder writes it (MOV)", text)
        self.assertIn("! 5 to look at", text)

    def test_reads_a_program_exported_by_a_korean_gx_works2(self):
        from bridge.check_tags import check
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "R9" / "10.0.0.9" / "2026-12-15"
            snap.mkdir(parents=True)
            (snap / "p.csv").write_bytes('"P"\n"PLC 정보:"\t"QCPU"\n"스텝 번호"\t"행 간 스테이트먼트"\t"명령"\t"I/O(디바이스)"\n'
                                         '"0"\t""\t"LD"\t"X100"\n"1"\t""\t"SET"\t"M400"\n'.encode("utf-16"))
            cfg = {"plc": [{"name": "r9", "host": "10.0.0.9"}],
                   "tag": [{"plc": "r9", "name": "entry", "device": "X100"},
                           {"plc": "r9", "name": "ready", "device": "M400", "writer": "robot"}]}
            out = io.StringIO()
            self.assertEqual(check(cfg, Path(tmp), out), 1)
        self.assertIn("program p.csv", out.getvalue())
        self.assertIn("ready                  M400   ladder writes it (SET)", out.getvalue())
        self.assertIn("! 1 to look at", out.getvalue())

    def test_repo_config_matches_the_latest_ladders(self):
        from bridge.check_tags import check
        with open(CONFIG, "rb") as f:
            cfg = tomllib.load(f)
        out = io.StringIO()
        self.assertEqual(check(cfg, ROOT / "PLC(R1~R3)", out), 0, out.getvalue())


class OutboxDeadTest(unittest.TestCase):
    def test_refused_events_can_be_retried_and_survive_a_new_run_in_a_file(self):
        from bridge.collect import Outbox
        with tempfile.TemporaryDirectory() as tmp:
            box = Outbox(f"{tmp}/o.sqlite3")
            for i in range(3):
                box.add({"event_type": "pack.voltage", "station_code": "PACK-VT", "payload": {"i": i},
                         "occurred_at": "2026-12-15T00:00:00+00:00"})
            box.mark([1], 1)
            box.mark([2, 3], -1, '{"detail": "unknown station"}')
            self.assertEqual([e["seq"] for e in box.dead()], [2, 3])
            self.assertEqual(box.retry_dead(), 2)
            self.assertEqual(box.counts(), {"pending": 2, "sent": 1, "dead": 0})
            box.mark([2, 3], -1, "again")
            box.reset(run_id=17)
            self.assertEqual(box.counts(), {"pending": 0, "sent": 0, "dead": 0})
            box.db.close()
            kept = list(Path(tmp).glob("dead_run17_*.jsonl"))
            self.assertEqual(len(kept), 1)
            rows = [json.loads(x) for x in kept[0].read_text(encoding="utf-8").splitlines()]
            self.assertEqual([(r["run_id"], r["seq"], r["error"]) for r in rows], [(17, 2, "again"), (17, 3, "again")])


if __name__ == "__main__":
    unittest.main()
