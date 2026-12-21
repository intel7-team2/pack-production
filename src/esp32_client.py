"""ESP32+WIZ550io LAN status client and Q03UDV 4S/6S Digital Twin simulator."""

from __future__ import annotations

import time
from typing import Any, Callable

import requests

from src.config import parse_head_d_addr
from src.judge import NG_CELLS, NG_OPEN, NG_SENSOR_ERR, VoltageResult, judge_voltage, quantize_ina226
from src.mc3e_protocol import RawMc3eTcpClient, build_batch_write_d_frame


class Esp32LanClient:
    """HTTP status client talking to ESP32-32S + WIZ550io over wired Ethernet."""

    def __init__(self, ip: str, port: int = 80, timeout: float = 1.0):
        self.base_url = f"http://{ip}:{int(port)}"
        self.timeout = float(timeout)

    def get_status(self) -> dict[str, Any]:
        resp = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()


class TrackBSimulator:
    """Software twin matching ESP32 4S/6S + Q03UDV (D800~D804, D807) MC 3E handshake."""

    def __init__(
        self,
        cfg: dict[str, Any],
        db_callback: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        plc_port_override: int | None = None,
        plc_host_override: str | None = None,
    ):
        self.cfg = cfg
        self.db_callback = db_callback
        self.plc_port_override = plc_port_override
        self.plc_host_override = plc_host_override
        self._done_seq = 0
        self._hb_seq = 0

    def run_cycle(
        self,
        voltage_v: float,
        serial_no: str = "",
        sensor_ok: bool = True,
        recontact_recover_v: float | None = None,
        send_plc_tcp: bool = False,
        simulate_timeout: bool = False,
        cells: int | str = 4,
    ) -> dict[str, Any]:
        """Simulate D807=cells, D800=1 -> SW-I2C read -> D802/D803 -> D801+1 -> D800=0."""
        t0 = time.monotonic()
        sensor_cfg = self.cfg.get("sensor", {})
        open_v = float(sensor_cfg.get("open_contact_v", 1.0))

        try:
            raw_cells = int(str(cells).strip().upper().rstrip("S"))
        except ValueError:
            raw_cells = -1

        sampled_v = quantize_ina226(voltage_v) if sensor_ok else 0.0
        retry_count = 0

        if sensor_ok and raw_cells in (0, 4, 6) and sampled_v < open_v:
            retry_count = 1
            if recontact_recover_v is not None and not simulate_timeout:
                sampled_v = quantize_ina226(recontact_recover_v)

        res: VoltageResult = judge_voltage(sampled_v, cfg=self.cfg, sensor_ok=sensor_ok, cells=cells)
        elapsed_ms = max(int(sensor_cfg.get("stabilize_ms", 30)), int((time.monotonic() - t0) * 1000))
        if res.ng_code in (NG_OPEN, NG_SENSOR_ERR) or (simulate_timeout and res.ng_code != NG_CELLS):
            elapsed_ms = max(elapsed_ms, int(round(float(sensor_cfg.get("contact_timeout_sec", 2.0)) * 1000)))

        plc_cfg = self.cfg.get("plc", {})
        head_d = parse_head_d_addr(plc_cfg.get("head_device", "D800"))
        d_trig_addr = head_d
        d_done_addr = head_d + 1
        d_mv_addr = head_d + 2
        d_judge_addr = head_d + 3
        d_hb_addr = head_d + 4
        d_cells_addr = head_d + 7

        plc_ip = self.plc_host_override or str(plc_cfg.get("ip", "192.168.3.120"))
        plc_port = self.plc_port_override or int(plc_cfg.get("port", 5013))
        plc_timeout = float(plc_cfg.get("timeout_sec", 0.45))

        done_next = (self._done_seq + 1) & 0xFFFF
        hb_next = (self._hb_seq + 1) & 0xFFFF
        trig_val = 0
        d_cells_val = raw_cells if 0 <= raw_cells <= 0xFFFF else 0

        tx_vals_hex = build_batch_write_d_frame(d_mv_addr, [res.voltage_mv, res.plc_judge]).hex(" ").upper()
        rx_vals_hex = ""
        plc_mc3e_ok = False

        if send_plc_tcp:
            try:
                cli = RawMc3eTcpClient(plc_ip, plc_port, timeout=plc_timeout)
                # Read D800~D807 (8 words) atomically; never write D805/D806
                cur_regs, _, _ = cli.batch_read_d(head_d, 8)
                done_next = (cur_regs[1] + 1) & 0xFFFF
                hb_next = (cur_regs[4] + 1) & 0xFFFF

                # 1) PLC: D807(셀 수) 먼저 쓰고 D800=1 시작 트리거
                cli.batch_write_d(d_cells_addr, [d_cells_val])
                cli.batch_write_d(d_trig_addr, [1])
                # 2) ESP32: D802(mV), D803(판정) 먼저 기록
                r_vals = cli.batch_write_d(d_mv_addr, [res.voltage_mv, res.plc_judge])
                tx_vals_hex = r_vals["tx_hex"]
                rx_vals_hex = r_vals["rx_hex"]
                # 3) ESP32: D801 완료 카운터 +1 & D804 하트비트 +1
                r_done = cli.batch_write_d(d_done_addr, [done_next])
                r_hb = cli.batch_write_d(d_hb_addr, [hb_next])
                # 4) PLC가 읽고 D800=0 리셋
                r_clr = cli.batch_write_d(d_trig_addr, [0])

                plc_mc3e_ok = bool(r_vals["ok"] and r_done["ok"] and r_hb["ok"] and r_clr["ok"])
                trig_val = 0 if r_clr["ok"] else 1
            except OSError:
                plc_mc3e_ok = False

        self._done_seq = done_next
        self._hb_seq = hb_next
        pack_serial = serial_no.strip() or f"SIM-{res.pack_type}-{self._done_seq:04d}"

        record_input = {
            "device_id": self.cfg.get("device", {}).get("device_id", "VOLT-TRB-01"),
            "serial_no": pack_serial,
            "pack_type": res.pack_type,
            "cells": res.cells,
            "voltage_mv": res.voltage_mv,
            "voltage_v": res.voltage_v,
            "judge": res.judge,
            "ng_code": res.ng_code,
            "ng_label": res.ng_label,
            "retry_count": retry_count,
            "elapsed_ms": elapsed_ms,
            "plc_head": f"D{head_d}",
            "plc_d_trig": trig_val,
            "plc_d_done": done_next,
            "plc_d_mv": res.voltage_mv,
            "plc_d_judge": res.plc_judge,
            "plc_d_hb": hb_next,
            "plc_d_cells": d_cells_val,
            "plc_ok": plc_mc3e_ok,
            "source": "SIMULATOR",
        }
        db_ok = True
        db_error = ""
        if self.db_callback is not None:
            try:
                stored_row = self.db_callback(record_input)
            except Exception as exc:  # noqa: BLE001 - local DB error must never affect PLC or measurement
                db_ok = False
                db_error = f"{type(exc).__name__}: {exc}"
                stored_row = {**record_input, "db_error": db_error}
        else:
            stored_row = record_input

        return {
            "measurement": {**record_input, "db_ok": db_ok, "db_error": db_error},
            "plc": {
                "protocol": "MC_3E_BINARY",
                "target": f"{plc_ip}:{plc_port}",
                "head_device": f"D{head_d}",
                "registers": {
                    f"D{d_trig_addr}": trig_val,
                    f"D{d_done_addr}": done_next,
                    f"D{d_mv_addr}": res.voltage_mv,
                    f"D{d_judge_addr}": res.plc_judge,
                    f"D{d_hb_addr}": hb_next,
                    f"D{d_cells_addr}": d_cells_val,
                },
                "mc3e_sent": send_plc_tcp,
                "mc3e_ok": plc_mc3e_ok,
                "tx_hex": tx_vals_hex,
                "rx_hex": rx_vals_hex,
            },
            "record": stored_row,
        }
