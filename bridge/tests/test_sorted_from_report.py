"""R3's DONE (M443) can be shorter than a scan. Its report then becomes pack.sorted, once. No PLC or DB."""
from __future__ import annotations

import tempfile
import time
import tomllib
import unittest

from bridge import stats
from bridge.collect import Collector
from bridge.stations import StationHub
from bridge.tests import test_retry_box          # the module: importing the class would run its tests twice
from bridge.tests.test_bridge import CONFIG, MemLine, small_cfg
from bridge.tests.test_stations import iso
from bridge.tracker import PalletTracker


class SortedFromReportTest(unittest.TestCase):
    pallet_through = test_retry_box.RetryBoxTest.pallet_through

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with open(CONFIG, "rb") as f:                 # the real rule, pointed at the small line's tags
            rule = next(r for r in tomllib.load(f)["collector"]["rule"] if r["event"] == "pack.sorted")
        rule = {**rule, "when": "b.vdone", "entity": "zone:zb", "attach_wait_ms": 0,
                "values": {k: "b.volt" for k in rule["values"]}}
        self.ml = MemLine(small_cfg())
        t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        self.c = Collector(self.ml.line, {"rule": [rule], "outbox_path": f"{tmp.name}/o.sqlite3", "send": False}, t)
        self.addCleanup(self.c.outbox.db.close)
        self.hub = StationHub(test_retry_box.STATIONS, self.c, t)
        self.c.stations = self.hub
        self.c.started_at -= 60                       # the hub has been up for a while
        self.c.observe(self.ml.scan())
        self.pallet_through("a.X100")
        self.pallet_through("b.X100")                 # #1 is at R3
        self.n = 0

    def report(self, **payload):
        self.n += 1
        now = time.time()
        status, out = self.hub.ingest({"station": "R3", "sent_at": iso(now), "reports": [
            {"report_id": f"r3-sorted-{self.n:04d}", "event_type": "pack.sorted", "payload": payload,
             "occurred_at": iso(now)}]})
        self.assertEqual((status, out["accepted"]), (200, 1), out)

    def done(self, code):
        self.ml.poke("b.D158", code)
        for v in (1, 0):
            self.ml.poke("b.M461", v)
            self.c.observe(self.ml.scan())
            self.c.observe(self.ml.scan())

    def expire(self):
        self.hub.expire(time.time() + 60)

    def events(self, kind):
        return [e for e in reversed(self.c.outbox.recent(200)) if e["event_type"] == kind]

    def test_missed_done_still_gives_the_same_event(self):
        self.report(job_code=103, result="RETRY-NG", box="retry_ng", slot=1, cycle_ms=23660)
        self.assertEqual(self.events("pack.sorted"), [])          # held first: the edge may still come
        self.expire()
        self.expire()
        [e] = self.events("pack.sorted")
        p = e["payload"]
        self.assertEqual((e["entity"], e["station_code"], p["pallet_no"]), ("#1", "PACK-R3", 1))
        self.assertEqual((p["job_code"], p["result"], p["destination"], p["station_result"]),
                         (103, "NG", "rework", "RETRY-NG"))
        self.assertEqual((p["box"], p["slot"], p["plc_edge"], p["via"]), ("retry_ng", 1, "missed", "station:R3"))
        self.assertEqual(self.events("station.report"), [])
        self.assertEqual([(s["slot"], s["entity"]) for s in self.c.retry_box.status()["slots"]], [(1, "#1")])

    def test_seen_done_and_its_report_are_one_event(self):
        self.report(job_code=101, result="GOOD", box="good", slot=1)
        self.done(101)
        self.expire()
        [e] = self.events("pack.sorted")
        self.assertNotIn("plc_edge", e["payload"])
        self.assertEqual(e["payload"]["slot"], 1)

    def test_a_report_too_late_for_its_event_does_not_make_a_second(self):
        self.done(101)
        self.c.observe(self.ml.scan())                            # attach wait over: sent without the report
        self.report(job_code=101, result="GOOD", box="good", slot=1)
        self.expire()
        self.assertEqual(len(self.events("pack.sorted")), 1)
        self.assertTrue(self.events("station.report")[0]["payload"]["unmatched"])

    def test_unknown_job_or_a_report_from_before_the_hub_start_stays_a_station_report(self):
        self.report(result="GOOD")
        self.report(job_code=999, result="?")
        self.expire()
        self.c.started_at = time.time()
        self.report(job_code=101, result="GOOD")
        self.expire()
        self.assertEqual(self.events("pack.sorted"), [])
        self.assertEqual(len(self.events("station.report")), 3)

    def test_6p_packs_count_in_the_stats(self):
        self.report(job_code=111, result="6P GOOD", box="good_6p", slot=1)
        self.expire()
        s = stats.summarize(list(reversed(self.c.outbox.recent(200))), (14400, 16800))
        self.assertEqual((s["done"], s["good"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
