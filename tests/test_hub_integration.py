"""Tests for V1 hub reporting independence and log_ng fault isolation."""

from __future__ import annotations

from pathlib import Path

from src.hub_client import HubClient
from src.judges import RES_PASS
from src.vision_plc_bridge import clear_done, write_result_then_done


class _RecordingPLC:
    def __init__(self) -> None:
        self.ops: list[tuple[str, str, list[int]]] = []

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        self.ops.append(("W", headdevice, list(values)))

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.ops.append(("B", headdevice, list(values)))


def test_v1_write_result_before_done() -> None:
    plc = _RecordingPLC()
    devs = {"v1_result": "D100", "v1_busy": "M101", "v1_done": "M102"}
    write_result_then_done(plc, devs, RES_PASS, 0)
    assert plc.ops == [
        ("W", "D100", [1, 0]),
        ("B", "M101", [0]),
        ("B", "M102", [1]),
    ]


def test_v1_hub_client_unreachable_never_raises(tmp_path: Path) -> None:
    hub = HubClient("http://127.0.0.1:9", "V1", tmp_path / "v1_events.jsonl", timeout_s=0.2).start()
    try:
        rid = hub.report("pack.inspected", {"result": "OK", "ng_code": 0})
        assert rid
        assert (tmp_path / "v1_events.jsonl").exists()
    finally:
        hub.stop(flush_s=0.1)


def test_v1_on_plc140_writes_pass_bit_then_done_only() -> None:
    """.140: PASS bit M121 before DONE M461; no busy/result words (the ladder has none)."""
    import json

    devs = json.loads((Path(__file__).resolve().parents[1] / "configs" / "config.json").read_text(encoding="utf-8"))["plc"]["devices"]
    for res, bit in ((RES_PASS, 1), (2, 0)):
        plc = _RecordingPLC()
        write_result_then_done(plc, devs, res, 0 if res == RES_PASS else 101)
        assert plc.ops == [("B", "M121", [bit]), ("B", "M461", [1])]


def test_v1_clear_done_leaves_no_verdict_for_the_ladder() -> None:
    """.140 reads M461 + M121 as levels: on connect and when the trigger falls both go to 0."""
    import json

    devs = json.loads((Path(__file__).resolve().parents[1] / "configs" / "config.json").read_text(encoding="utf-8"))["plc"]["devices"]
    plc = _RecordingPLC()
    clear_done(plc, devs)
    assert plc.ops == [("B", "M461", [0]), ("B", "M121", [0])]


def test_station_passes_hub_only_for_real_line_runs(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    import station.app as app_mod

    started: list[list[str]] = []
    monkeypatch.setattr(app_mod.BRIDGE, "start", started.append)
    monkeypatch.setattr(app_mod.CAMERAS, "release_all", lambda: None)
    monkeypatch.setattr(app_mod, "resolve_index", lambda cam: 0)
    monkeypatch.setattr(app_mod, "check_plc_config", lambda plc: None)
    client = TestClient(app_mod.app)

    def command(mock_cam: bool, mock_plc: bool) -> list[str]:
        r = client.post("/api/bridge/start", json={"mock_cam": mock_cam, "mock_plc": mock_plc})
        assert r.status_code == 200
        return started[-1]

    monkeypatch.setenv("PACK_HUB_URL", "http://127.0.0.1:9")
    assert command(False, False)[-2:] == ["--hub", "http://127.0.0.1:9"]
    assert "--hub" not in command(False, True)
    assert "--hub" not in command(True, True)
    monkeypatch.delenv("PACK_HUB_URL")
    assert "--hub" not in command(False, False)
