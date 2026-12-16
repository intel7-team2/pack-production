"""Camera selection: identical cameras are told apart by device path, not by index."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import src.camera_utils as cu
import station.app as app_mod

DEVICES = [
    {"index": 0, "name": "Cam RGB", "device_path": r"\\?\usb#side"},
    {"index": 3, "name": "Cam RGB", "device_path": r"\\?\usb#top"},
]


def test_path_wins_over_stale_index(monkeypatch) -> None:
    monkeypatch.setattr(cu, "list_msmf_devices", lambda: DEVICES)
    assert cu.resolve_index({"index": 0, "device_path": r"\\?\USB#TOP"}) == 3


def test_missing_device_is_an_error_not_the_other_camera(monkeypatch) -> None:
    monkeypatch.setattr(cu, "list_msmf_devices", lambda: DEVICES[:1])
    with pytest.raises(RuntimeError):
        cu.resolve_index({"index": 0, "device_path": r"\\?\usb#top"})


def test_index_is_used_without_path_or_with_dshow() -> None:
    assert cu.resolve_index({"index": 2, "device_path": ""}) == 2
    assert cu.resolve_index({"index": 1, "backend": "dshow", "device_path": r"\\?\usb#top"}) == 1


def test_select_endpoint_saves_only_the_camera(tmp_path, monkeypatch) -> None:
    before = app_mod._load_config()
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(before), encoding="utf-8")
    monkeypatch.setattr(app_mod, "CONFIG_PATH", cfg_path)
    r = TestClient(app_mod.app).post("/api/camera/select", json={"index": 7, "device_path": "x"})
    assert r.status_code == 200
    after = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert (after["cameras"]["v1"]["index"], after["cameras"]["v1"]["device_path"]) == (7, "x")
    after["cameras"] = before["cameras"]
    assert after == before


def test_start_says_when_the_chosen_camera_is_unplugged(monkeypatch) -> None:
    import station.app as app_mod

    cfg = {"cameras": {"v1": {"index": 0, "device_path": "usb#v1"}}, "plc": app_mod._load_config()["plc"]}
    other = {"index": 0, "name": "D435 RGB", "device_path": "usb#r1"}
    depth = {"index": 1, "name": "D435 Depth", "device_path": "usb#r1d"}
    started = []
    monkeypatch.setattr(app_mod, "_load_config", lambda: cfg)
    monkeypatch.setattr(app_mod.BRIDGE, "start", started.append)
    client = TestClient(app_mod.app)

    for mod in ("station.app", "src.camera_utils"):
        monkeypatch.setattr(f"{mod}.list_msmf_devices", lambda: [other, depth])
    assert client.get("/api/camera/connected").json() == {
        "known": True, "connected": False, "cameras": [{"name": "D435 RGB", "selected": False}]}
    r = client.post("/api/bridge/start", json={"mock_cam": False, "mock_plc": True})
    assert r.status_code == 400 and "연결되어 있지 않습니다" in r.json()["detail"] and not started

    monkeypatch.setattr("station.app.list_msmf_devices", lambda: [other, {**other, "device_path": "USB#V1"}])
    assert client.get("/api/camera/connected").json()["connected"] is True
