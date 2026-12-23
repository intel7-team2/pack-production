"""R1/V1 station contracts, without equipment."""
import unittest
from unittest.mock import patch

from ROBOT import r1_v1


class ConsoleTests(unittest.TestCase):
    @patch.object(r1_v1, "read")
    def test_reconnecting_hides_old_values(self, read):
        read.return_value = {"running": True, "plc": {"link": "reconnecting", "sent": {"M121": 1}}}
        state = r1_v1.vision()
        self.assertFalse(state["online"])
        self.assertEqual(state["signals"], [])
        read.assert_called_once_with(8500, "/api/bridge/status")

    @patch.object(r1_v1, "read")
    def test_uses_station_device_map_and_keeps_zero(self, read):
        read.side_effect = [
            {"running": True, "plc": {"link": "connected", "mock_cam": True,
                                     "sent": {"M121": 0}, "seen": {"M121": {"value": 1}}}},
            {"plc": {"devices": dict(v1_pass="M121", v1_done="M461", heartbeat="M465", v1_trig="M460")}},
        ]
        state = r1_v1.vision()
        self.assertTrue(state["mock"])
        self.assertIn(["판정", "M121", 0, 1], state["signals"])
        self.assertIn(["완료", "M461", None, None], state["signals"])

    @patch.object(r1_v1, "read")
    def test_missing_status_does_not_enable_preview(self, read):
        read.return_value = {}
        with self.assertRaises(KeyError):
            r1_v1.vision()
