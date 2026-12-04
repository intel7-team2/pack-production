"""Unit tests for dataset auditing, leakage detection, and Roboflow ZIP import."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from PIL import Image

from src.dataset_tools import audit_dataset, delete_sample, import_roboflow_zip, save_sample_labels, sync_data_yaml


def _make_png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


def _write_sample(ds: Path, split: str, stem: str, img_bytes: bytes, label_txt: str | None) -> None:
    (ds / split / "images").mkdir(parents=True, exist_ok=True)
    (ds / split / "labels").mkdir(parents=True, exist_ok=True)
    (ds / split / "images" / f"{stem}.png").write_bytes(img_bytes)
    if label_txt is not None:
        (ds / split / "labels" / f"{stem}.txt").write_text(label_txt, encoding="utf-8")


VALID_4_BOXES = (
    "0 0.25 0.25 0.2 0.2\n"
    "1 0.75 0.25 0.2 0.2\n"
    "0 0.75 0.75 0.2 0.2\n"
    "1 0.25 0.75 0.2 0.2\n"
)


def test_audit_clean_and_errors(tmp_path: Path) -> None:
    ds = tmp_path / "ds"
    sync_data_yaml(ds)
    _write_sample(ds, "train", "t1", _make_png_bytes((10, 20, 30)), VALID_4_BOXES)
    _write_sample(ds, "val", "v1", _make_png_bytes((40, 50, 60)), VALID_4_BOXES)

    ok_report = audit_dataset(ds)
    assert ok_report["ready_for_training"] is True
    assert ok_report["errors"] == []
    assert ok_report["splits"]["train"]["class_counts"] == {"pos": 2, "neg": 2, "empty": 0}

    # Missing label
    _write_sample(ds, "train", "t2_nolabel", _make_png_bytes((70, 80, 90)), None)
    rep2 = audit_dataset(ds)
    assert rep2["ready_for_training"] is False
    assert any("라벨 누락" in e for e in rep2["errors"])

    # Invalid class ID
    _write_sample(ds, "train", "t2_nolabel", _make_png_bytes((70, 80, 90)), "9 0.5 0.5 0.2 0.2\n")
    rep3 = audit_dataset(ds)
    assert rep3["ready_for_training"] is False
    assert any("미지원 클래스 ID 9" in e for e in rep3["errors"])


def test_audit_detects_leakage_and_rf_augmentation(tmp_path: Path) -> None:
    ds = tmp_path / "ds_leak"
    sync_data_yaml(ds)
    same_bytes = _make_png_bytes((111, 222, 33))
    _write_sample(ds, "train", "pack01.rf.aaa111", same_bytes, VALID_4_BOXES)
    _write_sample(ds, "train", "pack01.rf.bbb222", _make_png_bytes((12, 34, 56)), VALID_4_BOXES)
    _write_sample(ds, "val", "pack01_dup", same_bytes, VALID_4_BOXES)

    rep = audit_dataset(ds)
    assert rep["ready_for_training"] is False
    assert len(rep["cross_split_leaks"]) == 1
    assert any("데이터 누수" in e for e in rep["errors"])
    assert any("Roboflow 증강" in w for w in rep["warnings"])


def test_import_roboflow_zip_maps_valid_and_remaps_classes(tmp_path: Path) -> None:
    ds = tmp_path / "ds_rf"
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        # Swapped class order in source Roboflow export: 0=empty, 1=pos, 2=neg
        zf.writestr("data.yaml", "names: ['empty', 'pos', 'neg']\n")
        zf.writestr("train/images/tr1.png", _make_png_bytes((1, 2, 3)))
        zf.writestr("train/labels/tr1.txt", "1 0.25 0.25 0.2 0.2\n2 0.75 0.25 0.2 0.2\n0 0.75 0.75 0.2 0.2\n2 0.25 0.75 0.2 0.2\n")
        zf.writestr("valid/images/va1.png", _make_png_bytes((4, 5, 6)))
        zf.writestr("valid/labels/va1.txt", "1 0.25 0.25 0.2 0.2\n2 0.75 0.25 0.2 0.2\n1 0.75 0.75 0.2 0.2\n2 0.25 0.75 0.2 0.2\n")

    res = import_roboflow_zip(zbuf.getvalue(), ds, clear_existing=True)
    assert res["imported"]["train_images"] == 1
    assert res["imported"]["val_images"] == 1
    assert res["class_remap"] == {0: 2, 1: 0, 2: 1}
    assert res["audit"]["ready_for_training"] is True
    assert res["audit"]["splits"]["val"]["class_counts"] == {"pos": 2, "neg": 2, "empty": 0}


def test_save_sample_labels_and_delete(tmp_path: Path) -> None:
    ds = tmp_path / "ds_lbl"
    sync_data_yaml(ds)
    _write_sample(ds, "train", "s1", _make_png_bytes((5, 5, 5)), None)
    _write_sample(ds, "val", "v1", _make_png_bytes((9, 9, 9)), VALID_4_BOXES)

    res = save_sample_labels(
        ds,
        "train",
        "s1.png",
        [
            {"cls_id": 0, "cx": 0.3, "cy": 0.3, "w": 0.2, "h": 0.2},
            {"cls_id": 1, "cx": 0.7, "cy": 0.3, "w": 0.2, "h": 0.2},
            {"cls_id": 0, "cx": 0.7, "cy": 0.7, "w": 0.2, "h": 0.2},
            {"cls_id": 1, "cx": 0.3, "cy": 0.7, "w": 0.2, "h": 0.2},
        ],
    )
    assert res["box_count"] == 4
    assert audit_dataset(ds)["ready_for_training"] is True

    delete_sample(ds, "train", "s1.png")
    assert not (ds / "train" / "images" / "s1.png").exists()
    assert not (ds / "train" / "labels" / "s1.txt").exists()
