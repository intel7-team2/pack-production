"""API integration tests for FastAPI Web Station endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from station.app import app

client = TestClient(app)


def test_station_core_endpoints() -> None:
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "BATTERY VISION STATION" in r_root.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert "runtime" in h and "dataset_counts" in h

    r_cfg = client.get("/api/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["plc"]["protocol"] == "MC_3E_BINARY"

    r_audit = client.get("/api/dataset/audit")
    assert r_audit.status_code == 200
    assert "splits" in r_audit.json()

    r_cal = client.get("/api/v2/calib")
    assert r_cal.status_code == 200
    assert "mid_roi" in r_cal.json()

    r_smp = client.get("/api/samples")
    assert r_smp.status_code == 200
    assert "v2/01_0deg_pass.png" in r_smp.json()["v2"]


def test_station_v2_test_all_samples_and_bad_calib() -> None:
    expected = [
        ("v2/01_0deg_pass.png", 1, 0),
        ("v2/02_180deg_ng203.png", 2, 203),
        ("v2/03_lifted_ng202.png", 2, 202),
        ("v2/04_missing_ng201.png", 2, 201),
    ]
    for sample_path, exp_res, exp_ng in expected:
        resp = client.post("/api/v2/test", json={"sample_path": sample_path})
        assert resp.status_code == 200
        body = resp.json()
        assert (body["res"], body["ng"]) == (exp_res, exp_ng)
        assert body["overlay_b64"].startswith("data:image/png;base64,")

    bad_calib = {
        "mid_roi": [160, 250, 240, 290],
        "top_roi": [150, 195, 490, 250],
        "dir_roi": [280, 255, 360, 285],
        "backdrop_luma": 225,
        "diff_thresh": 45,
        "mid_min_fill_pct": 60.0,
        "top_max_intrusion_pct": 5.0,
        "dir_max_luma": 65.0,
    }
    bad_resp = client.post("/api/v2/calib", json=bad_calib)
    assert bad_resp.status_code == 400
