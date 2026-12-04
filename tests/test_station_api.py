"""FastAPI station API integration tests using isolated tmp_path storage."""

import json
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
    return TestClient(app)


def test_overview_and_index(tmp_path: Path):
    with _make_client(tmp_path) as client:
        r_html = client.get("/")
        assert r_html.status_code == 200
        assert "TRACK B" in r_html.text

        r_ov = client.get("/api/overview")
        assert r_ov.status_code == 200
        data = r_ov.json()
        assert data["track"] == "B"
        assert data["firmware_synced"] is True
        assert data["arduino"]["firmware_exists"] is True


def test_bearer_token_ingest_and_history_csv(tmp_path: Path):
    with _make_client(tmp_path) as client:
        payload = {"serial_no": "ESP-001", "pack_type": "6S", "voltage_v": 24.15}

        # Unauthorized without Bearer token
        r_unauth = client.post("/api/v1/voltage", json=payload)
        assert r_unauth.status_code == 401

        # Authorized with configured token
        r_ok = client.post(
            "/api/v1/voltage",
            json=payload,
            headers={"Authorization": "Bearer CHANGE_ME_BEARER_TOKEN"},
        )
        assert r_ok.status_code == 201
        rec = r_ok.json()["record"]
        assert rec["pack_type"] == "6S"
        assert rec["judge"] == "GOOD"
        assert rec["plc_d202"] == 24150

        r_list = client.get("/api/measurements?pack_type=6S&judge=GOOD")
        assert r_list.status_code == 200
        assert len(r_list.json()["items"]) == 1

        r_csv = client.get("/api/measurements/export.csv")
        assert r_csv.status_code == 200
        assert "ESP-001" in r_csv.text


def test_mock_plc_and_simulate_flow(tmp_path: Path):
    with _make_client(tmp_path) as client:
        # Start Mock PLC on ephemeral port 0 so test never collides with 1026
        r_start = client.post("/api/plc/mock/start", json={"host": "127.0.0.1", "port": 0})
        assert r_start.status_code == 200
        assert r_start.json()["port"] > 0

        r_sim = client.post("/api/simulate", json={"cells": 4, "voltage_v": 15.95, "serial_no": "SIM-API-1"})
        assert r_sim.status_code == 200
        sim_data = r_sim.json()
        assert sim_data["plc"]["mc3e_ok"] is True
        assert sim_data["plc"]["registers"] == {"D200": 4, "D201": 1, "D202": 15950, "D203": 1}

        r_tw = client.post("/api/plc/test-write", json={"cells": 6, "plc_judge": 2, "voltage_mv": 20100, "db_ok": 1})
        assert r_tw.status_code == 200
        assert r_tw.json()["ok"] is True

        r_stop = client.post("/api/plc/mock/stop")
        assert r_stop.status_code == 200


def test_config_update_and_firmware_sync(tmp_path: Path):
    with _make_client(tmp_path) as client:
        cfg = client.get("/api/config").json()
        cfg["device"]["static_ip"] = "192.168.3.99"
        cfg["plc"]["head_device"] = "D350"
        r_put = client.put("/api/config", json=cfg)
        assert r_put.status_code == 200

        r_plc = client.get("/api/plc/status")
        assert r_plc.json()["head_device"] == "D350"

        r_chk = client.get("/api/firmware/config-h")
        assert r_chk.json()["synced"] is False

        r_sync = client.post("/api/firmware/sync-config")
        assert r_sync.status_code == 200
        assert r_sync.json()["synced"] is True

        r_chk2 = client.get("/api/firmware/config-h")
        assert r_chk2.json()["synced"] is True
        assert "LOCAL_IP(192, 168, 3, 99)" in r_chk2.json()["on_disk"]
        assert "#define PLC_HEAD_D_ADDR         350" in r_chk2.json()["on_disk"]
