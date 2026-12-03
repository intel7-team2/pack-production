"""scripts/check_dataset.py — V1 dataset audit, data.yaml sync, and Roboflow ZIP importer CLI."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.dataset_tools import audit_dataset, import_roboflow_zip, sync_data_yaml


def main() -> None:
    ap = argparse.ArgumentParser(description="V1 Dataset Audit & Roboflow Importer")
    ap.add_argument("--dataset", default="datasets/v1_cell_polarity")
    ap.add_argument("--import-zip", default=None, help="Roboflow YOLOv8 export .zip 경로")
    ap.add_argument("--clear", action="store_true", help="--import-zip 실행 전 기존 데이터 비우기")
    ap.add_argument("--sync-yaml", action="store_true", help="data.yaml 절대경로 갱신")
    ap.add_argument("--json", action="store_true", help="JSON 전체 출력")
    args = ap.parse_args()

    ds_dir = Path(args.dataset)
    if not ds_dir.is_absolute():
        ds_dir = (ROOT_DIR / ds_dir).resolve()

    if args.sync_yaml:
        yaml_path = sync_data_yaml(ds_dir)
        print(f"[SYNC] {yaml_path}")

    if args.import_zip:
        zpath = Path(args.import_zip).resolve()
        result = import_roboflow_zip(zpath.read_bytes(), ds_dir, clear_existing=args.clear)
        print(f"[IMPORT] {json.dumps(result['imported'], ensure_ascii=False)}")
        report = result["audit"]
    else:
        report = audit_dataset(ds_dir)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        tr = report["splits"]["train"]
        va = report["splits"]["val"]
        print("============================================================")
        print(f" V1 Dataset Audit: {report['dataset_dir']}")
        print("============================================================")
        print(f" train : {tr['images']:3d} / {tr['target']}장 | labels={tr['labels']:3d} | classes={tr['class_counts']}")
        print(f" val   : {va['images']:3d} / {va['target']}장 | labels={va['labels']:3d} | classes={va['class_counts']}")
        print(f" ready : {report['ready_for_training']}")
        if report["errors"]:
            print("\n[ERRORS]")
            for e in report["errors"]:
                print(f"  x {e}")
        if report["warnings"]:
            print("\n[WARNINGS]")
            for w in report["warnings"]:
                print(f"  ! {w}")

    if report["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
