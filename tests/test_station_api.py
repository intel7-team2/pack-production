"""API integration tests for FastAPI Web Station endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from station.app import app

client = TestClient(app)


def test_station_core_endpoints() -> None:
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "BATTERY VISION STATION · V2" in r_root.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert "runtime" in h and "v2_calib_exists" in h

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["plc"]["protocol"] == "MC_3E_BINARY"

    r_cal = client.get("/api/v2/calib")
    assert r_cal.status_code == 200
    assert "mid_roi" in r_cal.json()

    r_smp = client.get("/api/samples")
    assert r_smp.status_code == 200
    assert "v2/01_seated_pass.png" in r_smp.json()["v2"]


def test_station_v2_test_all_samples_and_bad_calib() -> None:
    expected = [
        ("v2/01_seated_pass.png", 1, 0),
        ("v2/02_wrong_dir_tilted_ng202.png", 2, 202),
        ("v2/03_lifted_ng202.png", 2, 202),
        ("v2/04_missing_ng201.png", 2, 201),
    ]
    for sample_path, exp_res, exp_ng in expected:
        resp = client.post("/api/v2/test", json={"sample_path": sample_path})
        assert resp.status_code == 200
        body = resp.json()
        assert (body["res"], body["ng"]) == (exp_res, exp_ng)
        assert body["overlay_b64"].startswith("data:image/png;base64,")

    bad_calib = client.get("/api/v2/calib").json()
    bad_calib["ref_edge_y"] = 500  # outside edge_roi
    assert client.post("/api/v2/calib", json=bad_calib).status_code == 400
    old_format = {"mid_roi": [160, 250, 240, 290], "top_roi": [150, 195, 490, 215], "dir_roi": [280, 255, 360, 285]}
    assert client.post("/api/v2/calib", json=old_format).status_code == 400


def test_station_v2_measure_reference() -> None:
    cal = client.get("/api/v2/calib").json()
    r = client.post("/api/v2/calib/measure", json={"calib": cal, "sample_path": "v2/01_seated_pass.png"})
    assert r.status_code == 200
    assert abs(r.json()["ref_edge_y"] - 220) <= 1
    r = client.post("/api/v2/calib/measure", json={"calib": cal, "sample_path": "v2/04_missing_ng201.png"})
    assert r.status_code == 400


def test_station_rejects_v1_camera() -> None:
    assert client.post("/api/camera/v1/snapshot").status_code == 400
