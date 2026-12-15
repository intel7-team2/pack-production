"""Station reports into the hub (bridge/stations.py, bridge/hub_client.py). No PLC, network or DB needed."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bridge.collect import Collector
from bridge.hub_client import HubClient
from bridge.stations import MAX_BODY, StationHub
from bridge.tests.test_bridge import MemLine, small_cfg, wait
from bridge.tracker import PalletTracker


def iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")


STATIONS = {
    "hold_s": 30,
    "station": [
        {"name": "R1", "station_code": "PACK-R1", "zone": "za",
         "direct": ["pack.cell_placed", "pack.cell_rejected"], "keep_entity": ["pack.cell_rejected"]},
        {"name": "V1", "station_code": "PACK-VIS1", "zone": "zb"},
        {"name": "VT", "station_code": "PACK-VT", "zone": "zb", "direct": ["pack.voltage"],
         "payload": {"kind": "voltage_station"}},
        {"name": "R2", "station_code": "PACK-R2", "zone": "zb"},
    ],
}
V1_RULE = {"event": "pack.inspected", "when": "b.vdone", "station": "PACK-VIS1", "entity": "zone:zb",
           "values": {"result": "b.ok"}, "map": {"result": {"1": "OK", "0": "NG"}},
           "payload": {"kind": "assembly_vision"}, "attach": "V1", "attach_wait_ms": 300}


class HubTest(unittest.TestCase):
    def make(self, rules=(V1_RULE,), stations=None, fake=False):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ml = MemLine(small_cfg())
        self.t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        cfg = {"rule": [dict(r) for r in rules], "outbox_path": f"{self.tmp.name}/o.sqlite3", "send": False}
        self.c = Collector(self.ml.line, cfg, self.t, fake=fake)
        self.addCleanup(self.c.outbox.db.close)
        self.hub = StationHub(json.loads(json.dumps(stations or STATIONS)), self.c, self.t, fake=fake)
        self.c.stations = self.hub
        self.c.observe(self.ml.scan())

    def step(self, where, value):
        self.ml.poke(where, value)
        self.c.observe(self.ml.scan())
        self.c.observe(self.ml.scan())

    def pallet_through(self, where):  # sensor on and off: one edge
        self.step(where, 1)
        self.step(where, 0)

    def events(self, kind=None):
        ev = list(reversed(self.c.outbox.recent(200)))
        return [e for e in ev if kind is None or e["event_type"] == kind]

    def send(self, station, *reports, sent_at=None):
        now = time.time()
        body = {"station": station, "sent_at": iso(now if sent_at is None else sent_at),
                "reports": [{"report_id": r.get("id", f"rep-{station}-{i:06d}-{now}"), "event_type": r["type"],
                             "entity_id": r.get("entity"), "payload": r.get("payload", {}),
                             "occurred_at": iso(r.get("at", now))} for i, r in enumerate(reports)]}
        return self.hub.ingest(body)

    # ---- direct ------------------------------------------------------------------
    def test_direct_report_lands_on_the_pallet_at_the_station(self):
        self.make()
        self.pallet_through("a.X100")
        status, out = self.send("R1", {"type": "pack.cell_placed", "entity": "17",
                                       "payload": {"slot": 1, "tray_pos": 3, "phys_cell_id": "R0016-001186"}})
        self.assertEqual((status, out["accepted"]), (200, 1))
        [e] = self.events("pack.cell_placed")
        self.assertEqual(e["entity"], "#1")
        self.assertEqual(e["station_code"], "PACK-R1")
        self.assertEqual(e["payload"]["phys_cell_id"], "R0016-001186")
        self.assertEqual(e["payload"]["station_pack_ref"], "17")  # the robot's own counter, kept
        self.assertEqual(e["payload"]["via"], "station:R1")

    def test_late_report_goes_to_the_pallet_that_was_there_then(self):
        self.make()
        self.pallet_through("a.X100")  # #1 at za
        before = time.time()
        time.sleep(0.02)
        self.pallet_through("b.X100")  # #1 moves to zb
        self.pallet_through("a.X100")  # #2 at za
        # R1's report about #1, replayed after the hub was down: occurred before #1 left
        self.send("R1", {"type": "pack.cell_placed", "at": before, "payload": {"slot": 1, "tray_pos": 1}})
        self.send("R1", {"type": "pack.cell_placed", "payload": {"slot": 1, "tray_pos": 2}})
        self.assertEqual([e["entity"] for e in self.events("pack.cell_placed")], ["#1", "#2"])

    def test_station_clock_offset_is_corrected(self):
        self.make()
        self.pallet_through("a.X100")  # #1
        time.sleep(0.02)
        self.pallet_through("b.X100")
        self.pallet_through("a.X100")  # #2 is at za now
        skew = 3600.0  # station PC clock an hour behind
        now = time.time()
        self.send("R1", {"type": "pack.cell_placed", "at": now - skew, "payload": {"slot": 2, "tray_pos": 5}},
                  sent_at=now - skew)
        [e] = self.events("pack.cell_placed")
        self.assertEqual(e["entity"], "#2")
        self.assertAlmostEqual(self.hub.stations["R1"].clock_offset_s, skew, delta=1)

    def test_resent_report_is_stored_once(self):
        self.make()
        self.pallet_through("a.X100")
        rep = {"id": "same-report-0001", "type": "pack.cell_placed", "payload": {"slot": 1, "tray_pos": 1}}
        self.send("R1", rep)
        _, out = self.send("R1", rep)
        self.assertEqual((out["accepted"], out["duplicates"]), (0, 1))
        self.assertEqual(len(self.events("pack.cell_placed")), 1)

    def test_keep_entity_keeps_the_cell_and_points_pack_id_at_the_pallet(self):
        self.make()
        self.pallet_through("a.X100")
        self.send("R1", {"type": "pack.cell_rejected", "entity": "R0016-000009",
                         "payload": {"reason": "duplicate", "pack_id": "5"}})
        [e] = self.events("pack.cell_rejected")
        self.assertEqual(e["entity"], "R0016-000009")
        self.assertEqual((e["payload"]["pack_id"], e["payload"]["station_pack_ref"]), ("#1", "5"))
        self.c.run_id = 42
        sent = self.c._event(1, e)
        self.assertEqual(sent["payload"]["pack_id"], "R0042-PK0001")  # same id the pack row has
        self.assertEqual(sent["entity_id"], "R0016-000009")

    def test_station_payload_defaults_fill_only_missing_keys(self):
        self.make()
        self.pallet_through("a.X100")
        self.pallet_through("b.X100")
        self.send("VT", {"type": "pack.voltage", "payload": {"pack_voltage_mv": 15030, "result": "OK"}},
                  {"type": "pack.voltage", "payload": {"pack_voltage_mv": 1, "result": "NG", "kind": "x"}})
        a, b = self.events("pack.voltage")
        self.assertEqual((a["payload"]["kind"], b["payload"]["kind"]), ("voltage_station", "x"))
        self.assertEqual(a["entity"], "#1")

    def test_no_pallet_is_said_not_guessed(self):
        self.make()
        self.send("R1", {"type": "pack.cell_placed", "payload": {"slot": 1}})
        [e] = self.events("pack.cell_placed")
        self.assertIsNone(e["entity"])
        self.assertIn("pack_missing", e["payload"])

    # ---- attach ------------------------------------------------------------------
    def test_attach_merges_the_vision_report_into_the_plc_event(self):
        self.make()
        self.pallet_through("a.X100")
        self.pallet_through("b.X100")  # #1 at the vision stop
        self.hub.heartbeat({"station": "V1"})
        self.ml.poke("b.M121", 0)      # PLC says NG
        self.step("b.M461", 1)         # DONE rises before the report arrives
        self.assertEqual(self.events("pack.inspected"), [])  # waiting for V1, which is online
        self.send("V1", {"type": "pack.inspected", "payload": {"result": "OK", "ng_code": 102, "confidence": 0.62,
                                                              "evidence": "ng/1.jpg"}})
        self.c.observe(self.ml.scan())
        [e] = self.events("pack.inspected")
        p = e["payload"]
        self.assertEqual(e["entity"], "#1")
        self.assertEqual((p["result"], p["station_result"]), ("NG", "OK"))  # PLC wins, disagreement visible
        self.assertEqual((p["ng_code"], p["confidence"], p["evidence"]), (102, 0.62, "ng/1.jpg"))
        self.assertEqual(p["kind"], "assembly_vision")
        self.assertEqual(self.c.rules[0].attached, 1)

    def test_attach_does_not_wait_for_an_offline_station(self):
        self.make()
        self.pallet_through("a.X100")
        self.pallet_through("b.X100")
        self.ml.poke("b.M121", 1)
        self.step("b.M461", 1)
        [e] = self.events("pack.inspected")
        self.assertEqual(e["payload"]["station_report"], "none from V1")
        self.assertEqual(self.c.rules[0].attach_missing, 1)

    def test_report_no_rule_took_is_sent_alone_after_hold(self):
        self.make()
        self.send("V1", {"type": "pack.inspected", "payload": {"result": "NG", "ng_code": 101}})
        self.assertEqual(self.events(), [])
        self.hub.expire(time.time() + 31)
        [e] = self.events("station.report")
        self.assertTrue(e["payload"]["unmatched"])
        self.assertEqual(e["payload"]["payload"]["ng_code"], 101)
        self.assertEqual(self.hub.status()["stations"][1]["unmatched"], 1)

    def test_a_station_with_no_role_still_keeps_what_it_says(self):
        self.make()
        self.send("R2", {"type": "lid.placed", "payload": {"magnet": 1}})
        [e] = self.events("station.report")
        self.assertEqual((e["payload"]["event_type"], e["payload"]["unmatched"]), ("lid.placed", False))

    # ---- refusals ----------------------------------------------------------------
    def test_two_sources_for_one_event_stop_the_start(self):
        rule = {"event": "pack.cell_placed", "when": "a.done", "station": "PACK-R1", "entity": "zone:za"}
        with self.assertRaisesRegex(ValueError, "two sources"):
            self.make(rules=[rule])

    def test_fake_line_turns_the_rule_off_instead(self):
        rule = {"event": "pack.cell_placed", "when": "a.done", "station": "PACK-R1", "entity": "zone:za",
                "enabled": False}
        self.make(rules=[rule], fake=True)
        self.assertFalse(self.c.rules[0].enabled)

    def test_bad_reports_are_refused_one_by_one(self):
        self.make()
        status, _ = self.hub.ingest({"station": "nobody", "reports": []})
        self.assertEqual(status, 404)
        _, out = self.hub.ingest({"station": "R1", "reports": [
            {"report_id": "short", "event_type": "x", "occurred_at": iso(time.time())},
            {"report_id": "good-report-1", "event_type": "pack.cell_placed", "occurred_at": "yesterday"},
            {"report_id": "good-report-2", "event_type": "pack.cell_placed", "occurred_at": "2026-12-15T10:00:00"},
            {"report_id": "good-report-3", "event_type": "pack.cell_placed", "occurred_at": iso(time.time())}]})
        self.assertEqual((out["accepted"], len(out["rejected"])), (1, 3))

    def test_lan_without_token_is_refused(self):
        os.environ.pop("PACK_HUB_TOKEN", None)
        cfg = dict(STATIONS, host="0.0.0.0")
        with self.assertRaisesRegex(ValueError, "PACK_HUB_TOKEN"):
            self.make(stations=cfg)


class ClientTest(unittest.TestCase):
    """HTTP end to end: the client follows a spool in ROBOT/r1.py's log_event shape."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["PACK_HUB_TOKEN"] = "test-token-123"
        self.addCleanup(os.environ.pop, "PACK_HUB_TOKEN", None)
        self.ml = MemLine(small_cfg())
        self.t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        self.c = Collector(self.ml.line, {"outbox_path": f"{self.tmp.name}/o.sqlite3", "send": False}, self.t)
        self.addCleanup(self.c.outbox.db.close)
        self.hub = StationHub(dict(STATIONS, port=0), self.c, self.t)
        self.c.stations = self.hub
        self.hub.start()
        self.addCleanup(self.hub.stop)
        self.url = f"http://127.0.0.1:{self.hub.port}"
        self.spool = Path(self.tmp.name) / "logs" / "r1_events.jsonl"

    def r1_line(self, slot):
        return json.dumps({"event_id": f"00000000-0000-4000-8000-{slot:012d}", "source": "PACK",
                           "station_code": "PACK-R1", "event_type": "pack.cell_placed", "entity_id": "3",
                           "payload": {"slot": slot, "tray_pos": slot},
                           "occurred_at": iso(time.time())}) + "\n"

    def placed(self):
        return [e for e in self.c.outbox.recent(100) if e["event_type"] == "pack.cell_placed"]

    def test_follows_the_robot_log_skips_old_lines_and_resumes(self):
        self.spool.parent.mkdir(parents=True)
        self.spool.write_text(self.r1_line(9))  # an old run: not sent
        hub = HubClient(self.url, "R1", self.spool, interval_s=0.05, heartbeat_s=0.05).start()
        with self.spool.open("a") as f:
            f.write(self.r1_line(1))
            f.write(self.r1_line(2))
        self.assertTrue(wait(lambda: len(self.placed()) == 2), hub.last_error)
        self.assertTrue(wait(lambda: hub.stats["sent"] == 2))   # acknowledged and offset saved, not just stored
        hub.stop()
        self.assertTrue(self.hub.online("R1"))
        with self.spool.open("a") as f:  # written while the client was off
            f.write(self.r1_line(3))
        hub = HubClient(self.url, "R1", self.spool, interval_s=0.05).start()
        self.assertTrue(wait(lambda: len(self.placed()) == 3))
        hub.stop()
        self.assertEqual(sorted(e["payload"]["slot"] for e in self.placed()), [1, 2, 3])
        self.assertEqual(hub.stats["duplicates"], 0)

    def raw_post(self, head: str, body: bytes = b"", read_timeout=3.0) -> bytes:
        import socket
        with socket.create_connection(("127.0.0.1", self.hub.port), timeout=read_timeout) as so:
            so.sendall(head.encode() + b"\r\n\r\n" + body)
            out = b""
            try:
                while chunk := so.recv(65536):
                    out += chunk
                    if b"\r\n\r\n" in out:
                        break
            except OSError:
                pass
            return out

    def test_refusals_answer_instead_of_resetting(self):
        big = MAX_BODY + 10
        h = f"POST /station/reports HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer test-token-123\r\nContent-Length: {big}"
        self.assertIn(b" 413 ", self.raw_post(h, b"x" * big))
        h = "POST /station/reports HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer wrong\r\nContent-Length: 5000"
        self.assertIn(b" 401 ", self.raw_post(h, b"x" * 5000))
        h = "POST /station/reports HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer test-token-123\r\nTransfer-Encoding: chunked"
        self.assertIn(b" 411 ", self.raw_post(h, b"5\r\nhello\r\n0\r\n\r\n"))
        h = "POST /station/reports HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer test-token-123\r\nContent-Length: -3"
        self.assertIn(b" 411 ", self.raw_post(h))

    def test_a_client_that_stops_sending_is_dropped(self):
        self.hub.server.RequestHandlerClass.timeout = 0.3
        h = "POST /station/reports HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer wrong\r\nContent-Length: 8000000"
        t0 = time.monotonic()
        out = self.raw_post(h, b"x" * 100, read_timeout=5)   # header promises 8 MB, sends 100 bytes
        self.assertLess(time.monotonic() - t0, 4)
        self.assertNotIn(b" 200 ", out)

    def test_report_api_wrong_token_and_hub_down(self):
        bad = HubClient(self.url, "R1", self.spool, token="wrong", interval_s=0.05)
        bad.report("pack.cell_placed", {"slot": 1})
        self.assertFalse(bad.send_once())
        self.assertIn("401", bad.last_error)
        self.assertGreater(bad.pending_bytes(), 0)  # kept for later
        down = HubClient("http://127.0.0.1:9", "R1", self.spool.with_name("x.jsonl"), interval_s=0.05).start()
        down.report("pack.cell_placed", {"slot": 1})
        self.assertTrue(wait(lambda: down.stats["errors"] > 0))
        down.stop(flush_s=0)
        good = HubClient(self.url, "R1", self.spool, interval_s=0.05).start()  # the token from the environment
        self.assertTrue(wait(lambda: len(self.placed()) == 1), good.last_error)
        good.stop()


if __name__ == "__main__":
    unittest.main()
