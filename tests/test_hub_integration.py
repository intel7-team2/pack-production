"""Tests for V2 .130 register ordering and hub reporting independence."""

from __future__ import annotations

from pathlib import Path

from src.hub_client import HubClient
from src.judges import RES_PASS
from src.vision_plc_bridge import write_result_then_done


class _RecordingPLC:
    def __init__(self) -> None:
        self.ops: list[tuple[str, str, list[int]]] = []

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        self.ops.append(("W", headdevice, list(values)))

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.ops.append(("B", headdevice, list(values)))


def test_v2_write_result_and_m122_before_m463_done() -> None:
    plc = _RecordingPLC()
    devs = {"v2_result": "D256", "v2_pass": "M122", "v2_busy": "M464", "v2_done": "M463"}
    write_result_then_done(plc, devs, RES_PASS, 0)
    assert plc.ops == [
        ("W", "D256", [1, 0]),
        ("B", "M122", [1]),
        ("B", "M464", [0]),
        ("B", "M463", [1]),
    ]


def test_v2_hub_client_unreachable_never_raises(tmp_path: Path) -> None:
    hub = HubClient("http://127.0.0.1:9", "V2", tmp_path / "v2_events.jsonl", timeout_s=0.2).start()
    try:
        rid = hub.report("pack.inspected", {"result": "OK", "ng_code": 0})
        assert rid
        assert (tmp_path / "v2_events.jsonl").exists()
    finally:
        hub.stop(flush_s=0.1)


def test_station_health_exposes_hub_url_and_boolean_only(monkeypatch) -> None:
    import json
    from station.app import BridgeStartReq, api_health

    monkeypatch.setenv("PACK_HUB_URL", "http://127.0.0.1:8771")
    monkeypatch.setenv("PACK_HUB_TOKEN", "SECRET_SHOULD_NOT_LEAK")
    body = api_health()
    assert body["hub_url_env"] == "http://127.0.0.1:8771"
    assert body["hub_token_configured"] is True
    assert "SECRET_SHOULD_NOT_LEAK" not in json.dumps(body)
    req = BridgeStartReq(mock_cam=False, mock_plc=False, hub_url="http://127.0.0.1:8771")
    assert req.hub_url == "http://127.0.0.1:8771"


def test_station_logs_pass_and_ng_summary(tmp_path: Path, monkeypatch) -> None:
    import json
    import numpy as np
    from src.judges import RES_NG, RES_PASS, NG_V2_LID_LIFTED
    from src.vision_plc_bridge import log_ng
    import station.app as st_app

    ng_dir = tmp_path / "ng_ev"
    lcfg = {"ng_dir": str(ng_dir), "save_pass": True, "max_files": 50}
    frame = np.full((720, 1280, 3), 180, dtype=np.uint8)
    p1 = log_ng(lcfg, "V2", frame, RES_PASS, 0, {"lift_px": 0.5, "lift_max_px": 10})
    p2 = log_ng(lcfg, "V2", frame, RES_NG, NG_V2_LID_LIFTED, {"lift_px": 14.0, "lift_max_px": 10})
    assert p1 is not None and p2 is not None

    cfg = json.loads((Path(st_app.CONFIG_PATH)).read_text(encoding="utf-8"))
    assert cfg["logging"]["save_pass"] is True
    cfg_patched = {**cfg, "logging": lcfg}
    monkeypatch.setattr(st_app, "_load_config", lambda: cfg_patched)

    out = st_app.api_logs_ng(limit=24)
    assert out["counts"]["pass"] == 1
    assert out["counts"]["ng"] == 1
    assert out["counts"]["total"] == 2
    assert len(out["items"]) == 2
    assert out["latest"] is not None
    assert "ng_label" in out["latest"]["meta"]
