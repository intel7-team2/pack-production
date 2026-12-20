"""05 tab: values read back from the PLC, and address checks before anything can be written."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import station.app as app_mod
from src.plc_monitor import MON_PREFIX, Monitor, TrackedPLC, check_plc_config

PLC_CFG = json.loads((Path(__file__).resolve().parents[1] / "configs" / "config.json").read_text(encoding="utf-8"))["plc"]


class _FakePLC:
    def __init__(self, drop: str = "", dead: bool = False):
        self.mem: dict[str, int] = {}
        self.drop, self.dead = drop, dead

    def batchwrite_bitunits(self, headdevice, values):
        if headdevice != self.drop:
            self.mem[headdevice] = values[0]

    def batchread_bitunits(self, headdevice, readsize=1):
        if self.dead:
            raise ConnectionResetError("link")
        return [self.mem.get(headdevice, 0)]

    def batchread_wordunits(self, headdevice, readsize=1):
        raise RuntimeError("address out of range")


def test_read_back_shows_match_and_mismatch() -> None:
    plc = TrackedPLC(_FakePLC(drop="M121"))
    plc.batchwrite_bitunits("M461", [1])
    plc.batchwrite_bitunits("M121", [1])
    plc.read("M461")
    plc.read("M121")
    assert plc.seen["M461"] == {"value": 1, "ok": True}
    assert plc.seen["M121"] == {"value": 0, "ok": False}


def test_refused_watch_address_does_not_stop_the_loop_but_dead_link_does() -> None:
    plc = TrackedPLC(_FakePLC())
    assert plc.read("D99999") is None
    assert "out of range" in plc.seen["D99999"]["error"]
    with pytest.raises(OSError):
        TrackedPLC(_FakePLC(dead=True)).read("M101")


def test_verdict_goes_to_history(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(app_mod, "PLC_HISTORY_PATH", tmp_path / "h.jsonl")
    plc = TrackedPLC(_FakePLC())
    devs = PLC_CFG["devices"]
    plc.batchwrite_bitunits(devs["v1_pass"], [1])
    if devs.get("v1_retry"):                              # the bridge writes it before DONE, like the PASS bit
        plc.batchwrite_bitunits(devs["v1_retry"], [0])
    plc.batchwrite_bitunits(devs["v1_done"], [1])
    Monitor(True, PLC_CFG, mock_plc=False, mock_cam=False).verdict(plc, devs, 1, 0, "OK", 230.4, {"min_conf": 0.97})
    for line in capsys.readouterr().out.splitlines():
        assert line.startswith(MON_PREFIX) and app_mod._on_bridge_line(line)
    item = app_mod.api_bridge_history(limit=30)["items"][0]
    assert item["ok"] is True and item["ms"] == 230
    assert item["checks"] == [{"device": "M121", "sent": 1, "read": 1}, {"device": "M467", "sent": 0, "read": 0},
                              {"device": "M461", "sent": 1, "read": 1}]
    assert app_mod._on_bridge_line("[PLC] normal log line") is False


@pytest.mark.parametrize("key,value", [("v1_pass", "M101"), ("v1_pass", "D100"), ("heartbeat", "M461"), ("v1_done", "")])
def test_unsafe_write_addresses_are_refused(key, value) -> None:
    assert check_plc_config(PLC_CFG) is None
    bad = copy.deepcopy(PLC_CFG)
    bad["devices"][key] = value
    assert check_plc_config(bad)


def test_sample_photos_cannot_drive_the_real_plc(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    started = []
    monkeypatch.setattr(app_mod.BRIDGE, "start", started.append)
    r = TestClient(app_mod.app).post("/api/bridge/start", json={"mock_cam": True, "mock_plc": False})
    assert r.status_code == 400 and started == []


def test_every_verdict_gets_a_photo(tmp_path, monkeypatch) -> None:
    import numpy as np
    from fastapi.testclient import TestClient

    from src import verdict_photos as vp

    monkeypatch.setattr(vp, "PHOTO_DIR", tmp_path / "p")
    monkeypatch.setattr(vp, "KEEP", 2)
    monkeypatch.setattr(app_mod, "PLC_HISTORY_PATH", tmp_path / "h.jsonl")
    times = [f"2026-12-16T15:30:4{i}.913" for i in range(3)]
    frame = np.zeros((72, 128, 3), dtype=np.uint8)
    for t in times:
        vp.save(t, frame, 1, 0, {"dets": [{"cx": 60, "cy": 40, "cls": "pos", "conf": 0.9}]})
    (tmp_path / "h.jsonl").write_text("".join(json.dumps({"time": t}) + "\n" for t in times), encoding="utf-8")
    assert [i["photo"] for i in app_mod.api_bridge_history(limit=30)["items"]] == [True, True, False]
    client = TestClient(app_mod.app)
    r = client.get(f"/api/bridge/photo/{times[2]}")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    assert client.get("/api/bridge/photo/..%5C..%5Cconfigs%5Cconfig.json").status_code == 404


def test_photo_failure_is_only_printed(tmp_path, capsys) -> None:
    import numpy as np

    from src import verdict_photos as vp

    (tmp_path / "file").write_text("x")
    vp.save("2026-12-16T15:30:46.913", np.zeros((72, 128, 3), dtype=np.uint8), 1, 0, {}, folder=tmp_path / "file")
    assert "저장 실패" in capsys.readouterr().out
