"""Unit tests for Vision2Judge (lid presence + lid top-edge height)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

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

ROOT_DIR = Path(__file__).resolve().parent.parent


def _calib() -> dict:
    return json.loads((ROOT_DIR / "configs" / "v2_roi_calib.json").read_text(encoding="utf-8"))


def _sample(name: str) -> np.ndarray:
    img = imread_unicode(ROOT_DIR / "samples" / "v2" / name)
    assert img is not None, f"Missing sample: {name}"
    return img


def test_v2_samples_all_four_cases() -> None:
    judge = Vision2Judge(_calib())
    cases = [
        ("01_seated_pass.png", RES_PASS, NG_OK),
        ("02_wrong_dir_tilted_ng202.png", RES_NG, NG_V2_LID_LIFTED),
        ("03_lifted_ng202.png", RES_NG, NG_V2_LID_LIFTED),
        ("04_missing_ng201.png", RES_NG, NG_V2_LID_MISSING),
    ]
    for fname, exp_res, exp_ng in cases:
        res, ng, dbg = judge.judge(_sample(fname))
        assert (res, ng) == (exp_res, exp_ng), f"{fname}: {dbg}"


def test_v2_wrong_dir_reports_tilt_and_where() -> None:
    _, _, dbg = Vision2Judge(_calib()).judge(_sample("02_wrong_dir_tilted_ng202.png"))
    assert dbg["lift_px"] >= 12
    assert dbg["tilt_px"] > 8  # left side higher than right
    assert dbg["lift_x"] < 250


def test_v2_seated_survives_noise_and_light_change() -> None:
    rng = np.random.default_rng(0)
    img = _sample("01_seated_pass.png").astype(np.int16)
    noisy = np.clip(img + rng.normal(0, 6, img.shape) + 8, 0, 255).astype(np.uint8)
    res, ng, dbg = Vision2Judge(_calib()).judge(noisy)
    assert (res, ng) == (RES_PASS, NG_OK), dbg
    assert abs(dbg["lift_px"]) <= 2


def test_v2_small_lift_under_limit_passes_and_over_limit_fails() -> None:
    img = _sample("01_seated_pass.png")
    judge = Vision2Judge(_calib())  # lift_max_px = 4
    up3 = np.roll(img, -3, axis=0)
    up6 = np.roll(img, -6, axis=0)
    assert judge.judge(up3)[:2] == (RES_PASS, NG_OK)
    assert judge.judge(up6)[:2] == (RES_NG, NG_V2_LID_LIFTED)


def test_v2_measure_reference_and_mm() -> None:
    cal = _calib()
    cal.pop("ref_edge_y")
    m = Vision2Judge.measure_reference(cal, _sample("01_seated_pass.png"))
    assert m["ref_edge_y"] == pytest.approx(220, abs=1)
    with pytest.raises(ValueError, match="윗선"):
        Vision2Judge.measure_reference(cal, _sample("04_missing_ng201.png"))

    cal = _calib()
    cal["px_per_mm"] = 8.0
    _, _, dbg = Vision2Judge(cal).judge(_sample("03_lifted_ng202.png"))
    assert dbg["lift_mm"] == pytest.approx(2.5, abs=0.2)


def test_v2_validate_calib() -> None:
    cal = _calib()
    cal["ref_edge_y"] = 182  # too close to edge_roi top (180)
    with pytest.raises(ValueError, match="edge_roi"):
        Vision2Judge.validate_calib(cal)
    old = {"mid_roi": [1, 1, 9, 9], "top_roi": [1, 1, 9, 9], "dir_roi": [1, 20, 9, 29]}
    with pytest.raises(ValueError, match="예전 형식"):
        Vision2Judge.validate_calib(old)


def test_v2_roi_outside_frame_is_system_error() -> None:
    cal = _calib()
    cal["edge_roi"] = [700, 900, 800, 990]
    cal["ref_edge_y"] = 950
    res, ng, _ = Vision2Judge(cal).judge(_sample("01_seated_pass.png"))
    assert (res, ng) == (RES_NG, NG_SYSTEM_ERR)
