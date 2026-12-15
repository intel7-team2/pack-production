"""라인 독립 원칙 (bridge/README.md): the hub and its station client must never stop the line.

- the hub never writes to a real PLC,
- a station's report() never raises and never waits on the network,
- a dead or missing hub costs a station at most the stop() flush time at exit.
No PLC, network or DB needed.
"""
from __future__ import annotations

import importlib
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path

from bridge.drivers import make_driver
from bridge.hub_client import HubClient

ROBOT = Path(__file__).resolve().parents[2] / "ROBOT"


def dead_url() -> str:
    """An address where nothing listens (port taken and released)."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return f"http://127.0.0.1:{port}"


class HubNeverWrites(unittest.TestCase):
    def test_mc_write_config_refused(self):
        with self.assertRaises(ValueError):
            make_driver({"backend": "mc", "name": "r1", "host": "127.0.0.1", "port": 5020, "read_only": False})

    def test_mc_driver_read_only(self):
        d = make_driver({"backend": "mc", "host": "127.0.0.1", "port": 5020})
        self.assertTrue(d.read_only)
        with self.assertRaises(Exception):
            d.write("D", 0, [1])


class StationNeverWaits(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_dead_hub_report_is_instant_and_stop_is_bounded(self):
        c = HubClient(dead_url(), "V1", self.dir / "v1.jsonl", interval_s=0.05, timeout_s=0.5).start()
        t = time.monotonic()
        for i in range(200):
            c.report("pack.inspected", {"result": "OK", "i": i})
        self.assertLess(time.monotonic() - t, 1.0)
        time.sleep(0.3)
        t = time.monotonic()
        c.stop(flush_s=1.0)
        self.assertLess(time.monotonic() - t, 3.0)
        self.assertGreater(c.pending_bytes(), 0)  # kept for next time, not lost
        self.assertGreater(c.stats["errors"], 0)

    def test_unwritable_spool_does_not_raise(self):
        spool = self.dir / "is_a_dir.jsonl"
        spool.mkdir()  # opening it for append fails
        c = HubClient(dead_url(), "V1", spool)
        c.report("pack.inspected", {"result": "NG"})
        self.assertEqual(c.stats["spool_errors"], 1)
        c.stop(flush_s=0)

    def test_spool_folder_impossible_does_not_raise(self):
        blocker = self.dir / "file"
        blocker.write_text("x")
        c = HubClient(dead_url(), "VT", blocker / "sub" / "vt.jsonl")  # parent is a file
        self.assertIsNotNone(c.last_error)
        c.report("pack.voltage", {"mv": 3700})
        self.assertEqual(c.stats["spool_errors"], 1)

    def test_unencodable_payload_does_not_raise(self):
        c = HubClient(dead_url(), "V1", self.dir / "v1.jsonl")
        c.report("pack.inspected", {"frame": object(), "bad": {1, 2}})
        self.assertEqual(c.stats["spool_errors"], 0)  # default=str keeps it as text


class RobotLogNeverStops(unittest.TestCase):
    def test_r1_log_event_swallows_file_errors(self):
        sys.path.insert(0, str(ROBOT))
        try:
            r1 = importlib.import_module("r1")
        except ImportError as e:
            self.skipTest(f"r1.py needs {e}")
        finally:
            sys.path.remove(str(ROBOT))
        d = Path(tempfile.mkdtemp())
        locked = d / "r1_events.jsonl"
        locked.mkdir()  # stands in for a file Excel holds open
        old = r1.LOG_FILE
        r1.LOG_FILE = locked
        try:
            r1.R1.log_event(None, "pack.cell_placed", "P1", {"slot": 1})  # must not raise
        finally:
            r1.LOG_FILE = old

    def test_r1_qr_plc_log_event_swallows_file_errors(self):
        sys.path.insert(0, str(ROBOT))
        try:
            m = importlib.import_module("r1_qr_plc")
        except ImportError as e:
            self.skipTest(f"r1_qr_plc.py needs {e}")
        finally:
            sys.path.remove(str(ROBOT))
        d = Path(tempfile.mkdtemp())
        locked = d / "r1_events.jsonl"
        locked.mkdir()
        old = m.EVENT_FILE
        m.EVENT_FILE = locked
        try:
            m.log_event("pack.cell_placed", {"slot": 1})          # must not raise
            m.safe("test", lambda: 1 / 0)                         # must not raise
        finally:
            m.EVENT_FILE = old


if __name__ == "__main__":
    unittest.main()
