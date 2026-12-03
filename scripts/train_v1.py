"""scripts/train_v1.py — Vision 1 YOLOv8n fine-tuning (fliplr=0.0, flipud=0.0 locked)."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.dataset_tools import audit_dataset, sync_data_yaml


def _extract_metrics_from_results_csv(csv_path: Path) -> dict[str, float]:
    """Read last-epoch precision, recall, mAP50, and mAP50-95 from Ultralytics results.csv."""
    if not csv_path.is_file():
        return {}
    rows = list(csv.DictReader(csv_path.read_text(encoding="utf-8", errors="replace").splitlines()))
    if not rows:
        return {}
    last = {k.strip(): v.strip() for k, v in rows[-1].items() if k}

    def pick(prefix: str) -> float:
        for k, v in last.items():
            if k.startswith(prefix):
                try:
                    return float(v)
                except ValueError:
                    return 0.0
        return 0.0

    return {
        "precision": pick("metrics/precision"),
        "recall": pick("metrics/recall"),
        "mAP50": pick("metrics/mAP50("),
        "mAP50_95": pick("metrics/mAP50-95("),
    }


def _compute_pos_neg_confusion(val_res: Any) -> int:
    """Count pos(0) <-> neg(1) misclassifications from Ultralytics confusion matrix."""
    try:
        cm = val_res.confusion_matrix.matrix
        # matrix[pred, true] in Ultralytics DetectionConfusionMatrix
        pos_as_neg = int(round(float(cm[1, 0])))
        neg_as_pos = int(round(float(cm[0, 1])))
        return pos_as_neg + neg_as_pos
    except Exception:
        return -1


def main() -> None:
    ap = argparse.ArgumentParser(description="Vision 1 YOLOv8n Fine-Tuning (flip disabled)")
    ap.add_argument("--data", default="datasets/v1_cell_polarity/data.yaml")
    ap.add_argument("--weights", default=None, help="기본값: models/pretrained/yolov8n.pt 또는 yolov8n.pt")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=0, help="0이면 VRAM 기반 자동 선택 (GTX1050 2GB=4, 기타=16)")
    ap.add_argument("--patience", type=int, default=20)
    ap.add_argument("--hsv-v", type=float, default=0.25)
    ap.add_argument("--degrees", type=float, default=5.0)
    ap.add_argument("--device", default="0")
    ap.add_argument("--workers", type=int, default=-1, help="-1이면 VRAM 기반 자동 선택")
    ap.add_argument("--name", default="v1_cell_polarity")
    ap.add_argument("--allow-cpu", action="store_true")
    ap.add_argument("--skip-check", action="store_true")
    args = ap.parse_args()

    import torch
    from ultralytics import YOLO

    data_yaml = Path(args.data)
    if not data_yaml.is_absolute():
        data_yaml = (ROOT_DIR / data_yaml).resolve()
    ds_dir = data_yaml.parent
    data_yaml = sync_data_yaml(ds_dir)

    if not args.skip_check:
        report = audit_dataset(ds_dir)
        if not report["ready_for_training"]:
            print("[ERROR] 데이터셋 사전 점검 실패:", flush=True)
            for err in report["errors"]:
                print(f"  - {err}", flush=True)
            raise SystemExit(2)
        print(
            f"[DATASET] train={report['splits']['train']['images']}장, "
            f"val={report['splits']['val']['images']}장 점검 통과",
            flush=True,
        )

    use_cuda = torch.cuda.is_available() and str(args.device).lower() != "cpu"
    if not use_cuda and not args.allow_cpu:
        raise RuntimeError(
            "CUDA GPU 미감지: setup.ps1로 cu121 PyTorch를 설치하거나 테스트용으로 --allow-cpu를 지정하세요."
        )

    batch = args.batch
    workers = args.workers
    device_arg: Any = int(args.device) if (use_cuda and str(args.device).isdigit()) else ("cpu" if not use_cuda else args.device)

    if use_cuda:
        idx = int(device_arg) if isinstance(device_arg, int) else 0
        props = torch.cuda.get_device_properties(idx)
        vram_gb = props.total_memory / (1024 ** 3)
        print(f"[GPU] {props.name} ({vram_gb:.2f} GB VRAM)", flush=True)
        if batch <= 0:
            batch = 4 if vram_gb < 3.5 else 16
        if workers < 0:
            workers = 2 if vram_gb < 3.5 else 4
    else:
        print("[CPU] --allow-cpu 모드로 학습을 진행합니다.", flush=True)
        if batch <= 0:
            batch = 8
        if workers < 0:
            workers = 2

    if args.weights:
        weights = args.weights
    else:
        pre = ROOT_DIR / "models" / "pretrained" / "yolov8n.pt"
        weights = str(pre) if pre.is_file() else "yolov8n.pt"

    print(
        f"[TRAIN] weights={weights} epochs={args.epochs} imgsz={args.imgsz} "
        f"batch={batch} workers={workers} fliplr=0.0 flipud=0.0",
        flush=True,
    )

    model = YOLO(weights)
    res = model.train(
        data=str(data_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=batch,
        patience=args.patience,
        hsv_v=args.hsv_v,
        degrees=args.degrees,
        fliplr=0.0,  # 필수: 극성 공간 배치 보존 (수정 금지)
        flipud=0.0,  # 필수: 극성 공간 배치 보존 (수정 금지)
        device=device_arg,
        workers=workers,
        project=str((ROOT_DIR / "runs" / "detect").resolve()),
        name=args.name,
        exist_ok=False,
    )

    save_dir = Path(res.save_dir)
    best_pt = save_dir / "weights" / "best.pt"
    if not best_pt.is_file():
        raise FileNotFoundError(f"학습 완료 후 best.pt를 찾을 수 없습니다: {best_pt}")

    dst_best = ROOT_DIR / "models" / "v1_cell_polarity_best.pt"
    dst_best.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, dst_best)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_pt = ROOT_DIR / "models" / "archive" / f"v1_{ts}_best.pt"
    archive_pt.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best_pt, archive_pt)

    # Run validation on best.pt for exact confusion matrix & pass-gate check
    best_model = YOLO(str(dst_best))
    val_res = best_model.val(data=str(data_yaml), imgsz=args.imgsz, device=device_arg, verbose=False)
    csv_metrics = _extract_metrics_from_results_csv(save_dir / "results.csv")
    try:
        mAP50 = float(val_res.box.map50)
        recall = float(val_res.box.mr)
        precision = float(val_res.box.mp)
    except Exception:
        mAP50 = csv_metrics.get("mAP50", 0.0)
        recall = csv_metrics.get("recall", 0.0)
        precision = csv_metrics.get("precision", 0.0)

    pos_neg_conf = _compute_pos_neg_confusion(val_res)
    gate_passed = (recall >= 0.99) and (mAP50 >= 0.98) and (pos_neg_conf == 0)

    report_out = {
        "timestamp": ts,
        "weights": str(weights),
        "save_dir": save_dir.as_posix(),
        "best_pt": dst_best.as_posix(),
        "archive_pt": archive_pt.as_posix(),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "mAP50": round(mAP50, 4),
        "pos_neg_confusion": pos_neg_conf,
        "gate_criteria": {"min_recall": 0.99, "min_mAP50": 0.98, "max_pos_neg_confusion": 0},
        "gate_passed": gate_passed,
    }
    report_path = ROOT_DIR / "models" / "v1_training_report.json"
    report_path.write_text(json.dumps(report_out, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"[DONE] {dst_best} 저장 완료 | mAP50={report_out['mAP50']} | Recall={report_out['recall']} | "
        f"pos<->neg={pos_neg_conf} | PASS GATE={'PASS' if gate_passed else 'FAIL'}",
        flush=True,
    )


if __name__ == "__main__":
    main()
