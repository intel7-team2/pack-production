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
