"""Standalone MC Protocol 3E Binary Mock PLC TCP Server (default port 1026)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import DEFAULT_CONFIG_PATH, load_config, parse_head_d_addr
from src.mc3e_protocol import MockPlcTcpServer


def main() -> None:
    cfg = load_config(DEFAULT_CONFIG_PATH)
    parser = argparse.ArgumentParser(description="Standalone MELSEC-Q MC 3E Binary Mock PLC")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(cfg["plc"]["port"]))
    args = parser.parse_args()

    head_d = parse_head_d_addr(cfg["plc"]["head_device"])
    srv = MockPlcTcpServer(host=args.host, port=args.port)
    bound = srv.start()
    print(f"[MOCK-PLC] Listening on {args.host}:{bound} (Ctrl+C to stop)", flush=True)
    last_count = 0
    try:
        while True:
            logs = srv.get_logs()
            if len(logs) != last_count:
                last_count = len(logs)
                regs = srv.get_registers(head_d, 4)
                print(f"[MOCK-PLC] {regs}", flush=True)
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\n[MOCK-PLC] Stopping...", flush=True)
    finally:
        srv.stop()


if __name__ == "__main__":
    main()
