"""Tests for SQLite simulation store and Q03UDV D800~D804·D807 simulator."""

from pathlib import Path

from src.config import DEFAULT_CONFIG_PATH, load_config
from src.db_store import VoltageDatabase
from src.esp32_client import TrackBSimulator
from src.judge import NG_CELLS, NG_HIGH, NG_LOW, NG_OK, NG_OPEN, NG_SENSOR_ERR
from src.mc3e_protocol import MockPlcTcpServer, RawMc3eTcpClient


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
                "plc_d_done": i + 1,
                "plc_d_mv": 16000 + i * 10,
                "plc_d_judge": 1,
                "plc_d_hb": i + 1,
                "plc_d_cells": 4,
                "plc_ok": True,
            }
        )
    rows = db.list_measurements(limit=10)
    assert len(rows) == 3
    assert rows[0]["serial_no"] == "S-3"

    stats = db.get_stats()
    assert stats["total"] == 3
    assert stats["good_count"] == 3
    assert stats["pass_rate_pct"] == 100.0

    csv_text = db.export_csv()
    assert "plc_d_done" in csv_text
    assert "plc_d_cells" in csv_text
    assert "S-3" in csv_text

    assert db.clear_all() == 3
    assert db.get_stats()["total"] == 0


def test_q03udv_simulator_scenarios(tmp_path: Path):
    cfg = load_config(DEFAULT_CONFIG_PATH)
    db = VoltageDatabase(tmp_path / "sim.db")
    srv = MockPlcTcpServer(host="127.0.0.1", port=0)
    port = srv.start()
    try:
        # Pre-populate D805/D806 to prove simulator never touches PLC-owned registers.
        RawMc3eTcpClient("127.0.0.1", port, timeout=2.0).batch_write_d(805, [77, 88])

        sim = TrackBSimulator(
            cfg,
            db_callback=db.insert_measurement,
            plc_host_override="127.0.0.1",
            plc_port_override=port,
        )

        # 1. D807 = 0 -> treated as 4S GOOD
        r_zero_cells = sim.run_cycle(15.84, cells=0, send_plc_tcp=True)
        assert r_zero_cells["measurement"]["ng_code"] == NG_OK
        assert r_zero_cells["measurement"]["cells"] == 4
        assert r_zero_cells["plc"]["mc3e_ok"] is True
        assert srv.get_registers(800, 8) == {
            "D800": 0,
            "D801": 1,
            "D802": 15840,
            "D803": 1,
            "D804": 1,
            "D805": 77,
            "D806": 88,
            "D807": 0,
        }

        # 2. D807 = 4 -> 4S NG_LOW
        r_low = sim.run_cycle(13.50, cells=4, send_plc_tcp=True)
        assert r_low["measurement"]["ng_code"] == NG_LOW
        assert srv.get_registers(800, 8) == {
            "D800": 0,
            "D801": 2,
            "D802": 13500,
            "D803": 2,
            "D804": 2,
            "D805": 77,
            "D806": 88,
            "D807": 4,
        }

        # 3. D807 = 6 -> 6S GOOD (24.00 V)
        r_6s = sim.run_cycle(24.00, cells=6, send_plc_tcp=True)
        assert r_6s["measurement"]["ng_code"] == NG_OK
        assert r_6s["measurement"]["cells"] == 6
        assert srv.get_registers(800, 8) == {
            "D800": 0,
            "D801": 3,
            "D802": 24000,
            "D803": 1,
            "D804": 3,
            "D805": 77,
            "D806": 88,
            "D807": 6,
        }

        # 4. D807 = 5 -> invalid cell count NG_CELLS (4)
        r_bad = sim.run_cycle(16.00, cells=5, send_plc_tcp=True)
        assert r_bad["measurement"]["ng_code"] == NG_CELLS
        assert r_bad["measurement"]["ng_label"] == "NG_CELLS"
        assert srv.get_registers(800, 8) == {
            "D800": 0,
            "D801": 4,
            "D802": 16000,
            "D803": 2,
            "D804": 4,
            "D805": 77,
            "D806": 88,
            "D807": 5,
        }

        # 5. NG_HIGH 4S
        r_high = sim.run_cycle(17.50, cells=4)
        assert r_high["measurement"]["ng_code"] == NG_HIGH

        # 6. 0V timeout -> MUST write 0V / NG
        r_open = sim.run_cycle(0.0, cells=4, send_plc_tcp=True, simulate_timeout=True)
        assert r_open["measurement"]["ng_code"] == NG_OPEN
        assert r_open["measurement"]["voltage_mv"] == 0
        assert srv.get_registers(800, 8)["D802"] == 0
        assert srv.get_registers(800, 8)["D803"] == 2
        assert srv.get_registers(800, 8)["D805"] == 77
        assert srv.get_registers(800, 8)["D806"] == 88

        # 7. Open contact recovering before timeout
        r_rec = sim.run_cycle(0.0, recontact_recover_v=15.80, cells=4)
        assert r_rec["measurement"]["ng_code"] == NG_OK
        assert r_rec["measurement"]["retry_count"] == 1

        # 8. Sensor error -> NG_SENSOR_ERR & 0V
        r_err = sim.run_cycle(16.00, sensor_ok=False, cells=4)
        assert r_err["measurement"]["ng_code"] == NG_SENSOR_ERR
        assert r_err["measurement"]["voltage_mv"] == 0

        # 9. Local DB failure must NEVER block PLC transmission
        def _broken_db(_rec):
            raise OSError("disk full")

        sim_broken_db = TrackBSimulator(
            cfg,
            db_callback=_broken_db,
            plc_host_override="127.0.0.1",
            plc_port_override=port,
        )
        r_dbfail = sim_broken_db.run_cycle(24.00, cells=6, send_plc_tcp=True)
        assert r_dbfail["plc"]["mc3e_ok"] is True
        assert r_dbfail["measurement"]["db_ok"] is False
        assert "disk full" in r_dbfail["measurement"]["db_error"]
        assert srv.get_registers(800, 8)["D802"] == 24000
        assert srv.get_registers(800, 8)["D803"] == 1
        assert srv.get_registers(800, 8)["D805"] == 77
        assert srv.get_registers(800, 8)["D806"] == 88
    finally:
        srv.stop()
