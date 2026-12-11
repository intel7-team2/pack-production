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

    r_smp = client.get("/api/samples")
    assert r_smp.status_code == 200
    assert "v1/01_normal_cw.png" in r_smp.json()["v1"]
    assert "v2" not in r_smp.json()


def test_station_rejects_v2_camera() -> None:
    assert client.post("/api/camera/v2/snapshot").status_code == 400


def test_station_builtin_labeler_endpoints(tmp_path, monkeypatch) -> None:
    import base64
    import io
    from PIL import Image
    import station.app as app_mod

    monkeypatch.setattr(app_mod, "DATASET_DIR", tmp_path / "ds")
    monkeypatch.setattr(app_mod, "MODELS_DIR", tmp_path / "models")  # no best.pt, whatever is trained locally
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
