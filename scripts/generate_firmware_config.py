"""Generate or verify firmware/esp32_w5500_ina226/config.h from configs/config.json."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_FIRMWARE_CONFIG_H,
    load_config,
    render_firmware_config_h,
    write_firmware_config_h,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync ESP32 config.h from configs/config.json")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))
    parser.add_argument("--out", default=str(DEFAULT_FIRMWARE_CONFIG_H))
    parser.add_argument("--check", action="store_true", help="Exit non-zero if config.h differs")
    args = parser.parse_args()

    cfg = load_config(args.config)
    rendered = render_firmware_config_h(cfg)
    out_path = Path(args.out)

    if args.check:
        if not out_path.exists():
            print(f"[OUT OF SYNC] Missing: {out_path}")
            return 1
        current = out_path.read_text(encoding="utf-8")
        if current != rendered:
            print(f"[OUT OF SYNC] {out_path} differs from {args.config}")
            return 1
        print(f"[OK] {out_path} is in sync with {args.config}")
        return 0

    write_firmware_config_h(cfg, out_path)
    print(f"[OK] Generated {out_path} from {args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
