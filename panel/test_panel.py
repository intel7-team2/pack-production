"""패널 시험 (PLC 없이, 가짜 PLC 5대): py -3 -m unittest panel.test_panel -v

확인하는 것: 연결 · 읽기, 로봇 버튼(켜기 → 로봇이 끔 → '받음'), 래더 버튼(펄스 뒤 0), 조건 잠금,
목록 밖 번지 거부, 연결 끊긴 PLC 잠금, 로봇이 안 받을 때 패널이 끔, HTTP 헤더 없는 요청 거부, 기록 파일,
같은 값이면 짧은 답, 패널 자기 보고 · 멈춘 패널 찾기.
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

from . import keep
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
        pcfg["stations"] = {"enabled": False}            # 시험이 실제 카메라 PC에 묻지 않게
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
        self.assertTrue(wait(lambda: self.p.val("r1.tray_p") >= 15, 3))        # 채운 바로 그때 셀 하나를 집으면 15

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
        self.assertIn("R1 을 세워야", r["msg"])
        self.assertEqual(self.mem("r1", "M228"), 0)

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

    def test_link_reason(self):
        """연결이 안 되는 까닭: 포트가 안 열린 것(바로 거절)과 대답 없음을 가린다"""
        from .server import DriverError, PanelDriver
        d = PanelDriver("127.0.0.1", 16199, 2.0, read_only=False)       # 아무도 안 여는 포트
        with self.assertRaises(DriverError) as e:
            d.read("D", 0, 1)
        self.assertIn("[port closed]", str(e.exception))
        d = PanelDriver("192.0.2.1", 5030, 0.3, read_only=False)        # 시험용 주소: 어디에도 없음
        d.PROBE_S = 0.5
        with self.assertRaises(DriverError) as e:
            d.read("D", 0, 1)
        self.assertIn("[no answer]", str(e.exception))

    def test_z_offline_locks(self):
        self.fake.servers[list(self.p.line.plcs).index("vt")].stop()
        self.assertTrue(wait(lambda: not self.p.online("vt"), 8))
        r = self.p.press("vtReset")
        self.assertFalse(r["ok"])
        self.assertIn("끊겼음", r["msg"])
        self.assertTrue(wait(lambda: any(a["tag"] == "vt.link" and a["page"] == "04" and a["lv"] == "a" for a in self.p.state()["alarms"]), 5), "전압 PLC 가 끊겼는데 측정 · 분류 화면이 정상")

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
        keep.flush()
        logs = list((Path(self.tmp.name) / "logs").glob("panel-*.jsonl"))
        self.assertTrue(logs and "r1Reset" in logs[0].read_text(encoding="utf-8"))

    def test_same_state(self):
        """값이 안 바뀌면 서버가 {"same": 1} 만 답한다 (화면이 다시 그리지 않게)."""
        same = False
        for _ in range(5):                                    # 가짜 라인이 그사이 값을 바꿨으면 다시
            with urllib.request.urlopen(self.url + "/api/state") as r:
                sig = json.load(r)["sig"]
            with urllib.request.urlopen(self.url + "/api/state?sig=" + sig) as r:
                d = json.load(r)
                same = d.get("same") == 1 and set(d) == {"same", "now", "tz"}      # 시각만 덧붙는다
            if same:
                break
        self.assertTrue(same)
        with urllib.request.urlopen(self.url + "/api/state?sig=000000000000") as r:
            self.assertIn("v", json.load(r))

    def test_client_report(self):
        """패널 자기 보고: 화면(JS 힙) · 지킴이(윈도우 메모리) · 누름 기록이 파일에 남고, 닫은 화면(bye)은 '멈춤'으로 안 친다."""
        sc = self.http.screens
        sc.log_dir = Path(self.tmp.name) / "logs"

        def post(d, head=True):
            req = urllib.request.Request(self.url + "/api/client", data=json.dumps(d).encode(), method="POST",
                                         headers={"X-Panel": "1", "Content-Type": "application/json"} if head else {})
            return urllib.request.urlopen(req)
        with self.assertRaises(urllib.error.HTTPError):
            post({"page": "01"}, head=False)
        post({"page": "02", "up_s": 61, "heap_mb": 2.1, "nodes": 630, "junk": {"x": 1}}).close()
        post({"os": 1, "ram_mb": 1975, "free_mb": 420, "commit_free_mb": 900, "br_mb": 310, "br_n": 5}).close()
        post({"ui": "short", "key": "trayP", "why": "312ms / 1000ms"}).close()
        keep.flush()
        txt = "".join(f.read_text(encoding="utf-8") for f in sc.log_dir.glob("screens-*.jsonl"))
        self.assertIn('"heap_mb": 2.1', txt)
        self.assertIn('"commit_free_mb": 900', txt)
        self.assertNotIn("junk", txt)
        self.assertIn("trayP", "".join(f.read_text(encoding="utf-8") for f in sc.log_dir.glob("ui-*.jsonl")))
        sc.seen["192.168.3.250"] = time.monotonic() - 40          # 40초 전에 마지막으로 물은 패널 = 멈춤
        self.assertIn("192.168.3.250", sc.view()["lost"])
        sc.report("192.168.3.250", {"bye": 1})                # 스스로 닫음
        self.assertNotIn("192.168.3.250", sc.view()["lost"])

    def test_robots_once(self):
        with urllib.request.urlopen(self.url + "/api/robots") as r:
            self.assertIsInstance(json.load(r), dict)


if __name__ == "__main__":
    unittest.main()
