"""scripts/list_cameras.py — Enumerate connected Windows cameras (Media Foundation by default; --dshow for DirectShow)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.camera_utils import enumerate_cameras


def main() -> None:
    info = enumerate_cameras(backend="dshow" if "--dshow" in sys.argv else "msmf")
    print(json.dumps(info, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
