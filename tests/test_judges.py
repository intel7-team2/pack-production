"""Unit tests for Vision1Judge and Vision2Judge."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.judges import (
    NG_OK,
    NG_SYSTEM_ERR,
    NG_V1_CELL_COUNT,
    NG_V1_LOW_CONF,
    NG_V1_POLARITY_MISMATCH,
    NG_V2_LID_LIFTED,
    NG_V2_LID_MISSING,
    NG_V2_WRONG_DIR_NOT_0DEG,
    RES_NG,
    RES_PASS,
    Vision1Judge,
    Vision2Judge,
    imread_unicode,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def _det(cx: float, cy: float, cls: str, conf: float = 0.95) -> dict:
    return {"cx": cx, "cy": cy, "w": 40.0, "h": 40.0, "cls": cls, "conf": conf}


def test_v1_clockwise_pass() -> None:
    judge = Vision1Judge(model=None, conf_thresh=0.85, expected_cw=("pos", "neg", "pos", "neg"))
    # A=(100,100) pos, B=(300,100) neg, C=(300,300) pos, D=(100,300) neg
    dets = [_det(300, 300, "pos"), _det(100, 100, "pos"), _det(100, 300, "neg"), _det(300, 100, "neg")]
    res, ng, dbg = judge.evaluate(dets)
    assert (res, ng) == (RES_PASS, NG_OK)
    assert dbg["cw"] == ["pos", "neg", "pos", "neg"]


def test_v1_clockwise_standard_neg_pos_pass() -> None:
    judge = Vision1Judge(model=None, conf_thresh=0.85)  # default: [neg, pos, neg, pos]
    dets = [_det(100, 100, "neg"), _det(300, 100, "pos"), _det(300, 300, "neg"), _det(100, 300, "pos")]
    res, ng, dbg = judge.evaluate(dets)
    assert (res, ng) == (RES_PASS, NG_OK)
    assert dbg["cw"] == ["neg", "pos", "neg", "pos"]


def test_v1_rejects_row_major_trap() -> None:
    """Row-major [A,B,D,C] = [pos,neg,pos,neg] has CW [pos,neg,neg,pos] -> MUST be NG 102."""
    judge = Vision1Judge(model=None, conf_thresh=0.85, expected_cw=("pos", "neg", "pos", "neg"))
    dets = [
        _det(100, 100, "pos"),  # A
        _det(300, 100, "neg"),  # B
        _det(100, 300, "pos"),  # D (row-major 3rd!)
        _det(300, 300, "neg"),  # C (row-major 4th!)
    ]
    res, ng, dbg = judge.evaluate(dets)
    assert (res, ng) == (RES_NG, NG_V1_POLARITY_MISMATCH)
    assert dbg["cw"] == ["pos", "neg", "neg", "pos"]


def test_v1_count_low_conf_empty_and_exception() -> None:
    judge = Vision1Judge(model=None, conf_thresh=0.85)
    # Cell count != 4 -> 101
    res, ng, _ = judge.evaluate([_det(100, 100, "pos"), _det(300, 100, "neg"), _det(300, 300, "pos")])
    assert (res, ng) == (RES_NG, NG_V1_CELL_COUNT)

    # Low conf < 0.85 -> 103
    res, ng, _ = judge.evaluate(
        [_det(100, 100, "pos", 0.95), _det(300, 100, "neg", 0.84), _det(300, 300, "pos", 0.95), _det(100, 300, "neg", 0.95)]
    )
    assert (res, ng) == (RES_NG, NG_V1_LOW_CONF)

    # Empty slot -> 102
    res, ng, _ = judge.evaluate(
        [_det(100, 100, "pos"), _det(300, 100, "neg"), _det(300, 300, "pos"), _det(100, 300, "empty")]
    )
    assert (res, ng) == (RES_NG, NG_V1_POLARITY_MISMATCH)

    # Exception in model.predict -> 999
    class BrokenModel:
        def predict(self, **kwargs):
            raise RuntimeError("GPU boom")

    res, ng, dbg = Vision1Judge(BrokenModel()).judge(np.zeros((480, 640, 3), dtype=np.uint8))
    assert (res, ng) == (RES_NG, NG_SYSTEM_ERR)
    assert "GPU boom" in dbg["error"]


def test_v2_samples_all_four_cases() -> None:
    calib = json.loads((ROOT_DIR / "configs" / "v2_roi_calib.json").read_text(encoding="utf-8"))
    judge = Vision2Judge(calib)

    cases = [
        ("01_0deg_pass.png", RES_PASS, NG_OK),
        ("02_180deg_ng203.png", RES_NG, NG_V2_WRONG_DIR_NOT_0DEG),
        ("03_lifted_ng202.png", RES_NG, NG_V2_LID_LIFTED),
        ("04_missing_ng201.png", RES_NG, NG_V2_LID_MISSING),
    ]
    for fname, exp_res, exp_ng in cases:
        img = imread_unicode(ROOT_DIR / "samples" / "v2" / fname)
        assert img is not None, f"Missing sample: {fname}"
        res, ng, _ = judge.judge(img)
        assert (res, ng) == (exp_res, exp_ng), f"Failed for {fname}"


def test_v2_validate_calib_rejects_small_gap() -> None:
    bad_calib = {
        "mid_roi": [160, 250, 240, 290],
        "top_roi": [150, 195, 490, 250],
        "dir_roi": [280, 255, 360, 285],  # gap = 255 - 250 = 5 < 10
        "backdrop_luma": 225,
        "diff_thresh": 45,
        "mid_min_fill_pct": 60.0,
        "top_max_intrusion_pct": 5.0,
        "dir_max_luma": 65.0,
    }
    with pytest.raises(ValueError, match="10px"):
        Vision2Judge.validate_calib(bad_calib)
