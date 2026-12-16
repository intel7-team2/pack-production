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
    plc.batchwrite_bitunits(devs["v1_done"], [1])
    Monitor(True, PLC_CFG, mock_plc=False, mock_cam=False).verdict(plc, devs, 1, 0, "OK", 230.4, {"min_conf": 0.97})
    for line in capsys.readouterr().out.splitlines():
        assert line.startswith(MON_PREFIX) and app_mod._on_bridge_line(line)
    item = app_mod.api_bridge_history(limit=30)["items"][0]
    assert item["ok"] is True and item["ms"] == 230
    assert item["checks"] == [{"device": "M121", "sent": 1, "read": 1}, {"device": "M461", "sent": 1, "read": 1}]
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
