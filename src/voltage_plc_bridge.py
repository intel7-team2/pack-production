"""Track B CLI Bridge & Commissioning Runner (Mock PLC TCP + Interactive Sim + ESP32 Poller)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.arduino_serial_client import ArduinoBridgeService, ArduinoSerialClient
from src.config import DEFAULT_CONFIG_PATH, load_config
from src.db_store import VoltageDatabase
from src.esp32_client import Esp32LanClient, TrackBSimulator
from src.mc3e_protocol import MockPlcTcpServer


def main() -> None:
    parser = argparse.ArgumentParser(description="Track B Voltage Station CLI Bridge")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to configs/config.json")
    parser.add_argument("--mock-plc-server", action="store_true", help="Start local MC 3E Binary TCP server")
    parser.add_argument("--plc-host", default="0.0.0.0", help="Bind host for --mock-plc-server")
    parser.add_argument("--sim", action="store_true", help="Run interactive Track B simulator CLI")
    parser.add_argument("--poll-esp32", action="store_true", help="Poll real ESP32+W5500 over wired LAN")
    parser.add_argument("--arduino-port", default="", help="Run interactive Arduino Uno/Nano USB bridge (e.g. COM5)")
    args = parser.parse_args()

    cfg = load_config(args.config)
    db = VoltageDatabase(ROOT_DIR / cfg["station"]["db_file"], max_records=cfg["station"]["max_records"])

    mock_plc: MockPlcTcpServer | None = None
    if args.mock_plc_server:
        mock_plc = MockPlcTcpServer(host=args.plc_host, port=int(cfg["plc"]["port"]))
        bound = mock_plc.start()
        print(f"[MOCK-PLC] MC 3E Binary TCP Server listening on {args.plc_host}:{bound}", flush=True)

    try:
        if args.sim:
            sim = TrackBSimulator(
                cfg,
                db_callback=db.insert_measurement,
                plc_host_override="127.0.0.1" if mock_plc else None,
                plc_port_override=mock_plc.bound_port if mock_plc else None,
            )
            print("[SIM] 명령: 4 (4S 정상) | 6 (6S 정상) | low | high | zero | q (종료)", flush=True)
            while True:
                try:
                    cmd = input("track-b> ").strip().lower()
                except EOFError:
                    break
                if cmd == "q":
                    break
                if cmd == "4":
                    out = sim.run_cycle(4, 16.00, send_plc_tcp=bool(mock_plc))
                elif cmd == "6":
                    out = sim.run_cycle(6, 24.00, send_plc_tcp=bool(mock_plc))
                elif cmd == "low":
                    out = sim.run_cycle(4, 13.10, send_plc_tcp=bool(mock_plc))
                elif cmd == "high":
                    out = sim.run_cycle(4, 17.50, send_plc_tcp=bool(mock_plc))
                elif cmd == "zero":
                    out = sim.run_cycle(4, 0.00, send_plc_tcp=bool(mock_plc))
                else:
                    print("지원 명령: 4 | 6 | low | high | zero | q")
                    continue
                m = out["measurement"]
                print(
                    f"  -> {m['pack_type']} {m['voltage_v']:.3f}V | {m['judge']} ({m['ng_label']}) "
                    f"| D200..D203={list(out['plc']['registers'].values())}",
                    flush=True,
                )
        elif args.arduino_port:
            ard_cfg = cfg.get("arduino", {})
            cli = ArduinoSerialClient(
                port=args.arduino_port,
                baudrate=int(ard_cfg.get("baudrate", 115200)),
                timeout=float(ard_cfg.get("timeout_sec", 2.0)),
                boot_wait=float(ard_cfg.get("boot_wait_sec", 1.8)),
            )
            svc = ArduinoBridgeService(cfg)
            print(f"[ARDUINO-USB] {args.arduino_port} | 명령: 4 (4S) | 6 (6S) | ping | q (종료)", flush=True)
            while True:
                try:
                    cmd = input("arduino> ").strip().lower()
                except EOFError:
                    break
                if cmd == "q":
                    break
                if cmd == "ping":
                    print(" ", cli.ping(), flush=True)
                    continue
                if cmd in ("4", "6"):
                    out = svc.inspect_and_dispatch(
                        client=cli,
                        cells=int(cmd),
                        db_callback=db.insert_measurement,
                        send_plc_tcp=True,
                        plc_host_override="127.0.0.1" if mock_plc else None,
                        plc_port_override=mock_plc.bound_port if mock_plc else None,
                    )
                    m = out["measurement"]
                    print(
                        f"  -> {m['pack_type']} {m['voltage_v']:.3f}V | {m['judge']} ({m['ng_label']}) "
                        f"| PLC={list(out['plc']['registers'].values())}",
                        flush=True,
                    )
                else:
                    print("지원 명령: 4 | 6 | ping | q")
        elif args.poll_esp32:
            cli = Esp32LanClient(cfg["device"]["static_ip"], cfg["device"]["http_port"])
            backoffs = [1.0, 2.0, 4.0, 5.0]
            retry = 0
            print(f"[ESP32-POLL] {cli.base_url} 폴링 시작 (Ctrl+C 종료)", flush=True)
            while True:
                try:
                    st = cli.get_status()
                    retry = 0
                    print(f"[ESP32] link={st.get('link')} v={st.get('voltage_v')}V judge={st.get('judge')}", flush=True)
                    time.sleep(1.0)
                except KeyboardInterrupt:
                    break
                except Exception as exc:
                    w = backoffs[min(retry, len(backoffs) - 1)]
                    retry += 1
                    print(f"[ESP32-RETRY {w:.1f}s] {exc}", flush=True)
                    time.sleep(w)
        elif mock_plc is not None:
            print("[MOCK-PLC] 실행 중 (종료: Ctrl+C)", flush=True)
            while True:
                time.sleep(0.5)
        else:
            parser.print_help()
    except KeyboardInterrupt:
        pass
    finally:
        if mock_plc is not None:
            mock_plc.stop()


if __name__ == "__main__":
    main()
