"""ESP32+W5500 LAN HTTP client and Track B Digital Twin simulator."""

from __future__ import annotations

import json
import time
from typing import Any, Callable

import requests

from src.config import parse_head_d_addr
from src.judge import VoltageResult, judge_voltage, normalize_cells, quantize_ina226
from src.mc3e_protocol import RawMc3eTcpClient, build_batch_write_d_frame


class Esp32LanClient:
    """HTTP client talking to ESP32-DevKitC + W5500 over wired Ethernet."""

    def __init__(self, ip: str, port: int = 80, timeout: float = 2.0):
        self.base_url = f"http://{ip}:{int(port)}"
        self.timeout = float(timeout)

    def get_status(self) -> dict[str, Any]:
        resp = requests.get(f"{self.base_url}/status", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()

    def trigger_measure(self, cells: int, serial_no: str = "") -> dict[str, Any]:
        params: dict[str, Any] = {"cells": normalize_cells(cells)}
        if serial_no:
            params["serial"] = serial_no
        resp = requests.post(f"{self.base_url}/measure", params=params, timeout=self.timeout + 1.0)
        resp.raise_for_status()
        return resp.json()

    def clear_relays(self) -> dict[str, Any]:
        resp = requests.post(f"{self.base_url}/relay/clear", timeout=self.timeout)
        resp.raise_for_status()
        return resp.json()


class TrackBSimulator:
    """Faithful software twin of ESP32-DevKitC + W5500 + INA226 inspection cycle."""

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
        self._seq = 0

    def run_cycle(
        self,
        cells: int | str,
        voltage_v: float,
        serial_no: str = "",
        sensor_ok: bool = True,
        force_db_fail: bool = False,
        recontact_recover_v: float | None = None,
        post_to_url: bool = False,
        send_plc_tcp: bool = False,
    ) -> dict[str, Any]:
        """Simulate INA226 read, 0V retry, Bearer Token POST, 24V relay, and MC 3E write."""
        t0 = time.monotonic()
        n_cells = normalize_cells(cells)
        self._seq += 1
        pack_serial = serial_no.strip() or f"SIM-{n_cells}S-{self._seq:04d}"

        sensor_cfg = self.cfg.get("sensor", {})
        open_v = float(sensor_cfg.get("open_contact_v", 1.0))
        max_retries = int(sensor_cfg.get("recontact_retries", 1))

        sampled_v = quantize_ina226(voltage_v) if sensor_ok else 0.0
        retry_count = 0

        if sensor_ok and sampled_v < open_v and max_retries > 0:
            retry_count = 1
            if recontact_recover_v is not None:
                sampled_v = quantize_ina226(recontact_recover_v)

        res: VoltageResult = judge_voltage(n_cells, sampled_v, cfg=self.cfg, sensor_ok=sensor_ok)
        elapsed_ms = max(int(sensor_cfg.get("stabilize_ms", 30)), int((time.monotonic() - t0) * 1000))

        db_cfg = self.cfg.get("db", {})
        db_url = str(db_cfg.get("url") or f"http://{db_cfg.get('host', '127.0.0.1')}:{db_cfg.get('port', 8600)}{db_cfg.get('path', '/api/v1/voltage')}")
        api_token = str(db_cfg.get("api_token", ""))

        payload = {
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
            "plc_d200": res.cells,
            "plc_d201": res.plc_judge,
            "plc_d202": res.voltage_mv,
            "source": "SIMULATOR",
        }

        db_ok = False
        db_status_code = 0
        stored_row: dict[str, Any] | None = None

        if force_db_fail or not db_cfg.get("enabled", True):
            db_ok = False
            db_status_code = 503 if force_db_fail else 0
        elif post_to_url:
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
                if db_ok:
                    stored_row = resp.json().get("record")
            except requests.RequestException:
                db_ok = False
                db_status_code = 0
        elif self.db_callback is not None:
            stored_row = self.db_callback({**payload, "plc_d203": 1, "db_ok": True})
            db_ok = True
            db_status_code = 201
        else:
            db_ok = True
            db_status_code = 201

        d_regs = [res.cells, res.plc_judge, res.voltage_mv, 1 if db_ok else 0]
        head_d = parse_head_d_addr(self.cfg.get("plc", {}).get("head_device", "D200"))
        mc_tx_frame = build_batch_write_d_frame(head_d, d_regs)
        mc_tx_hex = mc_tx_frame.hex(" ").upper()
        mc_rx_hex = ""
        plc_mc3e_ok = False

        plc_cfg = self.cfg.get("plc", {})
        plc_mode = str(plc_cfg.get("mode", "BOTH")).upper()
        if send_plc_tcp and plc_mode in ("MC3E", "BOTH"):
            plc_ip = self.plc_host_override or str(plc_cfg.get("ip", "127.0.0.1"))
            plc_port = self.plc_port_override or int(plc_cfg.get("port", 1026))
            try:
                mc_res = RawMc3eTcpClient(plc_ip, plc_port, float(plc_cfg.get("timeout_sec", 2.0))).batch_write_d(head_d, d_regs)
                plc_mc3e_ok = bool(mc_res["ok"])
                mc_tx_hex = mc_res["tx_hex"]
                mc_rx_hex = mc_res["rx_hex"]
            except OSError:
                plc_mc3e_ok = False

        # If DB failed, still log failed attempt locally if callback provided & wasn't already stored
        if not db_ok and self.db_callback is not None and stored_row is None:
            stored_row = self.db_callback({**payload, "plc_d203": 0, "db_ok": False})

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
            "http_preview": raw_http_preview,
            "record": stored_row,
        }
