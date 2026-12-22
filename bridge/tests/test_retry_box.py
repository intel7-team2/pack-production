"""RETRY-NG box map (bridge/retry_box.py): V1's empty slots -> R3's box slot -> 201 refeed. No PLC or DB."""
from __future__ import annotations

import json
import tempfile
import time
import unittest

from bridge.collect import Collector
from bridge.stations import StationHub
from bridge.tests.test_bridge import MemLine, small_cfg
from bridge.tests.test_stations import iso
from bridge.tracker import PalletTracker

R3_RULE = {"event": "pack.sorted", "when": "b.vdone", "station": "PACK-R3", "entity": "zone:zb",
           "values": {"result": "b.ok"}, "attach": "R3", "attach_wait_ms": 300}
STATIONS = {"hold_s": 30, "station": [{"name": "R3", "station_code": "PACK-R3", "zone": "zb"},
                                      {"name": "V1", "station_code": "PACK-VIS1", "zone": "zb"}]}


class RetryBoxTest(unittest.TestCase):
    def make(self, retry_cfg=None, path=None):
        if path is None:
            self.tmp = tempfile.TemporaryDirectory()
            self.addCleanup(self.tmp.cleanup)
            path = f"{self.tmp.name}/o.sqlite3"
        self.path = path
        self.ml = MemLine(small_cfg())
        t = PalletTracker(self.ml.line, small_cfg()["tracker"])
        cfg = {"rule": [dict(R3_RULE)], "outbox_path": path, "send": False}
        if retry_cfg:
            cfg["retry_box"] = retry_cfg
        self.c = Collector(self.ml.line, cfg, t)
        self.addCleanup(self.c.outbox.db.close)
        self.hub = StationHub(json.loads(json.dumps(STATIONS)), self.c, t)
        self.c.stations = self.hub
        self.c.observe(self.ml.scan())
        return self.c

    def pallet_through(self, where):
        for v in (1, 0):
            self.ml.poke(where, v)
            self.c.observe(self.ml.scan())
            self.c.observe(self.ml.scan())

    def v1(self, entity, fill, cells=None):
        self.c._add("pack.inspected", "PACK-VIS1", entity,
                    {"result": "NG", "ng_code": 101, "retry": True, "fill": fill,
                     "cells": cells or {"A": "neg", "B": "empty", "C": "neg", "D": "pos"}}, time.time())

    def sorted_in(self, entity, slot, box="retry_ng"):
        self.c._add("pack.sorted", "PACK-R3", entity, {"result": "NG", "job_code": 103, "box": box, "slot": slot},
                    time.time())

    def r3(self, event_type, payload, station="R3"):
        n = getattr(self, "_n", 0) + 1
        self._n = n
        now = time.time()
        status, out = self.hub.ingest({"station": station, "sent_at": iso(now), "reports": [
            {"report_id": f"r3-report-{n:04d}", "event_type": event_type, "payload": payload, "occurred_at": iso(now)}]})
        self.assertEqual((status, out["accepted"]), (200, 1), out)

    def refeeds(self):
        ev = list(reversed(self.c.outbox.recent(200)))
        return [e["payload"] for e in ev if e["event_type"] == "station.report" and e["payload"]["event_type"] == "r3.refeed"]

    def test_refeed_names_the_pack_and_the_cells_to_put_back(self):
        self.make()
        self.v1("#3", [{"slot": "B", "want": "pos"}])
        self.sorted_in("#3", 1)
        self.v1("#4", [{"slot": "D", "want": "pos"}])
        self.sorted_in("#4", 2)
        self.sorted_in("#5", 1, box="final_ng")          # another box: not in the map
        self.assertEqual([s["entity"] for s in self.c.retry_box.status()["slots"]], ["#3", "#4"])
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 2, "retry_ng_left": 1})   # 201 takes the top one
        [p] = self.refeeds()                              # sent at once, not held for the pack.sorted rule
        self.assertEqual((p["refeed_of"], p["refeed_pallet"], p["refeed_slot"], p["refeed_check"]), ("#4", "#4", 2, "ok"))
        self.assertEqual(p["fill"], [{"slot": "D", "want": "pos", "orientation": 1}])
        self.assertIn("D(왼쪽 아래)에 + 셀", p["refeed_what"])
        st = self.c.retry_box.status()
        self.assertEqual([s["entity"] for s in st["slots"]], ["#3"])
        self.assertEqual(st["last_refeed"]["refeed_of"], "#4")

    def test_r1_slot_number_only_once_the_mapping_is_set(self):
        self.make({"v1_to_r1": {"A": 4, "B": 1, "C": 2, "D": 3}})
        self.v1("#7", [{"slot": "B", "want": "pos"}, {"slot": "C", "want": "neg"}])
        self.sorted_in("#7", 1)
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 1})
        [p] = self.refeeds()
        self.assertEqual(p["fill"], [{"slot": "B", "want": "pos", "orientation": 1, "r1_slot": 1},
                                     {"slot": "C", "want": "neg", "orientation": 2, "r1_slot": 2}])
        self.assertIn("(R1 1번)", p["refeed_what"])

    def test_a_mirrored_map_is_refused(self):
        with self.assertLogs("bridge.retry_box", "ERROR"):
            self.make({"v1_to_r1": {"A": 2, "B": 1, "C": 4, "D": 3}})
        self.assertIsNone(self.c.retry_box.status()["v1_to_r1"])

    def test_box_count_by_hand_drops_the_slots_above_and_flags_the_rest(self):
        self.make()
        for no, slot in (("#1", 1), ("#2", 2), ("#3", 3)):
            self.v1(no, [{"slot": "A", "want": "neg"}])
            self.sorted_in(no, slot)
        self.r3("r3.box_count", {"box": "retry_ng", "count": 2, "by": "pendant"})
        self.r3("r3.box_count", {"box": "good", "count": 0, "by": "pendant"})       # other box: no effect
        self.assertEqual([s["slot"] for s in self.c.retry_box.status()["slots"]], [1, 2])
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 2})
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 3})
        first, second = self.refeeds()
        self.assertEqual((first["refeed_of"], first["refeed_check"]), ("#2", "by_hand"))
        self.assertIn("확인 필요", first["refeed_what"])
        self.assertEqual(second["refeed_check"], "no_record")
        self.r3("r3.box_count", {"box": "retry_ng", "count": 0, "by": "hmi"})
        self.assertEqual(self.c.retry_box.status()["slots"], [])

    def test_no_v1_slot_info_is_said_not_guessed(self):
        self.make()
        self.sorted_in("#9", 1)                          # V1 sent no cells (old V1, or V1 offline)
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 1})
        self.r3("r3.refeed", {"box": "retry_ng", "slot": None})   # R3 count unknown
        a, b = self.refeeds()
        self.assertEqual((a["refeed_of"], a["refeed_check"]), ("#9", "no_v1_slots"))
        self.assertNotIn("fill", a)
        self.assertEqual(b["refeed_check"], "no_record")

    def test_pack_number_lost_on_the_way_is_matched_by_order_and_marked(self):
        """12/22 on the line: R3 boxed a pack the hub had no number for, so its empty slots were unknown."""
        self.make()
        self.v1(None, [{"slot": "B", "want": "pos"}])
        self.sorted_in(None, 1)
        self.sorted_in(None, 2)                          # the one sighting is used up
        self.v1("#5", [{"slot": "A", "want": "neg"}])
        self.v1(None, [{"slot": "D", "want": "pos"}])
        self.sorted_in(None, 3)                          # two candidates: say nothing
        self.assertEqual([s["fill"] and s["fill"][0]["slot"] for s in self.c.retry_box.status()["slots"]], ["B", None, None])
        for slot in (3, 2, 1):
            self.r3("r3.refeed", {"box": "retry_ng", "slot": slot})
        self.assertEqual([p["refeed_check"] for p in self.refeeds()], ["no_v1_slots", "no_v1_slots", "by_order"])

    def test_a_sighting_survives_a_restart_before_the_box(self):
        self.make()
        self.r3("pack.inspected", {"result": "NG", "fill": [{"slot": "B", "want": "pos"}], "cells": {"B": "empty"}}, station="V1")
        self.hub.expire(time.time() + 60)                # no pallet in V1's zone: sent alone, without a number
        self.c.outbox.db.close()
        self.make(path=self.path)
        self.sorted_in(None, 1)
        self.assertEqual(self.c.retry_box.status()["next"]["fill"][0]["slot"], "B")

    def test_box_map_survives_a_hub_restart(self):
        self.make()
        self.v1("#3", [{"slot": "C", "want": "neg"}])
        self.sorted_in("#3", 1)
        self.c.outbox.db.close()
        self.make(path=self.path)
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 1})
        [p] = self.refeeds()
        self.assertEqual((p["refeed_of"], p["fill"][0]["slot"]), ("#3", "C"))

    def test_only_the_rules_event_type_is_held_and_taken(self):
        """R3's r3.log next to a pack.sorted must not be attached to it in its place."""
        self.make()
        self.r3("r3.log", {"line": "move CONVEYOR_PICK"})
        self.r3("pack.sorted", {"box": "retry_ng", "slot": 1, "job_code": 103})
        self.assertEqual(self.c.outbox.held_counts(), {"R3": 1})
        taken = self.hub.take("R3", time.time(), 5.0, "pack.sorted")
        self.assertEqual((taken["event_type"], taken["payload"]["slot"]), ("pack.sorted", 1))

    def test_refeed_names_the_run_the_pack_was_sorted_in(self):
        """Pallet numbers start again with each run; the box keeps its packs into the next one."""
        self.make()
        self.c.run_id = 12
        self.v1("#3", [{"slot": "B", "want": "pos"}])
        self.sorted_in("#3", 1)
        self.sorted_in("#4", 2)
        self.c.run_id = None                             # #4 sorted before the hub knew its run: pinned at run end
        self.c.retry_box.pin_run(12)
        self.c.run_id = 13
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 2})
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 1})
        a, b = self.refeeds()
        self.assertEqual((a["refeed_of"], a["refeed_pallet"]), ("R0012-PK0004", "#4"))
        self.assertEqual((b["refeed_of"], b["refeed_pallet"]), ("R0012-PK0003", "#3"))
        self.assertTrue(b["refeed_what"].startswith("R0012-PK0003 재투입"))

    def test_late_v1_and_r3_reports_still_fill_the_box(self):
        """Reports no rule took in time go out as station.report; their slots and box still count."""
        self.make()
        self.pallet_through("a.X100")
        self.pallet_through("b.X100")                    # #1 in zone zb (V1 and R3 here)
        self.r3("pack.inspected", {"result": "NG", "ng_code": 101, "retry": True, "fill": [{"slot": "C", "want": "neg"}],
                                   "cells": {"A": "neg", "B": "pos", "C": "empty", "D": "pos"}}, station="V1")
        self.r3("pack.sorted", {"box": "retry_ng", "slot": 1, "job_code": 103})
        self.hub.expire(time.time() + 60)                # R3's pack.sorted was held for the rule, never taken
        self.assertEqual([(s["slot"], s["entity"]) for s in self.c.retry_box.status()["slots"]], [(1, "#1")])
        self.r3("r3.refeed", {"box": "retry_ng", "slot": 1})
        [p] = self.refeeds()
        self.assertEqual((p["refeed_of"], p["fill"][0]["slot"], p["refeed_check"]), ("#1", "C", "ok"))


if __name__ == "__main__":
    unittest.main()
