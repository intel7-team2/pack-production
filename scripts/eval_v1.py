"""scripts/eval_v1.py — Evaluate trained V1 YOLOv8n model + Vision1Judge clockwise checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.dataset_tools import IMAGE_EXTS, sync_data_yaml
from src.judges import NG_LABELS, RES_PASS, Vision1Judge, imread_unicode


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate V1 YOLOv8n weights & Vision1Judge")
    ap.add_argument("--weights", default="models/v1_cell_polarity_best.pt")
    ap.add_argument("--data", default="datasets/v1_cell_polarity/data.yaml")
    ap.add_argument("--source", default=None, help="별도 이미지 폴더 지정 시 YOLO val 대신 이미지별 판정만 수행")
    ap.add_argument("--conf", type=float, default=0.85)
    ap.add_argument("--out", default="runs/eval/eval_report.json")
    args = ap.parse_args()

    from ultralytics import YOLO

    w_path = Path(args.weights)
    if not w_path.is_absolute():
        w_path = (ROOT_DIR / w_path).resolve()
    if not w_path.is_file():
        raise FileNotFoundError(f"가중치 파일이 없습니다: {w_path}")

    model = YOLO(str(w_path))
    config = json.loads((ROOT_DIR / "configs/config.json").read_text(encoding="utf-8"))
    judge = Vision1Judge.from_config(model, config["v1"], args.conf)

    summary: dict[str, Any] = {"weights": w_path.as_posix(), "conf_thresh": args.conf}

    if args.source:
        src_dir = Path(args.source).resolve()
    else:
        data_yaml = Path(args.data)
        if not data_yaml.is_absolute():
            data_yaml = (ROOT_DIR / data_yaml).resolve()
        data_yaml = sync_data_yaml(data_yaml.parent)
        val_res = model.val(data=str(data_yaml), imgsz=640, verbose=False)
        cm = val_res.confusion_matrix.matrix
        pos_neg = int(round(float(cm[1, 0]))) + int(round(float(cm[0, 1])))
        summary["yolo_val"] = {
            "precision": round(float(val_res.box.mp), 4),
            "recall": round(float(val_res.box.mr), 4),
            "mAP50": round(float(val_res.box.map50), 4),
            "pos_neg_confusion": pos_neg,
        }
        src_dir = data_yaml.parent / "val" / "images"

    imgs = sorted([p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]) if src_dir.is_dir() else []
    results: list[dict[str, Any]] = []
    pass_cnt = 0
    for p in imgs:
        frame = imread_unicode(p)
        if frame is None:
            continue
        res, ng, dbg = judge.judge(frame)
        if res == RES_PASS:
            pass_cnt += 1
        results.append(
            {
                "file": p.name,
                "res": res,
                "ng": ng,
                "ng_label": NG_LABELS.get(ng, str(ng)),
                "cw": dbg.get("cw"),
                "min_conf": dbg.get("min_conf"),
            }
        )

    summary["total_images"] = len(results)
    summary["pass_count"] = pass_cnt
    summary["ng_count"] = len(results) - pass_cnt
    summary["images"] = results

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = (ROOT_DIR / out_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"[SAVED] {out_path}")


if __name__ == "__main__":
    main()
