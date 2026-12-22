"""패널 시험 (PLC 없이, 가짜 PLC 5대): py -3 -m unittest panel.test_panel -v

확인하는 것: 연결 · 읽기, 로봇 버튼(켜기 → 로봇이 끔 → '받음'), 래더 버튼(펄스 뒤 0), 조건 잠금,
목록 밖 번지 거부, 연결 끊긴 PLC 잠금, 로봇이 안 받을 때 패널이 끔, HTTP 헤더 없는 요청 거부, 기록 파일.
"""
from __future__ import annotations

import json
import tempfile
import threading
import time
try:
    import tomllib
except ImportError:      # 파이썬 3.8 (Windows 7 패널용 exe)
    import tomli as tomllib
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from bridge.devices import Device

from .fake import FakePanelLine
from .server import Http, Panel

ROOT = Path(__file__).resolve().parent.parent
BASE = 16110


def wait(pred, s=5.0):
    end = time.time() + s
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


class PanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(ROOT / "panel" / "panel.toml", "rb") as f:
            pcfg = tomllib.load(f)
        with open(ROOT / "bridge" / "config" / "pack_line.toml", "rb") as f:
            hcfg = tomllib.load(f)
        cls.tmp = tempfile.TemporaryDirectory()
        pcfg["panel"]["log_dir"] = "logs"
        cls.p = Panel(hcfg, pcfg, Path(cls.tmp.name), fake_base=BASE)
        cls.fake = FakePanelLine(cls.p.cfg, cls.p.line, base=BASE)
        cls.fake.start()
        cls.p.start()
        cls.http = Http(cls.p, ROOT / "panel" / "static", "127.0.0.1", 0)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.http.server_address[1]}"
        assert wait(lambda: all(cls.p.online(n) for n in cls.p.line.plcs), 8), "가짜 PLC 연결 안 됨"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.p.stop()
        cls.fake.stop()
        cls.tmp.cleanup()

    def mem(self, plc, dev):
        return self.fake.models[plc].read(Device.parse(dev), 1, True)[0]

    def done(self, cid, s=6):
        return wait(lambda: cid not in self.p.busy, s) and self.p.last.get(cid)

    def test_state(self):
        st = self.p.state()
        self.assertEqual({x["link"] for x in st["plc"]}, {"ONLINE"})
        self.assertIn("r1.tray_p", st["v"])
        self.assertIn("trayP", st["cmds"])

    def test_robot_button(self):
        self.assertTrue(self.p.press("trayP")["ok"])
        last = self.done("trayP")
        self.assertEqual(last["res"], "done", last)
        self.assertEqual(self.mem("r1", "M220"), 0)
        self.assertTrue(wait(lambda: self.p.val("r1.tray_p") == 16, 3))

    def test_ladder_pulse(self):
        self.assertTrue(self.p.press("r2Reset")["ok"])
        self.assertTrue(wait(lambda: self.mem("r2", "M141") == 1, 2), "켜지지 않음")
        self.assertEqual(self.done("r2Reset")["res"], "done")
        self.assertEqual(self.mem("r2", "M141"), 0)

    def test_need_blocks(self):
        self.fake.set("r1.perm", 0)
        time.sleep(0.4)
        r = self.p.press("r1Resume")
        self.assertFalse(r["ok"])
        self.assertIn("M203", r["msg"])
        self.assertEqual(self.mem("r1", "M228"), 0)

    def test_clear_belt_steps(self):
        """벨트를 비워야 하는 알람은 치우기가 먼저 나온다. .120 비상정지 · 판정 없는 팩은 알람 리셋으로 안 풀린다."""
        for tag, last in (("vt.estop", "시작 버튼"), ("vt.a_lost", "알람 리셋"), ("main.a_nojudge", "판넬 정지 → 시작")):
            self.fake.set(tag, 1)
            try:
                self.assertTrue(wait(lambda: any(a["tag"] == tag for a in self.p._state()["alarms"]), 3), tag)
                fix = next(a["fix"] for a in self.p._state()["alarms"] if a["tag"] == tag)
                self.assertTrue(any("모두 치움" in s for s in fix[:-1]), fix)
                self.assertTrue(fix[-1].endswith(last), fix)
            finally:
                self.fake.set(tag, 0)
            self.assertTrue(wait(lambda: not self.p.val(tag), 3))

    def test_not_listed(self):
        with self.assertRaises(PermissionError):
            self.p._write("r1", "M101", 1)
        with self.assertRaises(PermissionError):
            self.p._write("main", "D312", 101)
        self.assertEqual(self.p.press("nothing")["ok"], False)

    def test_robot_not_taking(self):
        # 가짜 로봇이 모르는 로봇 버튼(r1 M228)을 권한 켜고 누름 → 3초 뒤 패널이 끄고 '안 받음'
        orig = dict(self.p.cmds["r1Resume"])
        self.fake.set("r1.perm", 1)
        time.sleep(0.4)
        self.fake.skip = {"r1.btn_resume"}
        try:
            self.assertTrue(self.p.press("r1Resume")["ok"])
            last = self.done("r1Resume", 8)
            self.assertEqual(last["res"], "failed", last)
            self.assertEqual(self.mem("r1", "M228"), 0)
        finally:
            self.fake.skip = set()
            self.fake.set("r1.perm", 0)
            self.p.cmds["r1Resume"] = orig

    def test_z_offline_locks(self):
        self.fake.servers[list(self.p.line.plcs).index("vt")].stop()
        self.assertTrue(wait(lambda: not self.p.online("vt"), 8))
        r = self.p.press("vtReset")
        self.assertFalse(r["ok"])
        self.assertIn("연결 안 됨", r["msg"])

    def test_http(self):
        with urllib.request.urlopen(self.url + "/api/state") as r:
            self.assertIn("plc", json.load(r))
        req = urllib.request.Request(self.url + "/api/cmd/r1Reset", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 403)
        req = urllib.request.Request(self.url + "/api/cmd/r1Reset", method="POST", headers={"X-Panel": "1"})
        with urllib.request.urlopen(req) as r:
            self.assertTrue(json.load(r)["ok"])
        self.assertEqual(self.done("r1Reset")["res"], "done")
        logs = list((Path(self.tmp.name) / "logs").glob("panel-*.jsonl"))
        self.assertTrue(logs and "r1Reset" in logs[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
