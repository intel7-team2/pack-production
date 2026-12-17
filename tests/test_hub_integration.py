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


def test_plc_trace_recorder_and_readback_mismatch(tmp_path: Path, monkeypatch) -> None:
    import json
    from src.vision_plc_bridge import MockPLC, PlcTraceRecorder, write_result_then_done
    import station.app as st_app

    cfg = json.loads(Path(st_app.CONFIG_PATH).read_text(encoding="utf-8"))
    devs = cfg["plc"]["devices"]

    class _HeadlessMockPLC(MockPLC):
        def _cli(self) -> None:
            return

    plc = _HeadlessMockPLC(devs)
    trace_file = tmp_path / "plc_trace.json"
    rec = PlcTraceRecorder(trace_file, devs, "192.168.3.130", 5020, False, True)
    rec.connected = True
    plc.bits["M507"] = 1
    plc.words["D710"] = 6

    write_result_then_done(plc, devs, RES_PASS, 0, {"lift_px": 1.0, "lift_max_px": 10})
    rec.record_verdict_tx(RES_PASS, 0, {"lift_px": 1.0, "lift_max_px": 10})
    rec.refresh_from_plc(plc, log_read=True)
    assert rec.mismatches() == []
    assert rec.monitor["M507"] == 1
    assert rec.monitor["D710"] == 6

    # Simulate PLC side differing from last TX
    plc.words["D256"] = 2
    rec.refresh_from_plc(plc, log_read=True)
    mm = rec.mismatches()
    assert any(m["device"] == "D256" and m["tx"] == 1 and m["actual"] == 2 for m in mm)
    rec.flush()

    monkeypatch.setattr(st_app, "TRACE_PATH", trace_file)
    api_out = st_app.api_plc_trace()
    assert api_out["connected"] is True
    assert api_out["monitor"]["M507"] == 1
    assert len(api_out["events"]) >= 2


def test_station_clear_ng_logs_and_tab04_ui(tmp_path: Path, monkeypatch) -> None:
    import json
    import numpy as np
    from src.vision_plc_bridge import log_ng
    import station.app as st_app

    ng_dir = tmp_path / "ng_ev"
    ng_dir.mkdir(parents=True, exist_ok=True)
    (ng_dir / ".gitkeep").write_text("", encoding="utf-8")
    frame = np.full((720, 1280, 3), 180, dtype=np.uint8)
    log_ng({"ng_dir": str(ng_dir), "save_pass": True, "max_files": 50}, "V2", frame, RES_PASS, 0, {})

    cfg = json.loads(Path(st_app.CONFIG_PATH).read_text(encoding="utf-8"))
    monkeypatch.setattr(st_app, "_load_config", lambda: {**cfg, "logging": {"ng_dir": str(ng_dir), "save_pass": True}})

    cleared = st_app.api_logs_ng_clear()
    assert cleared["deleted_images"] == 1
    assert cleared["deleted_meta"] == 1
    assert (ng_dir / ".gitkeep").is_file()
    assert st_app.api_logs_ng()["counts"]["total"] == 0

    html = (Path(st_app.STATIC_DIR) / "index.html").read_text(encoding="utf-8")
    assert "config.json 저장" not in html
    assert "지금은 안 써도 되는 화면입니다" not in html
    assert "PLC 레지스터 · 통신 기록 모니터" in html
    assert "기록 비우기" in html
    assert "renderTraceEvents" in html
    root = Path(st_app.ROOT_DIR)
    assert (root / "run_line.bat").is_file()
    assert not (root / "run_station.bat").exists()
    assert "--no-access-log" in (root / "run_line.ps1").read_text(encoding="utf-8")
