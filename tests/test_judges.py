"""Unit tests for Vision1Judge."""

from __future__ import annotations

import numpy as np

from src.judges import (
    NG_OK,
    NG_SYSTEM_ERR,
    NG_V1_CELL_COUNT,
    NG_V1_LOW_CONF,
    NG_V1_POLARITY_MISMATCH,
    RES_NG,
    RES_PASS,
    Vision1Judge,
)


def _det(cx: float, cy: float, cls: str, conf: float = 0.95) -> dict:
    return {"cx": cx, "cy": cy, "w": 40.0, "h": 40.0, "cls": cls, "conf": conf}


def test_v1_clockwise_pass() -> None:
    judge = Vision1Judge(model=None, conf_thresh=0.85, expected_cw=("pos", "neg", "pos", "neg"))
    # A=(100,100) pos, B=(300,100) neg, C=(300,300) pos, D=(100,300) neg
    dets = [_det(300, 300, "pos"), _det(100, 100, "pos"), _det(100, 300, "neg"), _det(300, 100, "neg")]
    res, ng, dbg = judge.evaluate(dets)
    assert (res, ng) == (RES_PASS, NG_OK)
    assert dbg["cw"] == ["pos", "neg", "pos", "neg"]


def test_v1_clockwise_default_pos_neg_pass() -> None:
    judge = Vision1Judge(model=None, conf_thresh=0.85)  # default: [pos, neg, pos, neg]
    dets = [_det(100, 100, "pos"), _det(300, 100, "neg"), _det(300, 300, "pos"), _det(100, 300, "neg")]
    res, ng, dbg = judge.evaluate(dets)
    assert (res, ng) == (RES_PASS, NG_OK)
    assert dbg["cw"] == ["pos", "neg", "pos", "neg"]
    # the mirrored arrangement (top-left = neg) is reversed polarity
    flipped = [dict(d, cls="neg" if d["cls"] == "pos" else "pos") for d in dets]
    assert judge.evaluate(flipped)[:2] == (RES_NG, NG_V1_POLARITY_MISMATCH)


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
