"""scripts/calibrate_v2.py — V2 측면 카메라: mid_roi / edge_roi 지정 + 정상 윗선 높이 자동 측정."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_utils import open_camera
from src.judges import Vision2Judge, imread_unicode


def to_xyxy(r) -> list[int]:
    x, y, w, h = map(int, r)
    return [x, y, x + w, y + h]


def main() -> None:
    ap = argparse.ArgumentParser(description="V2 lid edge calibration (OpenCV window)")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--image", default=None)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.is_absolute():
        cfg_path = (ROOT_DIR / cfg_path).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    if args.image:
        frame = imread_unicode(args.image)
        if frame is None:
            raise FileNotFoundError(f"이미지를 읽을 수 없습니다: {args.image}")
    else:
        cap = open_camera(cfg["cameras"]["v2"])
        frame = None
        while True:
            ok, live = cap.read()
            if ok:
                cv2.imshow("V2 Live (z=94.81mm) - SPACE Freeze / Q Quit", live)
            k = cv2.waitKey(1) & 0xFF
            if k == ord(" "):
                frame = live.copy()
                break
            if k == ord("q"):
                cap.release()
                cv2.destroyAllWindows()
                return
        cap.release()
        cv2.destroyAllWindows()

    print("정상으로 앉은 팩 사진에서 박스 2개를 지정합니다 (드래그 후 ENTER).")
    mid_roi = to_xyxy(cv2.selectROI("1/2 mid_roi - lid body (presence)", frame, False))
    edge_roi = to_xyxy(cv2.selectROI("2/2 edge_roi - band across the lid top edge", frame, False))
    cv2.destroyAllWindows()

    dflt = cfg["v2"]["default_calib"]
    calib = {
        "mid_roi": mid_roi,
        "edge_roi": edge_roi,
        "backdrop_luma": int(dflt["backdrop_luma"]),
        "diff_thresh": int(dflt["diff_thresh"]),
        "mid_min_fill_pct": float(dflt["mid_min_fill_pct"]),
        "lift_max_px": float(dflt["lift_max_px"]),
        "px_per_mm": float(dflt.get("px_per_mm", 0)),
    }
    ref = Vision2Judge.measure_reference(calib, frame)
    calib["ref_edge_y"] = ref["ref_edge_y"]
    print(f"[기준] 정상 윗선 y={ref['ref_edge_y']} (좌우 높이 차 {ref['spread_px']}px, 윗선 찾음 {ref['edge_found_pct']}%)")
    if ref["spread_px"] > calib["lift_max_px"]:
        print("[주의] 기준 사진의 윗선이 기울어 있습니다. 뚜껑이 제대로 앉은 사진인지 확인하세요.")
    Vision2Judge.validate_calib(calib)

    res, ng, dbg = Vision2Judge(calib).judge(frame)
    print(
        f"[실측] mid={dbg.get('mid_fill_pct')}% (>={calib['mid_min_fill_pct']}) | "
        f"lift={dbg.get('lift_px')}px (<={calib['lift_max_px']}) -> res={res}, ng={ng}"
    )

    out = Path(cfg["v2"]["calib_path"])
    if not out.is_absolute():
        out = (ROOT_DIR / out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(calib, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[SAVED] {out}")


if __name__ == "__main__":
    main()
