"""python -m unittest bridge.tests.test_trace -v"""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from bridge.collect import Outbox
from bridge.trace import Trace, read_run, save_run, serve
from bridge.tests.test_stats import ev, pack

CSV = "\ufeff\"side\",\"tray_pos\",\"cell_id\",\"box_id\",\"slot\",\"grade\",\"ocv_mv\",\"ir_mohm\"\n" + "".join(
    f'"+","{i}","{c}","BOX-1","{i}","A","3700","{i + 10}"\n' for i, c in enumerate(("C1-1", "C1-2", "C2-1", "SPARE"), 1))


class TraceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.csv = self.dir / "cells.csv"
        self.csv.write_text(CSV, encoding="utf-8")
        self.path = self.dir / "logs" / "outbox.sqlite3"
        self.box = Outbox(self.path)
        self.addCleanup(self.box.db.close)

    def run_of(self, run, *events):
        self.box.set_meta("run_id", run)
        for e in events:
            self.box.add({**e, "entity": None})

    def trace(self, **kw):
        return Trace(self.path, cells_csv=self.csv, cache_s=0, **kw)

    def test_pack_with_its_steps_and_cells(self):
        self.run_of(5, *pack(1, 0), *pack(2, 100, mv=14000, out=102))
        d = self.trace().find("r0005-pk0002")
        p = d["pack"]
        self.assertEqual((d["kind"], p["id"], p["result"], p["cause"], p["mv"]), ("pack", "R0005-PK0002", "FINAL-NG", {"key": "volt", "why": None}, 14000))
        self.assertEqual([s["key"] for s in p["steps"]], ["in", "v1", "lid", "v2", "volt", "sort"])
        self.assertEqual((p["cells"]["1"]["id"], p["cells"]["1"]["box"], p["end"] - p["start"]), ("C2-1", "BOX-1", 12))
        for q in ("2", "#2", "PK2", "pk0002"):
            self.assertEqual(self.trace().find(q)["pack"]["id"], "R0005-PK0002")

    def test_cell_used_again_and_its_box(self):
        again = pack(2, 100)
        again[1]["payload"]["phys_cell_id"] = "C1-1"
        self.run_of(5, *pack(1, 0), *again)
        d = self.trace().find("c1-1")
        self.assertEqual([p["id"] for p in d["cell"]["packs"]], ["R0005-PK0002", "R0005-PK0001"])        # newest first
        self.assertEqual([(c["id"], len(c["packs"])) for c in d["box"]["cells"]], [("C1-1", 2), ("C1-2", 1), ("C2-1", 0), ("SPARE", 0)])
        self.assertEqual(self.trace().find("BOX-1")["kind"], "box")

    def test_ng_reason(self):
        bad = pack(1, 0, v1="NG", out=103)
        next(e for e in bad if e["event_type"] == "pack.inspected")["payload"]["ng_code"] = 101
        self.run_of(5, *bad)
        p = self.trace().find("1")["pack"]
        self.assertEqual((p["cause"], p["result"]), ({"key": "v1", "why": "셀 빠짐"}, "RETRY-NG"))

    def test_judged_again_the_last_result_holds(self):
        self.run_of(5, *pack(1, 0, v1="NG"), ev("pack.inspected", "PACK-VIS1", 50, 1, result="OK"))
        p = self.trace().find("1")["pack"]
        self.assertEqual((p["cause"], sum(s["key"] == "v1" for s in p["steps"])), (None, 1))

    def test_a_cell_stored_before_its_pack_does_not_split_it(self):
        e = pack(1, 0)
        self.run_of(5, e[1], e[0], *e[2:])
        self.assertEqual((self.trace().find("")["total"], len(self.trace().find("1")["pack"]["cells"])), (1, 4))

    def test_a_pack_still_on_the_line(self):
        now = time.time() - 1_790_000_000
        self.run_of(5, *pack(1, now - 5000)[:-1], *pack(2, now - 60)[:-1], *pack(3, now - 30))
        self.assertEqual({p["no"]: p["going"] for p in self.trace().find("")["packs"]}, {1: False, 2: True, 3: False})

    def test_part_of_an_id_and_nothing_found(self):
        self.run_of(5, *pack(1, 0), *pack(3, 50))
        self.assertEqual([c["id"] for c in self.trace().find("C1-")["cells"]], ["C1-1", "C1-2", "C1-3", "C1-4"])
        self.assertEqual(self.trace().find("SPAR")["cell"]["id"], "SPARE")
        for q in ("nope", "%", "' OR 1=1 --", "9" * 500):
            self.assertEqual(self.trace().find(q)["kind"], "none")

    def test_a_finished_run_can_still_be_found(self):
        self.run_of(5, *pack(1, 0))
        self.box.mark(list(range(1, 100)), 1)
        self.box.reset(5)
        self.run_of(6, *pack(1, 200))
        t = self.trace()
        d = t.find("1")
        self.assertEqual((d["kind"], [(p["id"], p["live"]) for p in d["packs"]]), ("list", [("R0006-PK0001", True), ("R0005-PK0001", False)]))
        self.assertEqual(len(t.find("C1-1")["cell"]["packs"]), 2)

    def test_a_failed_copy_never_stops_the_new_run(self):
        self.run_of(5, *pack(1, 0))
        self.box.mark(list(range(1, 100)), 1)
        with mock.patch("bridge.collect.save_run", side_effect=OSError("disk full")), self.assertLogs("bridge.collect", "WARNING"):
            self.box.reset(5)
        self.assertEqual(self.box.counts(), {"pending": 0, "sent": 0, "dead": 0})

    def test_copies_of_the_running_run_are_not_counted_twice(self):
        self.run_of(5, *pack(1, 0))
        self.assertIsNotNone(save_run(self.path))
        self.assertEqual(self.trace().find("")["total"], 1)

    def test_reading_leaves_the_outbox_alone(self):
        self.run_of(5, *pack(1, 0))
        before = self.box.counts(), self.path.read_bytes()
        self.trace().find("1")
        save_run(self.path)
        self.assertEqual((self.box.counts(), self.path.read_bytes()), before)
        self.assertEqual(read_run(self.path)[0], 5)

    def test_broken_or_missing_files_show_on_the_page(self):
        self.run_of(5, *pack(1, 0))
        (self.path.parent / "runs").mkdir()
        (self.path.parent / "runs" / "bad.sqlite3").write_bytes(b"not a database" * 100)
        d = self.trace().find("1")
        self.assertEqual((d["kind"], len(d["errors"])), ("pack", 1))
        self.assertEqual(Trace(None).find("")["total"], 0)

    def test_served_on_its_own(self):
        self.run_of(5, *pack(1, 0))
        s = serve(self.trace(), "127.0.0.1", 0)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        get = lambda p: urllib.request.urlopen(f"http://127.0.0.1:{s.server_address[1]}{p}", timeout=3).read().decode()
        self.assertEqual(json.loads(get("/trace.json?q=" + urllib.parse.quote("#1")))["pack"]["id"], "R0005-PK0001")
        self.assertIn("/hub/hub.js", get("/"))


if __name__ == "__main__":
    unittest.main()
