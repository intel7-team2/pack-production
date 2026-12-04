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


def test_station_builtin_labeler_endpoints(tmp_path, monkeypatch) -> None:
    import base64
    import io
    from PIL import Image
    import station.app as app_mod

    monkeypatch.setattr(app_mod, "DATASET_DIR", tmp_path / "ds")
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (20, 40, 60)).save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    up = client.post("/api/dataset/upload", json={"split": "train", "filename": "test_pack.png", "image_b64": b64})
    assert up.status_code == 200
    assert up.json()["saved"]["label_saved"] is False

    sv = client.post(
        "/api/dataset/save-label",
        json={
            "split": "train",
            "filename": "test_pack.png",
            "boxes": [{"cls_id": 0, "cx": 0.3, "cy": 0.3, "w": 0.2, "h": 0.2}],
        },
    )
    assert sv.status_code == 200
    assert sv.json()["saved"]["box_count"] == 1

    al = client.post("/api/dataset/auto-label", json={"split": "train", "filename": "test_pack.png"})
    assert al.status_code == 400  # best.pt not yet trained

    dl = client.post("/api/dataset/delete", json={"split": "train", "filename": "test_pack.png"})
    assert dl.status_code == 200
    assert dl.json()["deleted"]["deleted"] == "test_pack.png"
