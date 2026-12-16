"""One annotated photo per verdict (PASS too) for the station's 05 tab.

Display only: written from a background thread after the result has gone to the PLC, and a failure is
just printed. The NG originals for records stay in logs/ng_evidence.
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

import numpy as np

from src.judges import render_v1_overlay

PHOTO_DIR = Path(__file__).resolve().parent.parent / "logs" / "verdict_photos"
KEEP = 300
_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}$")


def photo_path(time: str, folder: Path | None = None) -> Path | None:
    """Photo of the verdict with this history time, or None if the text is not such a time."""
    if not _TIME.match(str(time)):
        return None
    return (folder or PHOTO_DIR) / (time.replace("-", "").replace(":", "").replace(".", "_") + ".jpg")


def save(time: str, frame: np.ndarray, res: int, ng: int, dbg: dict[str, Any], folder: Path | None = None) -> None:
    try:
        path = photo_path(time, folder)
        if path is None:
            return
        data = render_v1_overlay(frame, dbg.get("dets") or [], res, ng, dbg, fmt="JPEG")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")  # the station must never read half a photo
        tmp.write_bytes(data)
        tmp.replace(path)
        for old in sorted(path.parent.glob("*.jpg"))[:-KEEP]:
            old.unlink(missing_ok=True)
    except Exception as exc:  # noqa: BLE001 - the display must not stop the line
        print(f"[PHOTO] 저장 실패 (판정·PLC 영향 없음): {exc}", flush=True)


def save_in_background(time: str, frame: np.ndarray, res: int, ng: int, dbg: dict[str, Any]) -> None:
    try:
        threading.Thread(target=save, args=(time, frame, res, ng, dbg), daemon=True).start()
    except Exception as exc:  # noqa: BLE001
        print(f"[PHOTO] {exc}", flush=True)
