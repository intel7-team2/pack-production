"""Empty slots end to end: V1's judgement -> RETRY-NG box slot -> 201 -> R1 fills those slots only.
python -m unittest bridge.tests.test_refeed_fill -v   (no PLC, robot or camera needed)"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ROBOT"))
import r1_qr  # noqa: E402
import r1_qr_plc as r1  # noqa: E402
from common import FakeRobot, StationError  # noqa: E402
from refeed_lookup import RefeedLookup  # noqa: E402

from bridge.retry_box import V1_TO_R1, RetryBox  # noqa: E402
from bridge.stations import StationHub  # noqa: E402

MAP = V1_TO_R1[0]


class Fixed:
    def __init__(self, **r):
        self.r = {"at": 1.0, "age_s": 5.0, "refeed_check": "ok", "refeed_what": "x", **r} if r else None

    def last(self):
        return self.r


class PlanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for m, kw in ((r1, {"STATE_FILE": Path(tmp.name) / "c", "EVENT_FILE": Path(tmp.name) / "b"}),
                      (r1_qr, {"LOG_FILE": Path(tmp.name) / "a", "GRIP_TIME": 0, "QR_WAIT": 0})):
            p = mock.patch.multiple(m, **kw)
            p.start()
            self.addCleanup(p.stop)
        out = redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)
        self.s = self.station()

    def station(self):
        return r1.R1QRStation(r1.make_fake_plc(), FakeRobot(), mock.Mock(read=lambda *a, **k: "Q"), 1.0,
                              {"yellow": 1, "blue": 1})

    def back(self, out=0, hint=None, blind=False):
        self.s.set_rework(back=True, out=out)
        self.s.blind, self.s.back_at = blind, time.monotonic()
        self.s.refeeds = hint
        return self.s

    def asks(self, s):
        with self.assertRaises(StationError):
            s.plan()
        self.assertTrue(s.ask)

    def test_v1_found_two_empty_slots_and_r1_knew_nothing(self):
        s = self.back(hint=Fixed(fill=[{"slot": "B", "want": "pos", "r1_slot": 1}, {"slot": "C", "want": "neg", "r1_slot": 4}]))
        self.assertEqual(s.plan(), ("refeed", [1, 4]))
        self.assertEqual(self.station().rework["fill"], [1, 4])         # survives a restart

    def test_the_same_record_is_not_used_for_the_next_housing(self):
        h = Fixed(fill=[{"slot": "B", "want": "pos", "r1_slot": 1}])
        s = self.back(hint=h)
        s.plan()
        s.finish_rework()
        self.asks(self.back(hint=h))

    def test_r1_own_slot_and_the_record_agree(self):
        self.assertEqual(self.back(1, Fixed(fill=[{"slot": "B", "want": "pos", "r1_slot": 1}])).plan(), ("refeed", [1]))

    def test_another_pack_came_back_so_ask(self):
        self.asks(self.back(1, Fixed(fill=[{"slot": "A", "want": "neg", "r1_slot": 2}])))
        self.asks(self.back(1, Fixed(fill=[{"slot": "A", "want": "neg"}])))                  # no map: polarity still tells
        self.asks(self.back(1, Fixed(fill=[{"slot": "B", "want": "pos"}, {"slot": "D", "want": "pos"}])))

    def test_no_map_yet_keeps_r1_own_slot_and_asks_without_one(self):
        fill = [{"slot": "B", "want": "pos"}]
        self.assertEqual(self.back(1, Fixed(fill=fill)).plan(), ("refeed", [1]))
        self.asks(self.back(hint=Fixed(at=2.0, fill=fill)))

    def test_only_two_maps_fit_where_r1_puts_the_cells(self):
        """R1's own coordinates: 1-4 clockwise from above (X ahead, Y to the left) and polarity as V1 expects."""
        slots = r1.HOUSINGS[4]
        xy = [(p[0], p[1]) for _, p in slots]
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(xy, xy[1:] + xy[:1]))
        self.assertLess(area, 0)                                        # clockwise
        want = dict(zip("ABCD", ("blue", "yellow", "blue", "yellow")))  # V1 expected_cw = neg pos neg pos
        good = [{k: (i + d) % 4 + 1 for i, k in enumerate("ABCD")} for d in range(4)]
        good = [m for m in good if all(slots[m[k] - 1][0] == want[k] for k in "ABCD")]
        self.assertCountEqual(good, V1_TO_R1)

    def test_first_check_on_the_line_leaves_b_open(self):
        """R1 left B open. If V1 names its A instead of C the map is wrong for blue: ask, never fill D."""
        m = V1_TO_R1[0]
        self.assertEqual(self.back(2, Fixed(fill=[{"slot": "C", "want": "neg", "r1_slot": m["C"]}])).plan(), ("refeed", [2]))
        self.asks(self.back(2, Fixed(at=2.0, fill=[{"slot": "A", "want": "neg", "r1_slot": m["A"]}])))

    def test_the_config_has_a_map_that_fits(self):
        import tomllib
        cfg = tomllib.loads((Path(__file__).resolve().parents[1] / "config" / "pack_line.toml").read_text(encoding="utf-8"))
        self.assertEqual(RetryBox(cfg["collector"]["retry_box"]).v1_to_r1, V1_TO_R1[0])

    def test_one_pack_r1_left_open_tells_the_map(self):
        for v1, line in (("B", "A = 4, B = 1, C = 2, D = 3"), ("D", "A = 2, B = 3, C = 4, D = 1")):
            out = io.StringIO()
            with redirect_stdout(out):
                self.back(1, Fixed(at=v1, fill=[{"slot": v1, "want": "pos"}])).plan()
            self.assertIn(line, out.getvalue())

    def test_not_sure_never_moves_on_its_own(self):
        ok = [{"slot": "B", "want": "pos", "r1_slot": 1}]
        for h in (Fixed(fill=ok, refeed_check="by_hand"), Fixed(fill=ok, refeed_check="by_order"), Fixed(fill=ok, age_s=r1.REFEED_MAX_S + 1), Fixed(fill=ok, age_s=120),
                  Fixed(fill=[{"slot": "B", "want": "neg", "r1_slot": 1}]),                  # map says a slot of the other polarity
                  Fixed(fill=ok + ok), Fixed(fill=None, refeed_check="no_record"), Fixed(fill=[]), Fixed(), None):
            self.asks(self.back(hint=h))
        self.asks(self.back(hint=Fixed(fill=ok), blind=True))

    def test_hub_off_is_the_same_as_before(self):
        look = RefeedLookup("http://127.0.0.1:9", timeout_s=0.3)
        look.poll()
        self.assertTrue(look.error)
        self.assertEqual(self.back(1, look).plan(), ("refeed", [1]))
        self.asks(self.back(hint=look))

    def test_a_new_housing_never_looks(self):
        self.s.refeeds = Fixed(fill=[{"slot": "B", "want": "pos", "r1_slot": 1}])
        self.assertEqual(self.s.plan(), ("full", [1, 2, 3, 4]))

    def test_over_http_from_box_to_r1(self):
        box = RetryBox({"v1_to_r1": MAP})
        now = time.time()
        box.sorted_in(1, "#3", {"fill": [{"slot": "A", "want": "neg"}]}, now - 60, 1)
        box.sorted_in(2, "#4", {"fill": [{"slot": "B", "want": "pos"}, {"slot": "C", "want": "neg"}]}, now - 50, 1)
        self.assertEqual([f["r1_slot"] for f in box.status()["next"]["fill"]], [1, 2])
        with mock.patch.dict("os.environ", {"PACK_HUB_TOKEN": "test-only"}):
            hub = StationHub({"host": "127.0.0.1", "port": 0, "station": []}, mock.Mock(rules=[], retry_box=box))
        hub.start()
        self.addCleanup(hub.stop)
        url = f"http://127.0.0.1:{hub.port}"
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url + "/retry-box", timeout=3)
        e.exception.close()
        self.assertEqual(e.exception.code, 401)
        box.refeed(2, now)
        look = RefeedLookup(url, token="test-only")
        look.poll()
        self.assertEqual(look.error, "")
        self.assertEqual(self.back(hint=look).plan(), ("refeed", [1, 2]))
        json.dumps(box.status())


if __name__ == "__main__":
    unittest.main()
