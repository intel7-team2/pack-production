"""ESP32-DevKitC USB Serial commissioning monitor & command sender."""

from __future__ import annotations

import argparse
import threading
import time

import serial
from serial.tools import list_ports


def main() -> None:
    parser = argparse.ArgumentParser(description="ESP32 Track B USB Serial Commissioning Helper")
    parser.add_argument("--port", default="", help="COM port (e.g. COM5). Empty lists available ports.")
    parser.add_argument("--baud", type=int, default=9600)
    args = parser.parse_args()

    if not args.port:
        ports = list(list_ports.comports())
        if not ports:
            print("사용 가능한 시리얼 포트가 없습니다.")
            return
        for p in ports:
            print(f"{p.device} : {p.description}")
        return

    ser = serial.Serial(args.port, args.baud, timeout=0.5)
    stop = threading.Event()

    def _reader() -> None:
        while not stop.is_set():
            line = ser.readline().decode("utf-8", errors="ignore").strip()
            if line:
                print(f"[ESP32] {line}", flush=True)

    threading.Thread(target=_reader, daemon=True).start()
    print(f"[SERIAL] {args.port}@{args.baud} 연결됨. 명령: 4 | MEASURE | READ | STATUS | CLEAR | q", flush=True)
    try:
        while True:
            cmd = input().strip()
            if cmd.lower() == "q":
                break
            ser.write((cmd + "\n").encode("utf-8"))
            time.sleep(0.05)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        stop.set()
        ser.close()


if __name__ == "__main__":
    main()
