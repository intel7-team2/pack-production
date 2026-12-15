"""Track B CLI Bridge & Commissioning Runner (Mock PLC TCP + Interactive Sim + ESP32 Poller)."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import DEFAULT_CONFIG_PATH, load_config, parse_head_d_addr
from src.db_store import VoltageDatabase
from src.esp32_client import Esp32LanClient, TrackBSimulator
from src.mc3e_protocol import MockPlcTcpServer


def main() -> None:
    parser = argparse.ArgumentParser(description="ESP32 4S + Q03UDV Voltage Station CLI")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to configs/config.json")
    parser.add_argument("--mock-plc-server", action="store_true", help="Start local MC 3E Binary TCP server")
    parser.add_argument("--plc-host", default="0.0.0.0", help="Bind host for --mock-plc-server")
    parser.add_argument("--sim", action="store_true", help="Run interactive 4S Q03UDV simulator CLI")
    parser.add_argument("--poll-esp32", action="store_true", help="Poll live ESP32+WIZ550io status over wired LAN")
    args = parser.parse_args()

    cfg = load_config(args.config)
    db = VoltageDatabase(ROOT_DIR / cfg["station"]["db_file"], max_records=cfg["station"]["max_records"])
    head_d = parse_head_d_addr(cfg["plc"]["head_device"])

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
            print("[SIM] 명령: 4 (4S 정상 16.0V) | low (13.1V) | high (17.5V) | zero (0V 타임아웃) | q (종료)", flush=True)
            while True:
                try:
                    cmd = input("4s-sim> ").strip().lower()
                except EOFError:
                    break
                if cmd == "q":
                    break
                if cmd in ("4", "good"):
                    out = sim.run_cycle(16.00, send_plc_tcp=bool(mock_plc))
                elif cmd == "low":
                    out = sim.run_cycle(13.10, send_plc_tcp=bool(mock_plc))
                elif cmd == "high":
                    out = sim.run_cycle(17.50, send_plc_tcp=bool(mock_plc))
                elif cmd == "zero":
                    out = sim.run_cycle(0.00, send_plc_tcp=bool(mock_plc), simulate_timeout=True)
                else:
                    print("지원 명령: 4 | low | high | zero | q")
                    continue
                m = out["measurement"]
                print(
                    f"  -> {m['pack_type']} {m['voltage_v']:.3f}V | {m['judge']} ({m['ng_label']}) "
                    f"| D{head_d}..D{head_d + 4}={list(out['plc']['registers'].values())}",
                    flush=True,
                )
        elif args.poll_esp32:
            cli = Esp32LanClient(cfg["device"]["static_ip"], cfg["device"]["http_port"])
            print(f"[ESP32-POLL] {cli.base_url}/status 폴링 시작 (Ctrl+C 종료)", flush=True)
            while True:
                try:
                    st = cli.get_status()
                    print(
                        f"[ESP32] link={st.get('link')} live={st.get('live_voltage_v')}V "
                        f"plc={st.get('plc_connected')} D801={st.get('d801_done')} D804={st.get('d804_hb')}",
                        flush=True,
                    )
                    time.sleep(1.0)
                except KeyboardInterrupt:
                    break
                except Exception as exc:
                    print(f"[ESP32-RETRY] {exc}", flush=True)
                    time.sleep(1.5)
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
