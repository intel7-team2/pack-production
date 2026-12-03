"""scripts/capture_dataset.py — Live OpenCV raw photo capture tool for V1 (190 Raw) & V2."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import cv2

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_utils import open_camera
from src.judges import flush_and_capture, imwrite_unicode

CATEGORIES = {
    "1": "normal",
    "2": "reversed",
    "3": "missing",
    "4": "glare",
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Live USB Camera Dataset Capture Tool")
    ap.add_argument("--config", default="configs/config.json")
    ap.add_argument("--cam", choices=["v1", "v2"], default="v1")
    ap.add_argument("--split", choices=["train", "val"], default="train")
    ap.add_argument("--category", choices=list(CATEGORIES.values()), default="normal")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.is_absolute():
        cfg_path = (ROOT_DIR / cfg_path).resolve()
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    if args.out_dir:
        out_dir = Path(args.out_dir).resolve()
    elif args.cam == "v1":
        out_dir = ROOT_DIR / "datasets" / "v1_cell_polarity" / args.split / "images"
    else:
        out_dir = ROOT_DIR / "samples" / "v2_captured"
    out_dir.mkdir(parents=True, exist_ok=True)

    cap = open_camera(cfg["cameras"][args.cam])
    cat = args.category
    saved_count = 0

    print(f"[CAPTURE] cam={args.cam} split={args.split} out={out_dir}")
    print("  SPACE: 현재 정지 프레임 저장 | 1:normal 2:reversed 3:missing 4:glare | Q:종료")

    try:
        while True:
            ok, live = cap.read()
            if not ok:
                continue
            vis = live.copy()
            h, w = vis.shape[:2]
            if args.cam == "v1":
                cv2.line(vis, (w // 2, 20), (w // 2, h - 20), (0, 255, 180), 1)
                cv2.line(vis, (20, h // 2), (w - 20, h // 2), (0, 255, 180), 1)
                cv2.putText(vis, "A(+)", (w // 4 - 20, h // 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (52, 211, 153), 2)
                cv2.putText(vis, "B(-)", (3 * w // 4 - 20, h // 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)
                cv2.putText(vis, "C(+)", (3 * w // 4 - 20, 3 * h // 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (52, 211, 153), 2)
                cv2.putText(vis, "D(-)", (w // 4 - 20, 3 * h // 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)
            else:
                cv2.line(vis, (20, h // 2 - 40), (w - 20, h // 2 - 40), (0, 100, 255), 2)
                cv2.putText(vis, "z=94.81mm guide", (24, h // 2 - 48), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 100, 255), 2)

            hud = f"[{args.cam.upper()}/{args.split}] cat={cat} saved={saved_count} | SPACE=Save 1-4=Cat Q=Quit"
            cv2.rectangle(vis, (0, 0), (w, 28), (14, 16, 18), -1)
            cv2.putText(vis, hud, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (232, 236, 239), 1)
            cv2.imshow("Battery Vision Capture", vis)

            key = cv2.waitKey(1) & 0xFF
            if key == ord(" "):
                raw = flush_and_capture(cap, flush_count=3)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
                fname = f"{args.cam}_{args.split}_{cat}_{ts}.jpg"
                imwrite_unicode(out_dir / fname, raw, quality=96)
                saved_count += 1
                print(f"[SAVED #{saved_count}] {out_dir / fname}")
            elif chr(key) in CATEGORIES:
                cat = CATEGORIES[chr(key)]
                print(f"[CATEGORY] -> {cat}")
            elif key == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
