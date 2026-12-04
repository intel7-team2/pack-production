"""Tests for Arduino Uno/Nano + INA226 USB Serial Bridge and FastAPI endpoints."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import station.app as app_mod
from src.arduino_serial_client import (
    ArduinoBridgeService,
    ArduinoSerialClient,
    parse_pack_line,
)
from src.config import DEFAULT_CONFIG_PATH, DEFAULT_FIRMWARE_CONFIG_H, load_config
from src.db_store import VoltageDatabase
from src.judge import NG_LOW, NG_OK, NG_SENSOR_ERR
from src.mc3e_protocol import MockPlcTcpServer


class _FakeSerial:
    """In-memory mock serial port simulating Arduino Uno/Nano responses."""

    def __init__(self, responses: dict[bytes, bytes]):
        self.responses = responses
        self.written: list[bytes] = []
        self.closed = False
        self._last_cmd = b""

    def reset_input_buffer(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        self.written.append(data)
        self._last_cmd = data
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.responses.get(self._last_cmd, b"")

    def close(self) -> None:
        self.closed = True


def test_parse_pack_line():
    assert parse_pack_line("PACK,4,0,16000") == (4, 0, 16000)
    assert parse_pack_line("PACK,6,1,20500\r\n") == (6, 1, 20500)
    with pytest.raises(ValueError):
        parse_pack_line("INVALID")
    with pytest.raises(ValueError):
        parse_pack_line("PACK,4,0,99999")


def test_arduino_serial_client_ping_and_reads():
    fake = _FakeSerial(
        {
            b"P\n": b"PONG,ARDUINO_INA226,OK\r\n",
            b"4\n": b"PACK,4,0,16000\r\n",
            b"6\n": b"PACK,6,1,20200\r\n",
        }
    )
    cli = ArduinoSerialClient("COM5", boot_wait=0.0, serial_factory=lambda *a, **kw: fake)

    p = cli.ping()
    assert p["ok"] is True
    assert p["sensor_ok"] is True

    r4 = cli.read_pack(4)
    assert r4["cells"] == 4
    assert r4["voltage_v"] == 16.0
    assert r4["sensor_ok"] is True

    r6 = cli.read_pack(6)
    assert r6["cells"] == 6
    assert r6["voltage_mv"] == 20200
    assert r6["mcu_ng_code"] == NG_LOW

    fake_nosensor = _FakeSerial({b"P\n": b"PONG,ARDUINO_INA226,NO_SENSOR\n", b"4\n": b"PACK,4,9,0\n"})
    cli_err = ArduinoSerialClient("COM5", boot_wait=0.0, serial_factory=lambda *a, **kw: fake_nosensor)
    assert cli_err.ping()["sensor_ok"] is False
    r_err = cli_err.read_pack(4)
    assert r_err["sensor_ok"] is False
    assert r_err["mcu_ng_code"] == NG_SENSOR_ERR


def test_arduino_bridge_service_db_and_mock_plc(tmp_path: Path):
    cfg = load_config(DEFAULT_CONFIG_PATH)
    cfg["plc"]["head_device"] = "D300"
    db = VoltageDatabase(tmp_path / "ard.db")
    srv = MockPlcTcpServer(host="127.0.0.1", port=0)
    port = srv.start()
    try:
        fake = _FakeSerial({b"4\n": b"PACK,4,0,15920\n"})
        cli = ArduinoSerialClient("COM5", boot_wait=0.0, serial_factory=lambda *a, **kw: fake)
        svc = ArduinoBridgeService(cfg)
        out = svc.inspect_and_dispatch(
            client=cli,
            cells=4,
            serial_no="ARD-TEST-1",
            db_callback=db.insert_measurement,
            send_plc_tcp=True,
            plc_host_override="127.0.0.1",
            plc_port_override=port,
        )
        assert out["measurement"]["ng_code"] == NG_OK
        assert out["measurement"]["source"] == "ARDUINO_USB"
        assert out["plc"]["mc3e_ok"] is True
        assert srv.get_registers(300, 4) == {"D300": 4, "D301": 1, "D302": 15920, "D303": 1}
        assert db.get_stats()["total"] == 1
    finally:
        srv.stop()


def test_station_arduino_api_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cfg_copy = tmp_path / "config.json"
    shutil.copy2(DEFAULT_CONFIG_PATH, cfg_copy)
    fw_h_copy = tmp_path / "config.h"
    shutil.copy2(DEFAULT_FIRMWARE_CONFIG_H, fw_h_copy)
    db_copy = tmp_path / "voltage.db"

    fake = _FakeSerial({b"P\n": b"PONG,ARDUINO_INA226,OK\n", b"4\n": b"PACK,4,0,16125\n"})

    class _PatchedClient(ArduinoSerialClient):
        def __init__(self, port: str, baudrate: int = 115200, timeout: float = 2.0, boot_wait: float = 1.8):
            super().__init__(
                port=port,
                baudrate=baudrate,
                timeout=timeout,
                boot_wait=0.0,
                serial_factory=lambda *a, **kw: fake,
            )

    monkeypatch.setattr(app_mod, "ArduinoSerialClient", _PatchedClient)
    monkeypatch.setattr(
        app_mod,
        "list_serial_ports",
        lambda: [{"device": "COM5", "description": "Arduino Uno (COM5)", "hwid": "USB"}],
    )

    app = app_mod.create_app(config_path=cfg_copy, db_path=db_copy, firmware_config_h=fw_h_copy)
    with TestClient(app) as client:
        r_ports = client.get("/api/arduino/ports")
        assert r_ports.status_code == 200
        assert r_ports.json()["ports"][0]["device"] == "COM5"

        r_ping = client.post("/api/arduino/ping", json={"port": "COM5"})
        assert r_ping.status_code == 200
        assert r_ping.json()["ok"] is True
        assert r_ping.json()["sensor_ok"] is True

        r_start = client.post("/api/plc/mock/start", json={"host": "127.0.0.1", "port": 0})
        assert r_start.status_code == 200

        r_meas = client.post(
            "/api/arduino/measure",
            json={"port": "COM5", "cells": 4, "serial_no": "UNO-001", "send_plc_tcp": True},
        )
        assert r_meas.status_code == 200
        body = r_meas.json()
        assert body["measurement"]["voltage_mv"] == 16125
        assert body["measurement"]["judge"] == "GOOD"
        assert body["plc"]["mc3e_ok"] is True
        assert body["plc"]["registers"] == {"D200": 4, "D201": 1, "D202": 16125, "D203": 1}

        client.post("/api/plc/mock/stop")
