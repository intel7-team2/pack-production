"""Tests for SQLite DB store, Bearer Token auth, and Track B simulator."""

from pathlib import Path

from src.config import DEFAULT_CONFIG_PATH, load_config
from src.db_store import VoltageDatabase, verify_bearer_token
from src.esp32_client import TrackBSimulator
from src.judge import NG_HIGH, NG_LOW, NG_OK, NG_OPEN, NG_SENSOR_ERR
from src.mc3e_protocol import MockPlcTcpServer


def test_bearer_token_validation():
    assert verify_bearer_token("Bearer secret123", "secret123") is True
    assert verify_bearer_token("bearer secret123", "secret123") is True
    assert verify_bearer_token("Bearer wrong", "secret123") is False
    assert verify_bearer_token("Basic secret123", "secret123") is False
    assert verify_bearer_token(None, "secret123") is False


def test_db_store_crud_and_csv(tmp_path: Path):
    db = VoltageDatabase(tmp_path / "test.db", max_records=3)
    for i in range(4):
        db.insert_measurement(
            {
                "serial_no": f"S-{i}",
                "cells": 4,
                "voltage_mv": 16000 + i * 10,
                "voltage_v": 16.0 + i * 0.01,
                "judge": "GOOD",
                "ng_code": 0,
                "ng_label": "GOOD",
            }
        )
    rows = db.list_measurements(limit=10)
    assert len(rows) == 3  # max_records retention enforced
    assert rows[0]["serial_no"] == "S-3"

    stats = db.get_stats()
    assert stats["total"] == 3
    assert stats["good_count"] == 3
    assert stats["pass_rate_pct"] == 100.0

    csv_text = db.export_csv()
    assert "serial_no" in csv_text
    assert "S-3" in csv_text

    assert db.clear_all() == 3
    assert db.get_stats()["total"] == 0


def test_track_b_simulator_scenarios(tmp_path: Path):
    cfg = load_config(DEFAULT_CONFIG_PATH)
    db = VoltageDatabase(tmp_path / "sim.db")
    srv = MockPlcTcpServer(host="127.0.0.1", port=0)
    port = srv.start()
    try:
        sim = TrackBSimulator(
            cfg,
            db_callback=db.insert_measurement,
            plc_host_override="127.0.0.1",
            plc_port_override=port,
        )

        # 1. GOOD 4S + live Mock PLC write
        r_good = sim.run_cycle(4, 16.00, send_plc_tcp=True)
        assert r_good["measurement"]["ng_code"] == NG_OK
        assert r_good["plc"]["mc3e_ok"] is True
        assert srv.get_registers(200, 4) == {"D200": 4, "D201": 1, "D202": 16000, "D203": 1}

        # 2. NG_LOW 6S
        r_low = sim.run_cycle(6, 20.50, send_plc_tcp=True)
        assert r_low["measurement"]["ng_code"] == NG_LOW
        assert srv.get_registers(200, 4)["D201"] == 2

        # 3. NG_HIGH 4S
        r_high = sim.run_cycle(4, 17.50)
        assert r_high["measurement"]["ng_code"] == NG_HIGH

        # 4. 0V open contact without recovery -> NG_OPEN + 1 retry
        r_open = sim.run_cycle(4, 0.0)
        assert r_open["measurement"]["ng_code"] == NG_OPEN
        assert r_open["measurement"]["retry_count"] == 1

        # 5. 0V open contact recovering on retry
        r_rec = sim.run_cycle(4, 0.0, recontact_recover_v=15.80)
        assert r_rec["measurement"]["ng_code"] == NG_OK
        assert r_rec["measurement"]["retry_count"] == 1

        # 6. DB failure sets D203 = 0
        r_dbfail = sim.run_cycle(4, 16.00, force_db_fail=True, send_plc_tcp=True)
        assert r_dbfail["measurement"]["db_ok"] is False
        assert r_dbfail["plc"]["registers"]["D203"] == 0
        assert srv.get_registers(200, 4)["D203"] == 0

        # 7. Sensor error
        r_err = sim.run_cycle(4, 16.00, sensor_ok=False)
        assert r_err["measurement"]["ng_code"] == NG_SENSOR_ERR
    finally:
        srv.stop()
