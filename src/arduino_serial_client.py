"""Arduino Uno R3 / Nano V3 + INA226 USB Serial Bridge (Track A emergency fallback)."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import requests
import serial
from serial.tools import list_ports

from src.config import parse_head_d_addr
from src.judge import NG_SENSOR_ERR, VoltageResult, judge_voltage, normalize_cells
from src.mc3e_protocol import RawMc3eTcpClient, build_batch_write_d_frame


def list_serial_ports() -> list[dict[str, str]]:
    """Enumerate available USB/serial COM ports on the host."""
    return [
        {
            "device": str(p.device),
            "description": str(p.description or ""),
            "hwid": str(p.hwid or ""),
        }
        for p in sorted(list_ports.comports(), key=lambda x: str(x.device))
    ]


def parse_pack_line(line: str) -> tuple[int, int, int]:
    """Parse `PACK,<cells>,<ng_code>,<voltage_mv>` into (cells, ng_code, voltage_mv)."""
    raw = str(line).strip()
    if not raw.startswith("PACK,"):
        raise ValueError(f"Invalid Arduino response line: {raw!r}")
    parts = raw.split(",")
    if len(parts) != 4:
        raise ValueError(f"Expected 4 comma-separated fields, got {len(parts)}: {raw!r}")
    cells = normalize_cells(int(parts[1]))
    ng_code = int(parts[2])
    voltage_mv = int(parts[3])
    if voltage_mv < 0 or voltage_mv > 65535:
        raise ValueError(f"voltage_mv out of range (0..65535): {voltage_mv}")
    return cells, ng_code, voltage_mv


class ArduinoSerialClient:
    """Serial client communicating with `arduino_uno_nano_ina226.ino`."""

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        timeout: float = 2.0,
        boot_wait: float = 1.8,
        serial_factory: Callable[..., Any] | None = None,
    ):
        self.port = str(port).strip()
        if not self.port:
            raise ValueError("Serial port must not be empty")
        self.baudrate = int(baudrate)
        self.timeout = float(timeout)
        self.boot_wait = float(boot_wait)
        self._serial_factory = serial_factory or serial.Serial

    def _open_and_query(self, cmd_bytes: bytes) -> str:
        ser = self._serial_factory(self.port, self.baudrate, timeout=self.timeout)
        try:
            if self.boot_wait > 0:
                time.sleep(self.boot_wait)
            reset_in = getattr(ser, "reset_input_buffer", None)
            if callable(reset_in):
                reset_in()
            ser.write(cmd_bytes)
            flush = getattr(ser, "flush", None)
            if callable(flush):
                flush()
            raw = ser.readline()
            if isinstance(raw, (bytes, bytearray)):
                text = raw.decode("utf-8", errors="ignore").strip()
            else:
                text = str(raw).strip()
            if not text:
                raise TimeoutError(f"No response from Arduino on {self.port}")
            return text
        finally:
            ser.close()

    def ping(self) -> dict[str, Any]:
        """Verify Arduino presence and INA226 I2C sensor readiness."""
        line = self._open_and_query(b"P\n")
        if not line.startswith("PONG,ARDUINO_INA226,"):
            raise ValueError(f"Unexpected ping response: {line!r}")
        sensor_ok = line.endswith(",OK")
        return {
            "ok": True,
            "sensor_ok": sensor_ok,
            "raw": line,
            "port": self.port,
            "baudrate": self.baudrate,
        }

    def read_pack(self, cells: int | str) -> dict[str, Any]:
        """Request 4S ('4') or 6S ('6') voltage reading from Arduino."""
        target_cells = normalize_cells(cells)
        cmd = b"4\n" if target_cells == 4 else b"6\n"
        line = self._open_and_query(cmd)
        resp_cells, mcu_code, voltage_mv = parse_pack_line(line)
        if resp_cells != target_cells:
            raise ValueError(f"Requested {target_cells}S but Arduino returned {resp_cells}S")
        sensor_ok = mcu_code != NG_SENSOR_ERR
        return {
            "cells": resp_cells,
            "mcu_ng_code": mcu_code,
            "voltage_mv": voltage_mv,
            "voltage_v": round(voltage_mv / 1000.0, 3),
            "sensor_ok": sensor_ok,
            "raw": line,
        }


class ArduinoBridgeService:
    """Coordinates Arduino USB reading -> judgment -> DB HTTP/SQLite -> PLC MC 3E write."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self._seq = 0

    def inspect_and_dispatch(
        self,
        client: ArduinoSerialClient,
        cells: int | str,
        serial_no: str = "",
        db_callback: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        post_external_db: bool = False,
        send_plc_tcp: bool = False,
        plc_host_override: str | None = None,
        plc_port_override: int | None = None,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        n_cells = normalize_cells(cells)
        self._seq += 1
        pack_serial = serial_no.strip() or f"ARD-{n_cells}S-{self._seq:04d}"

        reading = client.read_pack(n_cells)
        res: VoltageResult = judge_voltage(
            n_cells,
            reading["voltage_v"],
            cfg=self.cfg,
            sensor_ok=reading["sensor_ok"],
        )
        elapsed_ms = max(1, int((time.monotonic() - t0) * 1000))

        db_cfg = self.cfg.get("db", {})
        db_url = str(
            db_cfg.get("url")
            or f"http://{db_cfg.get('host', '127.0.0.1')}:{db_cfg.get('port', 8600)}{db_cfg.get('path', '/api/v1/voltage')}"
        )
        api_token = str(db_cfg.get("api_token", ""))

        payload = {
            "device_id": f"{self.cfg.get('device', {}).get('device_id', 'VOLT-TRB-01')}-ARD",
            "serial_no": pack_serial,
            "pack_type": res.pack_type,
            "cells": res.cells,
            "voltage_mv": res.voltage_mv,
            "voltage_v": res.voltage_v,
            "judge": res.judge,
            "ng_code": res.ng_code,
            "ng_label": res.ng_label,
            "retry_count": 0,
            "elapsed_ms": elapsed_ms,
            "plc_d200": res.cells,
            "plc_d201": res.plc_judge,
            "plc_d202": res.voltage_mv,
            "source": "ARDUINO_USB",
        }

        db_ok = False
        db_status_code = 0
        stored_row: dict[str, Any] | None = None

        if post_external_db and db_cfg.get("enabled", True):
            headers = {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}
            try:
                resp = requests.post(
                    db_url,
                    json=payload,
                    headers=headers,
                    timeout=float(db_cfg.get("timeout_sec", 2.0)),
                )
                db_status_code = resp.status_code
                db_ok = resp.status_code in (200, 201)
            except requests.RequestException:
                db_ok = False
                db_status_code = 0
        else:
            db_ok = True
            db_status_code = 201

        if db_callback is not None:
            stored_row = db_callback({**payload, "plc_d203": 1 if db_ok else 0, "db_ok": db_ok})

        d_regs = [res.cells, res.plc_judge, res.voltage_mv, 1 if db_ok else 0]
        head_d = parse_head_d_addr(self.cfg.get("plc", {}).get("head_device", "D200"))
        mc_tx_frame = build_batch_write_d_frame(head_d, d_regs)
        mc_tx_hex = mc_tx_frame.hex(" ").upper()
        mc_rx_hex = ""
        plc_mc3e_ok = False

        plc_cfg = self.cfg.get("plc", {})
        plc_mode = str(plc_cfg.get("mode", "BOTH")).upper()
        if send_plc_tcp and plc_mode in ("MC3E", "BOTH"):
            plc_ip = plc_host_override or str(plc_cfg.get("ip", "127.0.0.1"))
            plc_port = plc_port_override or int(plc_cfg.get("port", 1026))
            try:
                mc_res = RawMc3eTcpClient(
                    plc_ip,
                    plc_port,
                    float(plc_cfg.get("timeout_sec", 2.0)),
                ).batch_write_d(head_d, d_regs)
                plc_mc3e_ok = bool(mc_res["ok"])
                mc_tx_hex = mc_res["tx_hex"]
                mc_rx_hex = mc_res["rx_hex"]
            except OSError:
                plc_mc3e_ok = False

        raw_http_preview = (
            f"POST {db_cfg.get('path', '/api/v1/voltage')} HTTP/1.1\n"
            f"Host: {db_cfg.get('host', '192.168.3.100')}:{db_cfg.get('port', 8600)}\n"
            f"Authorization: Bearer {'*' * max(4, min(12, len(api_token)))}\n"
            f"Content-Type: application/json\n\n"
            f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
        )

        return {
            "measurement": {
                **payload,
                "plc_d203": 1 if db_ok else 0,
                "relay_x0": res.relay_x0,
                "relay_x1": res.relay_x1,
                "db_ok": db_ok,
                "db_status_code": db_status_code,
            },
            "plc": {
                "mode": plc_mode,
                "head_device": f"D{head_d}",
                "registers": {
                    f"D{head_d}": d_regs[0],
                    f"D{head_d + 1}": d_regs[1],
                    f"D{head_d + 2}": d_regs[2],
                    f"D{head_d + 3}": d_regs[3],
                },
                "relay": {"X0_GOOD": res.relay_x0, "X1_NG": res.relay_x1},
                "mc3e_sent": send_plc_tcp,
                "mc3e_ok": plc_mc3e_ok,
                "tx_hex": mc_tx_hex,
                "rx_hex": mc_rx_hex,
            },
            "arduino": {
                "port": client.port,
                "baudrate": client.baudrate,
                "raw": reading["raw"],
                "mcu_ng_code": reading["mcu_ng_code"],
            },
            "http_preview": raw_http_preview,
            "record": stored_row,
        }
