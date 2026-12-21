"""FastAPI station API integration tests for 4S Q03UDV setup."""

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from src.config import DEFAULT_CONFIG_PATH, DEFAULT_FIRMWARE_CONFIG_H
from station.app import create_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg_copy = tmp_path / "config.json"
    shutil.copy2(DEFAULT_CONFIG_PATH, cfg_copy)
    fw_h_copy = tmp_path / "config.h"
    shutil.copy2(DEFAULT_FIRMWARE_CONFIG_H, fw_h_copy)
    db_copy = tmp_path / "voltage.db"
    app = create_app(config_path=cfg_copy, db_path=db_copy, firmware_config_h=fw_h_copy)
    return TestClient(app, client=("127.0.0.1", 50000))


def test_overview_and_index(tmp_path: Path):
    with _make_client(tmp_path) as client:
        r_html = client.get("/")
        assert r_html.status_code == 200
        assert "Q03UDV" in r_html.text
        assert "D800~D804" in r_html.text

        r_ov = client.get("/api/overview")
        assert r_ov.status_code == 200
        data = r_ov.json()
        assert data["track"] == "B"
        assert data["firmware_synced"] is True
        assert data["config"]["plc"]["ip"] == "192.168.3.120"
        assert data["config"]["plc"]["port"] == 5013
        assert data["config"]["plc"]["head_device"] == "D800"


def test_mock_plc_simulate_and_history_csv(tmp_path: Path):
    with _make_client(tmp_path) as client:
        r_start = client.post("/api/plc/mock/start", json={"host": "127.0.0.1", "port": 0})
        assert r_start.status_code == 200
        assert r_start.json()["port"] > 0

        r_sim = client.post("/api/simulate", json={"voltage_v": 15.95, "serial_no": "SIM-4S-01", "cells": 4})
        assert r_sim.status_code == 200
        sim_data = r_sim.json()
        assert sim_data["plc"]["mc3e_ok"] is True
        assert sim_data["plc"]["registers"] == {
            "D800": 0,
            "D801": 1,
            "D802": 15950,
            "D803": 1,
            "D804": 1,
            "D807": 4,
        }

        r_sim6 = client.post("/api/simulate", json={"voltage_v": 24.00, "serial_no": "SIM-6S-01", "cells": 6})
        assert r_sim6.status_code == 200
        assert r_sim6.json()["plc"]["registers"]["D802"] == 24000
        assert r_sim6.json()["plc"]["registers"]["D803"] == 1
        assert r_sim6.json()["plc"]["registers"]["D807"] == 6

        r_list = client.get("/api/measurements?judge=GOOD")
        assert r_list.status_code == 200
        assert len(r_list.json()["items"]) == 2

        r_csv = client.get("/api/measurements/export.csv")
        assert r_csv.status_code == 200
        assert "SIM-4S-01" in r_csv.text

        r_tw = client.post(
            "/api/plc/test-write",
            json={"trig": 0, "done": 2, "voltage_mv": 15840, "plc_judge": 1, "heartbeat": 9},
        )
        assert r_tw.status_code == 200
        assert r_tw.json()["ok"] is True

        r_stop = client.post("/api/plc/mock/stop")
        assert r_stop.status_code == 200


def test_config_update_and_firmware_sync(tmp_path: Path):
    with _make_client(tmp_path) as client:
        cfg = client.get("/api/config").json()
        cfg["device"]["static_ip"] = "192.168.3.99"
        cfg["plc"]["head_device"] = "D850"
        cfg["packs"]["4S"]["min_v"] = 14.50
        r_put = client.put("/api/config", json=cfg)
        assert r_put.status_code == 200

        r_plc = client.get("/api/plc/status")
        assert r_plc.json()["head_device"] == "D850"

        r_chk = client.get("/api/firmware/config-h")
        assert r_chk.json()["synced"] is False

        r_sync = client.post("/api/firmware/sync-config")
        assert r_sync.status_code == 200
        assert r_sync.json()["synced"] is True

        r_chk2 = client.get("/api/firmware/config-h")
        assert r_chk2.json()["synced"] is True
        assert "LOCAL_IP(192, 168, 3, 99)" in r_chk2.json()["on_disk"]
        assert "#define PLC_HEAD_D_ADDR           850" in r_chk2.json()["on_disk"]
        assert "#define PACK_4S_MIN_V             14.50f" in r_chk2.json()["on_disk"]


def test_changes_only_from_this_pc_and_real_plc_only_on_purpose(tmp_path: Path):
    cfg_copy = tmp_path / "config.json"
    shutil.copy2(DEFAULT_CONFIG_PATH, cfg_copy)
    fw_h_copy = tmp_path / "config.h"
    shutil.copy2(DEFAULT_FIRMWARE_CONFIG_H, fw_h_copy)
    app = create_app(config_path=cfg_copy, db_path=tmp_path / "voltage.db", firmware_config_h=fw_h_copy)
    with TestClient(app, client=("192.168.3.77", 50000)) as lan:   # another PC on the line LAN
        assert lan.get("/api/overview").status_code == 200          # watching is fine
        assert lan.delete("/api/measurements").status_code == 403
        assert lan.put("/api/config", json=lan.get("/api/config").json()).status_code == 403
        assert lan.post("/api/plc/test-write", json={"allow_real_plc": True}).status_code == 403
        assert lan.post("/api/simulate", json={"voltage_v": 16.0}).status_code == 403
    with TestClient(app, client=("127.0.0.1", 50000)) as local:
        # mock PLC off: without the flag nothing is sent to the real PLC
        r = local.post("/api/plc/test-write", json={})
        assert r.status_code == 409
