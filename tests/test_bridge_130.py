"""Tests for .130 PLC address mapping and race-free handshake in vision_plc_bridge."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.judges import (
    NG_OK,
    NG_SYSTEM_ERR,
    NG_V2_LID_LIFTED,
    NG_V2_LID_MISSING,
    RES_NG,
    RES_PASS,
    Vision2Judge,
    imread_unicode,
)
from src.vision_plc_bridge import MockPLC, write_result_then_done

ROOT_DIR = Path(__file__).resolve().parent.parent


class RecordingPLC(MockPLC):
    """MockPLC that asserts D256/D257, M122, M246..M249 are written BEFORE M463=1."""

    def __init__(self, devs: dict[str, str]):
        super().__init__(devs, stop_event=None)
        self.events: list[tuple[str, str, list[int]]] = []
        self.snapshot_at_done: dict[str, Any] = {}

    def _cli(self) -> None:  # disable stdin thread during unit tests
        return

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        self.events.append(("W", headdevice, list(values)))
        super().batchwrite_wordunits(headdevice, values)

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.events.append(("B", headdevice, list(values)))
        if headdevice == self.devs["v2_done"] and values[0] == 1:
            self.snapshot_at_done = {
                "words": dict(self.words),
                "bits": dict(self.bits),
            }
        super().batchwrite_bitunits(headdevice, values)


def _load_cfg() -> dict[str, Any]:
    return json.loads((ROOT_DIR / "configs" / "config.json").read_text(encoding="utf-8"))


def test_config_matches_130_addresses_without_hmi_collision() -> None:
    cfg = _load_cfg()
    plc = cfg["plc"]
    devs = plc["devices"]
    assert plc["ip"] == "192.168.3.130"
    assert devs["v2_trig"] == "M462"
    assert devs["v2_done"] == "M463"
    assert devs["v2_pass"] == "M122"
    assert devs["v2_result"] == "D256"
    assert devs["v2_ng_code"] == "D257"
    assert devs["v2_chk_exist"] == "M246"
    assert devs["v2_chk_dir"] == "M247"
    assert devs["v2_chk_lift"] == "M248"
    assert devs["v2_chk_tilt"] == "M249"

    forbidden_overlap = {"M105", "M106", "M107", "M110", "M112", "M113", "D105", "D106"}
    assert forbidden_overlap.isdisjoint(set(devs.values()))


def test_write_result_then_done_all_verdicts_and_ordering() -> None:
    cfg = _load_cfg()
    devs = cfg["plc"]["devices"]
    judge = Vision2Judge(cfg["v2"]["default_calib"])

    cases = [
        ("01_seated_pass.png", RES_PASS, NG_OK, 1, [1, 1, 1, 1]),
        ("02_wrong_dir_tilted_ng202.png", RES_NG, NG_V2_LID_LIFTED, 0, [1, 0, 0, 0]),
        ("03_lifted_ng202.png", RES_NG, NG_V2_LID_LIFTED, 0, [1, 0, 0, 1]),
        ("04_missing_ng201.png", RES_NG, NG_V2_LID_MISSING, 0, [0, 0, 0, 0]),
    ]

    for fname, exp_res, exp_ng, exp_pass, exp_chks in cases:
        img = imread_unicode(ROOT_DIR / "samples" / "v2" / fname)
        assert img is not None
        res, ng, dbg = judge.judge(img)
        assert (res, ng) == (exp_res, exp_ng)

        plc = RecordingPLC(devs)
        plc.bits[devs["v2_busy"]] = 1
        write_result_then_done(plc, devs, res, ng, dbg)

        # Must already be written BEFORE M463=1 arrived
        snap_w = plc.snapshot_at_done["words"]
        snap_b = plc.snapshot_at_done["bits"]
        assert snap_w["D256"] == exp_res
        assert snap_w["D257"] == exp_ng
        assert snap_b["M122"] == exp_pass
        assert [snap_b[f"M{246 + i}"] for i in range(4)] == exp_chks
        assert snap_b[devs["v2_busy"]] == 0
        assert plc.bits["M463"] == 1


def test_write_result_then_done_system_error() -> None:
    cfg = _load_cfg()
    devs = cfg["plc"]["devices"]
    plc = RecordingPLC(devs)
    write_result_then_done(plc, devs, RES_NG, NG_SYSTEM_ERR, {"error": "cam failed"})

    assert plc.snapshot_at_done["words"]["D256"] == RES_NG
    assert plc.snapshot_at_done["words"]["D257"] == NG_SYSTEM_ERR
    assert plc.snapshot_at_done["bits"]["M122"] == 0
    assert [plc.snapshot_at_done["bits"][f"M{246 + i}"] for i in range(4)] == [0, 0, 0, 0]
    assert plc.bits["M463"] == 1
