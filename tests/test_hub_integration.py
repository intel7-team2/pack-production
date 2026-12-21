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
        assert plc.ops == [("B", "M121", [bit]), ("B", "M467", [0]), ("B", "M461", [1])]


def test_v1_missing_cell_only_sets_retry_before_done() -> None:
    """Only empty slots -> M467 (R3 RETRY-NG). Reversed or unclear cells as well -> FINAL-NG, M467 stays 0."""
    from src.judges import Vision1Judge

    def dets(*cells):
        xy = ((0, 0), (9, 0), (9, 9), (0, 9))
        return [{"cx": x, "cy": y, "cls": c, "conf": p} for (x, y), (c, p) in zip(xy, cells)]

    good = [("neg", 0.95), ("pos", 0.95), ("neg", 0.95), ("pos", 0.95)]
    judge = Vision1Judge(None, 0.85, ("neg", "pos", "neg", "pos"))
    empty, flipped, unsure = ("empty", 0.9), ("pos", 0.95), ("neg", 0.5)
    for cells, want in (([empty, *good[1:]], 1), ([empty, good[1], flipped, good[3]], 0),
                        ([empty, good[1], unsure, good[3]], 0), ([flipped, *good[1:]], 0), (good, 0)):
        res, ng, dbg = judge.evaluate(dets(*cells))
        plc = _RecordingPLC()
        write_result_then_done(plc, {"v1_pass": "M121", "v1_retry": "M467", "v1_done": "M461"}, res, ng, dbg["retry"])
        assert plc.ops[1:] == [("B", "M467", [want]), ("B", "M461", [1])]
    assert "retry" not in judge.evaluate(dets(*good)[:3])[2]  # a slot not seen at all = position problem, not retry


def test_v1_hub_report_names_the_empty_slots_of_a_retry_pack() -> None:
    """A RETRY-NG pack's report says which slot is empty and which cell it needs; other packs carry no fill."""
    from src.judges import Vision1Judge
    from src.vision_plc_bridge import hub_payload

    def dets(*cells):
        xy = ((0, 0), (9, 0), (9, 9), (0, 9))
        return [{"cx": x, "cy": y, "cls": c, "conf": 0.95} for (x, y), c in zip(xy, cells)]

    judge = Vision1Judge(None, 0.85, ("neg", "pos", "neg", "pos"))
    p = hub_payload(*judge.evaluate(dets("neg", "empty", "neg", "empty")), "logs/ng.jpg")
    assert p["result"] == "NG" and p["ng_code"] == 101 and p["retry"] is True and p["evidence"] == "logs/ng.jpg"
    assert p["cells"] == {"A": "neg", "B": "empty", "C": "neg", "D": "empty"}
    assert p["fill"] == [{"slot": "B", "want": "pos"}, {"slot": "D", "want": "pos"}]

    flipped = hub_payload(*judge.evaluate(dets("pos", "empty", "neg", "pos")))
    assert "fill" not in flipped and "retry" not in flipped and flipped["cells"]["B"] == "empty"
    ok = hub_payload(*judge.evaluate(dets("neg", "pos", "neg", "pos")))
    assert ok["result"] == "OK" and "fill" not in ok
    three = hub_payload(*judge.evaluate(dets("neg", "pos", "neg")))  # a slot not seen: no slot map at all
    assert "cells" not in three and "fill" not in three


def test_v1_clear_done_leaves_no_verdict_for_the_ladder() -> None:
    """.140 reads M461 + M121 as levels: on connect and when the trigger falls both go to 0."""
    import json

    devs = json.loads((Path(__file__).resolve().parents[1] / "configs" / "config.json").read_text(encoding="utf-8"))["plc"]["devices"]
    plc = _RecordingPLC()
    clear_done(plc, devs)
    assert plc.ops == [("B", "M461", [0]), ("B", "M121", [0]), ("B", "M467", [0])]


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
