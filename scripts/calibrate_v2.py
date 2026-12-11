"""scripts/calibrate_v2.py — Vision 2 측면 0° 카메라 3-ROI 마우스 드래그 캘리브레이션 GUI."""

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
    ap = argparse.ArgumentParser(description="Vision 2 OpenCV 3-ROI Mouse Calibration GUI")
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

    mid_roi = to_xyxy(cv2.selectROI("1/3 mid_roi (뚜껑 몸체 유무)", frame, False))
    top_roi = to_xyxy(cv2.selectROI("2/3 top_roi (윗선 +1.5mm 위 들뜸)", frame, False))
    dir_roi = to_xyxy(cv2.selectROI("3/3 dir_roi (정면 1면 무광 검정 15x6mm)", frame, False))
    cv2.destroyAllWindows()

    dflt = cfg["v2"]["default_calib"]
    calib = {
        "mid_roi": mid_roi,
        "top_roi": top_roi,
        "dir_roi": dir_roi,
        "backdrop_luma": int(dflt["backdrop_luma"]),
        "diff_thresh": int(dflt["diff_thresh"]),
        "mid_min_fill_pct": float(dflt["mid_min_fill_pct"]),
        "top_max_intrusion_pct": float(dflt["top_max_intrusion_pct"]),
        "dir_max_luma": float(dflt["dir_max_luma"]),
    }
    Vision2Judge.validate_calib(calib)

    res, ng, dbg = Vision2Judge(calib).judge(frame)
    print(
        f"[실측] mid={dbg.get('mid_fill_pct')}% (>=60) | top={dbg.get('top_intrusion_pct')}% (<=5) | "
        f"dir_luma={dbg.get('dir_mean_luma')} (<=65) -> res={res}, ng={ng}"
    )

    out = Path(cfg["v2"]["calib_path"])
    if not out.is_absolute():
        out = (ROOT_DIR / out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(calib, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[SAVED] {out}")


if __name__ == "__main__":
    main()
