"""python -m bridge --config bridge/config/pack_line.toml [--fake]"""
from __future__ import annotations

import argparse
import logging
import time
import tomllib
from pathlib import Path

from .app import Bridge


def main() -> None:
    p = argparse.ArgumentParser(prog="bridge", description="pack line bridge: every PLC, one process")
    p.add_argument("--config", default="bridge/config/pack_line.toml")
    p.add_argument("--fake", action="store_true",
                   help="start a fake line on this PC and connect to it instead of the real PLCs (never sends to the DB)")
    p.add_argument("--port", type=int, help="live API port (default from [live])")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    if args.port:
        cfg.setdefault("live", {})["port"] = args.port
    if args.fake:  # keep the fake run's events apart from a real outbox
        col = cfg.setdefault("collector", {})
        col["outbox_path"] = col.get("fake_outbox_path", "bridge/logs/fake-outbox.sqlite3")
        for suffix in ("", "-wal", "-shm"):  # every fake run starts empty: pallet #1, seq 1
            Path(col["outbox_path"] + suffix).unlink(missing_ok=True)
    bridge = Bridge(cfg, fake=args.fake)
    bridge.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()
