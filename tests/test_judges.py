"""Unit tests for Vision2Judge."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.judges import (
    NG_OK,
    NG_V2_LID_LIFTED,
    NG_V2_LID_MISSING,
    NG_V2_WRONG_DIR_NOT_0DEG,
    RES_NG,
    RES_PASS,
    Vision2Judge,
    imread_unicode,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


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
