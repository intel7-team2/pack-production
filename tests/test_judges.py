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

    # Empty slot -> 101, with the slot named, even when the empty one is below the threshold
    res, ng, dbg = judge.evaluate(
        [_det(100, 100, "pos"), _det(300, 100, "neg"), _det(300, 300, "pos"), _det(100, 300, "empty", 0.6)]
    )
    assert (res, ng, dbg["reason"]) == (RES_NG, NG_V1_CELL_COUNT, "셀 빠짐: D(왼쪽 아래)")

    # Reasons name every wrong slot; a good pack has none
    def why(a, b, c, d):
        res, ng, dbg = judge.evaluate([_det(100, 100, a), _det(300, 100, b), _det(300, 300, c), _det(100, 300, d)])
        return ng, dbg.get("reason")

    assert why("pos", "neg", "pos", "neg") == (NG_OK, None)
    assert why("pos", "neg", "neg", "neg") == (NG_V1_POLARITY_MISMATCH, "극성 반대: C(오른쪽 아래)")
    assert why("empty", "pos", "pos", "neg") == (NG_V1_CELL_COUNT, "셀 빠짐: A(왼쪽 위) / 극성 반대: B(오른쪽 위)")
    assert "90°" in why("neg", "pos", "neg", "pos")[1]

    # Exception in model.predict -> 999
    class BrokenModel:
        def predict(self, **kwargs):
            raise RuntimeError("GPU boom")

    res, ng, dbg = Vision1Judge(BrokenModel()).judge(np.zeros((480, 640, 3), dtype=np.uint8))
    assert (res, ng) == (RES_NG, NG_SYSTEM_ERR)
    assert "GPU boom" in dbg["error"]


def _six_cells():
    return [_det(x, y, cls) for x, y, cls in (
        (460, 180, "neg"), (640, 180, "pos"), (820, 180, "neg"),
        (820, 360, "pos"), (640, 360, "neg"), (460, 360, "pos"),
    )]


def test_six_cells_clockwise_and_each_fault():
    judge = Vision1Judge(None)
    dets = _six_cells()
    res, ng, dbg = judge.evaluate(dets[::-1])
    assert (res, ng) == (RES_PASS, NG_OK)
    assert list(dbg["slots"].values()) == dets
    for i, slot in enumerate("ABCDEF"):
        changed = dets.copy()
        changed[i] = dict(dets[i], cls="pos" if i % 2 == 0 else "neg")
        res, ng, dbg = judge.evaluate(changed)
        assert (res, ng) == (RES_NG, NG_V1_POLARITY_MISMATCH)
        assert slot + "(" in dbg["reason"]
        changed[i] = dict(dets[i], cls="empty")
        res, ng, dbg = judge.evaluate(changed)
        assert (res, ng, dbg["retry"]) == (RES_NG, NG_V1_CELL_COUNT, True)
        assert dbg["fill"] == [{"slot": slot, "want": dets[i]["cls"]}]
        changed[i] = dict(dets[i], conf=.84)
        assert judge.evaluate(changed)[:2] == (RES_NG, NG_V1_LOW_CONF)
        changed.pop(i)
        assert judge.evaluate(changed)[:2] == (RES_NG, NG_V1_CELL_COUNT)
    dets[2] = dict(dets[0])
    assert judge.evaluate(dets)[:2] == (RES_NG, NG_V1_CELL_COUNT)


def test_housing_prevents_partial_six_passing_as_four():
    from itertools import combinations

    judge = Vision1Judge(None, expected_cw=("neg", "pos", "neg", "pos"))
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    frame[60:470, 350:930] = 190
    six = _six_cells()
    assert judge.evaluate(six, frame)[:2] == (RES_PASS, NG_OK)
    for remaining in combinations(six, 4):
        assert judge.evaluate(list(remaining), frame)[:2] == (RES_NG, NG_V1_CELL_COUNT)

    four = [dict(six[i], cx=six[i]["cx"] + 90) for i in (0, 1, 4, 5)]
    frame[:] = 0
    assert judge.evaluate(four, frame)[:2] == (RES_NG, NG_V1_CELL_COUNT)
    frame[60:470, 420:860] = 190
    assert judge.evaluate(four, frame)[:2] == (RES_PASS, NG_OK)
    assert judge.evaluate(six, frame)[:2] == (RES_NG, NG_V1_CELL_COUNT)
