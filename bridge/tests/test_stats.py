"""python -m unittest discover -s bridge/tests -t . -v"""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from bridge.stats import build_packs, summarize

LIMITS = (14400, 16800)


def ev(kind, station, at, no, **payload):
    return {"event_type": kind, "station_code": station, "payload": {"pallet_no": no, **payload},
            "occurred_at": datetime.fromtimestamp(1_790_000_000 + at, timezone.utc).isoformat()}


def pack(no, t, v1="OK", v2="OK", mv=15800, out=101):
    return [ev("pack.identified", "PACK-R1", t, no),
            *[ev("pack.cell_placed", "PACK-R1", t + s, no, slot=s, phys_cell_id=f"C{no}-{s}") for s in (1, 2, 3, 4)],
            ev("station.cycle", "PACK-R1", t + 5, no, cycle_ms=5000),
            ev("pack.inspected", "PACK-VIS1", t + 6, no, result=v1, confidence=0.9),
            ev("pack.lidded", "PACK-R2", t + 8, no, result=1),
            ev("station.cycle", "PACK-R2", t + 8, no, cycle_ms=2000),
            ev("pack.inspected", "PACK-VIS2", t + 9, no, result=v2),
            ev("pack.voltage", "PACK-VT", t + 10, no, pack_voltage_mv=mv, result="OK" if mv >= 14400 else "NG"),
            ev("pack.sorted", "PACK-R3", t + 12, no, job_code=out)]


class StatsTest(unittest.TestCase):
    def test_missing_found_and_check_marks(self):
        gone = pack(1, 0)[:7] + [ev("pack.missing", "PACK-VIS1", 30, 1, what="팩 #1 사라짐")]
        self.assertEqual(summarize(gone, LIMITS)["missing"], 1)
        self.assertEqual(summarize(gone + [ev("pack.found", "PACK-VIS1", 40, 1)], LIMITS)["missing"], 0)
        bad = pack(2, 0, mv=14000)
        bad[-1]["payload"].update(check="mismatch", check_why="전압 NG인데 GOOD 박스로 감")
        s = summarize(bad, LIMITS)
        self.assertEqual((s["mismatch"], s["packs"][0]["why"]), (1, "전압 NG인데 GOOD 박스로 감"))

    def test_pack_history(self):
        p = build_packs(pack(1, 0))[0]
        self.assertEqual(p["cells"], {"1": "C1-1", "2": "C1-2", "3": "C1-3", "4": "C1-4"})
        self.assertEqual((p["v1"], p["lid"], p["v2"], p["mv"], p["sorted"]), ("OK", "OK", "OK", 15800, "GOOD"))

    def test_what_camera_1_saw_and_a_6p_pack(self):
        e = pack(1, 0, v1="NG")
        e[6]["payload"].update(cells={"D": "empty"}, retry=True)
        e[10]["payload"].update(cells=6)
        p = build_packs(e)[0]
        self.assertEqual((p["v1_cells"], p["retry"], p["six"]), ({"D": "empty"}, True, True))
        self.assertFalse(build_packs(pack(2, 0))[0]["six"])

    def test_numbers(self):
        s = summarize(pack(1, 0) + pack(2, 20, v1="NG", out=102) + pack(3, 40, mv=14000, out=103) + pack(4, 60), LIMITS, 10)
        self.assertEqual((s["done"], s["good"], s["ng"], s["yield_pct"], s["takt_s"], s["lead_s"]), (4, 2, 2, 50.0, 20.0, 12.0))
        self.assertEqual(s["bottleneck"], "R1 셀 삽입")
        self.assertEqual({c["name"]: c["n"] for c in s["causes"]}, {"비전 1": 1, "비전 2": 0, "전압": 1})
        self.assertIsNone(s["voltage"]["cpk"])              # too few packs for a spread

    def test_number_reused_after_reset(self):
        packs = build_packs(pack(1, 0) + pack(1, 100))
        self.assertEqual(len(packs), 2)
        self.assertEqual(len(packs[0]["cells"]), 4)

    def test_refeed_is_not_a_verdict(self):
        self.assertEqual(summarize(pack(1, 0, out=201), LIMITS)["done"], 0)

    def test_empty(self):
        s = summarize([], LIMITS)
        self.assertEqual((s["done"], s["yield_pct"], s["takt_s"], s["bottleneck"]), (0, None, None, None))


if __name__ == "__main__":
    unittest.main()
