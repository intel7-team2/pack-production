"""Unit tests for hardware-free R2 logic: PLC recovery policy, blackbox, tuning, and vision."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from station.r2_logic import (
    IncidentRecorder,
    OnnxLidPoseDetector,
    R2CalibLearner,
    R2TuningStore,
    build_lid_return_candidates,
    classify_housing_pack_type,
    classify_lid_pack_type,
    classify_lid_station,
    decide_plc_error_outcome,
    evaluate_place_recovery_action,
    is_lid_inside_pick_zone,
    resolve_pick_offset,
    resolve_pick_target,
    resolve_pick_z,
    score_four_sides_ncc,
    select_matching_lids,
    split_and_filter_contours,
    subpixel_peak,
    vote_stable_lids,
)


def test_decide_plc_error_outcome() -> None:
    assert decide_plc_error_outcome("pass_through", False, True, 1) == {
        "M422": 0, "M423": 1, "M424": 0, "D420": 0, "D421": 2,
    }
    assert decide_plc_error_outcome("pass_through", False, True, 9) == {
        "M422": 0, "M423": 1, "M424": 0, "D420": 0, "D421": 2,
    }
    assert decide_plc_error_outcome("halt", False, True, 2) == {
        "M422": 0, "M423": 0, "M424": 1, "D420": 2, "D421": 2,
    }
    # Safety guards: EMG or failed HOME retreat must never assert M423=1
    assert decide_plc_error_outcome("pass_through", True, True, 9) == {
        "M422": 0, "M423": 0, "M424": 1, "D420": 9, "D421": 2,
    }
    assert decide_plc_error_outcome("pass_through", False, False, 9) == {
        "M422": 0, "M423": 0, "M424": 1, "D420": 9, "D421": 2,
    }


def test_evaluate_place_recovery_action() -> None:
    assert evaluate_place_recovery_action(0, 2, 2, True, True, False) == "retry"
    assert evaluate_place_recovery_action(1, 2, 5, True, False, False) == "abort_drop"
    assert evaluate_place_recovery_action(1, 2, 5, False, True, False) == "abort_drop"
    assert evaluate_place_recovery_action(2, 2, 5, True, True, False) == "abort_exhausted"
    assert evaluate_place_recovery_action(0, 2, 5, True, True, True) == "abort_halt"


def test_r2_tuning_store_ema_clamps_and_rollback(tmp_path: Path) -> None:
    store = R2TuningStore(tmp_path, [547.32, -213.64], 0.150, -1.048)

    # First 2 samples accumulate without applying
    r1 = store.record_station_error("S1_BL", 4.0, -4.0, auto_apply=True)
    r2 = store.record_station_error("S1_BL", 4.0, -4.0, auto_apply=True)
    assert r1["applied"] is False and r2["applied"] is False
    assert r2["station_offsets_mm"] == {}

    # 3rd sample triggers EMA (alpha=0.25 -> 1.0, -1.0)
    r3 = store.record_station_error("S1_BL", 4.0, -4.0, auto_apply=True)
    assert r3["applied"] is True
    assert r3["station_offsets_mm"]["S1_BL"] == [1.0, -1.0]
    assert (tmp_path / "r2_tuning.json").is_file()
    assert (tmp_path / "r2_tuning_history.jsonl").is_file()

    # Clamp bounds: push repeated extreme errors and confirm <= 12mm / <= 6mm / +-20% scale
    for _ in range(30):
        store.record_place_success(
            "S1_BL",
            init_err_xy=(100.0, -100.0),
            z_drift_px=(-40.0, 40.0),
            dz_mm=-22.0,
            final_place_xy=(600.0, -250.0),
            auto_apply=True,
        )
    snap = store.snapshot()
    assert snap["station_offsets_mm"]["S1_BL"][0] == pytest.approx(12.0)
    assert snap["station_offsets_mm"]["S1_BL"][1] == pytest.approx(-12.0)
    assert snap["place_xy_delta_mm"][0] == pytest.approx(6.0)
    assert snap["place_xy_delta_mm"][1] == pytest.approx(-6.0)
    assert 0.80 <= snap["du_dz_scale"] <= 1.20
    assert 0.80 <= snap["dv_dz_scale"] <= 1.20

    rb = store.rollback()
    assert rb["rolled_back"] is True
    assert rb["station_offsets_mm"] == {}
    assert rb["place_xy_delta_mm"] == [0.0, 0.0]
    assert rb["du_dz_scale"] == pytest.approx(1.0)
    assert rb["dv_dz_scale"] == pytest.approx(1.0)


def test_incident_recorder_creates_report_and_blocks_traversal(tmp_path: Path) -> None:
    rec = IncidentRecorder(tmp_path / "incidents")
    rec.begin_cycle({"target_station": "S2_BR"})
    rec.add_event("PLACE_SERVO", {"z_lvl": 310.0, "housing_corr": 0.45, "lid_corr": 0.81, "err_px": [2.0, 1.0], "corr_xy_mm": [25.0, 2.0], "clamp_hit": True})
    rec.add_event("PLACE_SERVO", {"z_lvl": 288.0, "housing_corr": 0.82, "lid_corr": 0.80, "err_px": [8.0, -6.0], "corr_xy_mm": [3.0, 2.0]})
    rec.add_event("SEAT_PRESS", {"op_state": 2, "p": [547.0, -213.0, 277.5, 180.0, 0.0, 177.67]})
    rec.add_frame("on_fault", np.full((60, 80, 3), 180, dtype=np.uint8))

    saved = rec.save_incident("SEAT_PRESS_VIOLATE")
    inc_dir = Path(saved["path"])
    assert (inc_dir / "trajectory.json").is_file()
    assert (inc_dir / "diagnosis_report.md").is_file()
    assert len(list((inc_dir / "frames").glob("*.jpg"))) == 1
    assert "TEMPLATE_MISMATCH" in saved["category"]
    assert "PARALLAX_DRIFT" in saved["category"]
    assert "SEAT_COLLISION_OR_TORQUE" in saved["category"]

    listed = rec.list_incidents()
    assert len(listed) == 1 and listed[0]["id"] == saved["id"]
    detail = rec.read_incident(saved["id"])
    assert "R2 PLACE 장애 자동 진단 리포트" in detail["report_md"]

    with pytest.raises(FileNotFoundError):
        rec.read_incident("../../windows")


def test_score_four_sides_ncc_and_fallback() -> None:
    tpl = np.full((120, 120), 220, dtype=np.uint8)
    cv2.rectangle(tpl, (42, 16), (78, 34), 35, -1)  # asymmetric pogo marker near TOP
    cv2.circle(tpl, (60, 70), 10, 90, -1)

    for expected, rot in [
        ("TOP", None),
        ("RIGHT", cv2.ROTATE_90_CLOCKWISE),
        ("BOTTOM", cv2.ROTATE_180),
        ("LEFT", cv2.ROTATE_90_COUNTERCLOCKWISE),
    ]:
        sample = tpl if rot is None else cv2.rotate(tpl, rot)
        patch_bgr = cv2.cvtColor(sample, cv2.COLOR_GRAY2BGR)
        side, scores = score_four_sides_ncc(patch_bgr, tpl)
        assert side == expected
        assert scores[expected] > 80.0

    # Fallback without template must still return valid side + 4 keys
    side_fb, scores_fb = score_four_sides_ncc(cv2.cvtColor(tpl, cv2.COLOR_GRAY2BGR), None)
    assert side_fb in ("TOP", "RIGHT", "BOTTOM", "LEFT")
    assert set(scores_fb.keys()) == {"TOP", "RIGHT", "BOTTOM", "LEFT"}


def test_vote_stable_lids_drops_flicker_and_computes_median() -> None:
    def mk(st: str, x: float, y: float, rz: float, edge: str = "TOP") -> dict:
        return {
            "station": st,
            "robot_xy": [x, y],
            "bearing_deg": 0.0,
            "target_rz": rz,
            "edge": edge,
            "margin": 12.0,
            "center_px": [500.0, 400.0],
        }

    frames = [
        [mk("S1_BL", 120.0, -300.0, 177.0), mk("CENTER", 200.0, -380.0, 40.0)],  # flicker CENTER once
        [mk("S1_BL", 122.0, -302.0, 178.0)],
        [mk("S1_BL", 121.0, -301.0, 177.5)],
    ]
    voted = vote_stable_lids(frames)
    assert len(voted) == 1
    assert voted[0]["station"] == "S1_BL"
    assert voted[0]["robot_xy"] == [121.0, -301.0]
    assert voted[0]["votes"] == 3


def test_split_and_filter_contours_and_resolve_offset() -> None:
    # 1 px = 1 mm metric homography
    H = np.eye(3, dtype=np.float64)
    mask = np.zeros((320, 320), dtype=np.uint8)
    # Two touching 70x70 squares connected by a narrow bridge
    cv2.rectangle(mask, (40, 40), (110, 110), 255, -1)
    cv2.rectangle(mask, (112, 40), (182, 110), 255, -1)
    cv2.rectangle(mask, (108, 65), (116, 85), 255, -1)
    # Tiny noise (should be dropped)
    cv2.rectangle(mask, (10, 10), (22, 22), 255, -1)

    cnts = split_and_filter_contours(mask, H, min_area_px=900, min_mm=42.0, max_mm=108.0)
    assert len(cnts) == 2

    hdata = {
        "lid_top_xy_offset_mm": [-5.0, -15.0],
        "station_offsets_mm": {"S1_BL": [1.5, -2.0]},
        "center_robot_xy": [180.0, -370.0],
        "parallax_slope_x": [0.02, 0.0],
        "parallax_slope_y": [0.0, 0.03],
        "pick_z_station_mm": 289.5,
        "pick_z_floor_mm": 291.0,
    }
    tuning_snap = {"station_offsets_mm": {"S1_BL": [2.0, 1.0]}}
    ox, oy, pz = resolve_pick_offset("S1_BL", (230.0, -320.0), hdata, tuning_snap)
    assert ox == pytest.approx(-5.0 + 1.5 + 1.0 + 2.0)
    assert oy == pytest.approx(-15.0 - 2.0 + 1.5 + 1.0)
    assert pz == pytest.approx(289.5)

    _, _, pz_floor = resolve_pick_offset("CENTER", (180.0, -370.0), hdata, tuning_snap)
    assert pz_floor == pytest.approx(291.0)


def test_resolve_pick_target_uses_fixed_station_and_snaps_rz() -> None:
    hdata = {
        "station_fixed_xy_mm": {"S1_BL": [112.15, -295.41]},
        "station_offsets_mm": {"S1_BL": [1.5, -2.0]},
        "lid_top_xy_offset_mm": [-5.0, -15.0],
        "center_robot_xy": [180.0, -370.0],
        "parallax_slope_x": [0.05, 0.0],
        "parallax_slope_y": [0.0, 0.05],
        "pick_z_station_mm": 289.0,
        "pick_z_floor_mm": 291.0,
    }
    tuning_snap = {"station_offsets_mm": {"S1_BL": [2.0, 1.0]}}

    # Within +-25 deg of place_rz -> fixed XY + offsets + rz snapped to place_rz
    px, py, pz, rz = resolve_pick_target("S1_BL", (83.1, -246.3), 173.5, 177.67, hdata, tuning_snap)
    assert px == pytest.approx(112.15 + 1.5 + 2.0, abs=0.02)
    assert py == pytest.approx(-295.41 - 2.0 + 1.0, abs=0.02)
    assert pz == pytest.approx(289.0)
    assert rz == pytest.approx(177.67)

    # Rotated 90 deg away from place_rz on fixed station -> preserves rotated rz
    px2, py2, _, rz2 = resolve_pick_target("S1_BL", (83.1, -246.3), 87.67, 177.67, hdata, tuning_snap)
    assert (px2, py2) == (px, py)
    assert rz2 == pytest.approx(87.67)

    # CENTER uses vision raw XY + resolve_pick_offset and preserves target_rz
    cx, cy, cz, crz = resolve_pick_target("CENTER", (180.0, -370.0), 48.2, 177.67, hdata, tuning_snap)
    assert cx == pytest.approx(180.0 - 5.0)
    assert cy == pytest.approx(-370.0 - 15.0)
    assert cz == pytest.approx(291.0)
    assert crz == pytest.approx(48.2)


def test_onnx_detector_missing_and_dataset_labeler_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import station.app as station_app
    from scripts.train_r2_lid_pose import build_split

    det = OnnxLidPoseDetector(tmp_path / "missing.onnx")
    assert det.available is False
    assert det.orient_available is False
    assert det.reload() is False

    real_pose = Path(__file__).resolve().parent.parent / "configs" / "r2" / "lid_pose.onnx"
    if real_pose.is_file():
        real_det = OnnxLidPoseDetector(real_pose)
        assert real_det.available is True
        if real_pose.with_name("lid_orient.onnx").is_file():
            assert real_det.orient_available is True

    raw_dir = tmp_path / "raw"
    lbl_dir = tmp_path / "labels"
    raw_dir.mkdir()
    lbl_dir.mkdir()
    monkeypatch.setattr(station_app, "R2_DATASET_RAW", raw_dir)
    monkeypatch.setattr(station_app, "R2_DATASET_LABELS", lbl_dir)

    for idx in range(6):
        cv2.imwrite(str(raw_dir / f"sample_{idx}.jpg"), np.full((72, 128, 3), 200, dtype=np.uint8))

    assert (station_app.STATIC_DIR / "r2_labeler.html").is_file()
    page_resp = station_app.r2_labeler_page()
    assert page_resp.path.name == "r2_labeler.html"

    for idx in range(6):
        res = station_app.api_r2_dataset_label(station_app.R2DatasetLabelReq(
            stem=f"sample_{idx}",
            items=[station_app.R2PoseAnnItem(xc=640.0, yc=360.0, w=84.0, h=76.0, cx=640.0, cy=360.0, px=640.0, py=325.0)],
        ))
        assert res["count"] == 1

    r_list = station_app.api_r2_dataset_list()
    assert len(r_list["items"]) == 6
    assert all(it["labeled"] for it in r_list["items"])

    n_tr, n_val = build_split(raw_dir, lbl_dir, tmp_path / "yolo_pose", val_ratio=0.2)
    assert n_tr == 5 and n_val == 1
    assert (tmp_path / "yolo_pose" / "data.yaml").is_file()


def test_r2_station_teach_route_and_ui() -> None:
    import station.app as station_app

    assert station_app.R2StationTeachReq(station="S1_BL").station == "S1_BL"
    paths = {getattr(r, "path", "") for r in station_app.app.routes}
    assert "/api/r2/station/teach" in paths
    assert "/api/r2/place/teach" in paths
    html = (station_app.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "btnR2PolPass" in html
    assert "r2IncidentsBox" in html
    assert "btnR2CapData" in html
    assert "teachR2Station('S1_BL')" not in html
    assert 'onclick="nudgeR2Seat(' not in html


def test_subpixel_peak_interpolation() -> None:
    yy, xx = np.mgrid[0:9, 0:9]
    grid = (1.0 - 0.12 * (xx - 3.25) ** 2 - 0.15 * (yy - 4.4) ** 2).astype(np.float32)
    px, py = subpixel_peak(grid, 3, 4)
    assert px == pytest.approx(3.25, abs=1e-3)
    assert py == pytest.approx(4.4, abs=1e-3)

    # Border maximum stays cleanly at border without error
    assert subpixel_peak(grid, 0, 0) == (0.0, 0.0)

    # Steep asymmetric parabola clamps within [-0.5, 0.5]
    steep = np.array([[0.1, 0.1, 0.1], [0.99, 1.0, -5.0], [0.1, 0.1, 0.1]], dtype=np.float32)
    sx, _ = subpixel_peak(steep, 1, 1)
    assert 0.5 <= sx <= 1.5


def test_build_lid_return_candidates() -> None:
    hdata = {"center_robot_xy": [183.65, -371.15], "pick_z_floor_mm": 289.0}

    cands = build_lid_return_candidates(
        "S1_BL", [112.15, -295.41, 289.0, 180.0, 0.0, 177.67], hdata, 180.0, 0.0, 177.67
    )
    assert len(cands) == 2
    assert cands[0][0] == "원래 위치 S1_BL"
    assert cands[0][1] == [112.15, -295.41, 291.0, 180.0, 0.0, 177.67]
    assert cands[1][0] == "박스 중앙"
    assert cands[1][1] == [183.65, -371.15, 291.0, 180.0, 0.0, 177.67]

    # Pick near box center does not add a redundant duplicate box-center candidate
    near_center = build_lid_return_candidates(
        "CENTER", [185.0, -372.0, 289.0, 180.0, 0.0, 42.0], hdata, 180.0, 0.0, 177.67
    )
    assert len(near_center) == 1
    assert near_center[0][0] == "원래 위치 CENTER"

    # Missing pick_at falls back straight to box center
    no_pick = build_lid_return_candidates(None, None, hdata, 180.0, 0.0, 177.67)
    assert len(no_pick) == 1 and no_pick[0][0] == "박스 중앙"


def test_tuning_store_parallax_scale_sign(tmp_path: Path) -> None:
    store = R2TuningStore(tmp_path, [547.32, -213.64], 0.15, -1.0)
    for _ in range(5):
        snap = store.record_place_success(
            "S3_FR",
            z_drift_px=(4.0, 1.0),
            dz_mm=-22.0,
            auto_apply=True,
        )
    assert snap["du_dz_scale"] > 1.0
    assert snap["dv_dz_scale"] < 1.0


def test_r2_tuning_seat_offset_and_updates(tmp_path: Path) -> None:
    store = R2TuningStore(tmp_path, [547.32, -213.64], 0.320, -1.010)

    # First place_xy update increments updates even before station hits 3 samples
    s1 = store.record_place_success(
        "CENTER",
        init_err_xy=(1.0, -1.0),
        final_place_xy=(550.0, -216.0),
        auto_apply=True,
    )
    assert s1["updates"] == 1
    assert s1["seat_offset_mm"] == [0.0, 0.0]

    # Winning retry nudge (0, -1.2) learns 50% EMA -> (0.0, -0.6)
    s2 = store.record_place_success(
        "CENTER",
        seat_nudge_mm=(0.0, -1.2),
        auto_apply=True,
    )
    assert s2["seat_offset_mm"] == [0.0, -0.6]
    assert s2["updates"] == 2

    # Subsequent attempt-0 pass (0, 0) preserves learned seat_offset_mm
    s3 = store.record_place_success(
        "CENTER",
        seat_nudge_mm=(0.0, 0.0),
        auto_apply=True,
    )
    assert s3["seat_offset_mm"] == [0.0, -0.6]

    # Manual nudge adds and clamps cleanly within +-5.0 mm
    s4 = store.nudge_seat_offset(0.0, -0.5)
    assert s4["seat_offset_mm"] == [0.0, -1.1]
    for _ in range(15):
        s_clamp = store.nudge_seat_offset(1.0, -1.0)
    assert s_clamp["seat_offset_mm"] == [5.0, -5.0]

    # Reset zeroes seat_offset_mm; rollback zeroes everything including updates
    s_reset = store.nudge_seat_offset(reset=True)
    assert s_reset["seat_offset_mm"] == [0.0, 0.0]
    store.nudge_seat_offset(0.5, -0.5)
    rb = store.rollback()
    assert rb["seat_offset_mm"] == [0.0, 0.0]
    assert rb["updates"] == 0


def test_center_station_ignores_fixed_pick_offset(tmp_path: Path) -> None:
    store = R2TuningStore(tmp_path, [547.32, -213.64], 0.320, -1.010)
    for _ in range(5):
        res = store.record_station_error("CENTER", 5.0, 5.0, auto_apply=True)
        assert res["applied"] is False
        assert res["samples"] == 0
    assert store.snapshot()["station_offsets_mm"] == {}
    assert store.data.get("station_samples", {}).get("CENTER") is None

    hdata = {
        "lid_top_xy_offset_mm": [-5.0, -15.0],
        "center_robot_xy": [180.0, -370.0],
    }
    ox, oy, _ = resolve_pick_offset(
        "CENTER",
        (180.0, -370.0),
        hdata,
        {"station_offsets_mm": {"CENTER": [3.5, 3.2]}},
    )
    assert ox == pytest.approx(-5.0)
    assert oy == pytest.approx(-15.0)


def test_r2_tuning_sync_place_base_resets_once(tmp_path: Path) -> None:
    store = R2TuningStore(tmp_path, [548.4, -227.5], 0.320, -1.010)
    store.data["place_xy_delta_mm"] = [0.3, -6.0]
    store.data["seat_offset_mm"] = [0.0, -3.6]
    store.data["du_dz_scale"] = 0.91
    store._save()

    sig = "548.40,-227.50|93.68,-12.35"
    assert store.sync_place_base(sig) is True
    assert store.data["place_xy_delta_mm"] == [0.0, 0.0]
    assert store.data["seat_offset_mm"] == [0.0, 0.0]
    assert store.data["du_dz_scale"] == pytest.approx(0.91)

    store.nudge_seat_offset(0.0, -0.5)
    assert store.sync_place_base(sig) is False
    assert store.data["seat_offset_mm"] == [0.0, -0.5]

    assert store.sync_place_base("548.50,-227.60|94.00,-12.00") is True
    assert store.data["seat_offset_mm"] == [0.0, 0.0]


def test_r2_calib_learner_pick_tiers_z_split_and_loo(tmp_path: Path) -> None:
    learner = R2CalibLearner(tmp_path)
    assert learner.summary()["pick_model_mode"] == "NONE"
    assert learner.predict_pick_residual((180.0, -370.0), 0.0) == (0.0, 0.0)

    def true_res(x: float, y: float, rz_deg: float) -> tuple[float, float]:
        rad = np.radians(rz_deg)
        dx = 3.0 + 0.04 * (x - 180.0) - 0.02 * (y + 370.0) + 1.8 * float(np.cos(rad))
        dy = -4.0 + 0.03 * (x - 180.0) + 0.05 * (y + 370.0) + 1.5 * float(np.sin(rad))
        return dx, dy

    pts = [
        (150.0, -340.0, 0.0),
        (210.0, -340.0, 90.0),
        (150.0, -400.0, 180.0),
        (210.0, -400.0, -90.0),
        (180.0, -370.0, 45.0),
        (165.0, -355.0, -135.0),
        (200.0, -385.0, 30.0),
        (170.0, -395.0, 150.0),
        (195.0, -345.0, -45.0),
        (185.0, -375.0, -170.0),
    ]
    modes: list[str] = []
    for x, y, rz in pts:
        dx, dy = true_res(x, y, rz)
        s = learner.add_pick_sample("CENTER", [x, y], [x, y], rz, [x + dx, y + dy], rz, 278.5, z_verified=True)
        modes.append(s["pick_model_mode"])

    assert modes[0] == "OFFSET" and modes[2] == "OFFSET"
    assert modes[3] == "RIDGE_AFFINE"
    assert modes[5] == "RIDGE_AFFINE_RZ"
    assert modes[9] == "AFFINE_RBF"

    # Separate station Z vs floor Z
    s_st = learner.add_pick_sample("S1_BL", [112.0, -295.0], [112.15, -295.41], 177.67, [112.15, -295.41], 177.67, 289.0, z_verified=True)
    assert s_st["pick_z_station_mm"] == pytest.approx(289.0)
    assert s_st["pick_z_floor_mm"] == pytest.approx(278.5)
    assert s_st["pick_loo_rmse_mm"] is not None and s_st["pick_loo_rmse_mm"] < 1.5

    # Held-out prediction accuracy
    tx, ty, trz = 175.0, -365.0, 60.0
    exp_dx, exp_dy = true_res(tx, ty, trz)
    pdx, pdy = learner.predict_pick_residual((tx, ty), trz)
    assert abs(pdx - exp_dx) < 0.8
    assert abs(pdy - exp_dy) < 0.8

    # resolve_pick_target applies residual only to CENTER, not S1_BL
    hdata = {
        "station_fixed_xy_mm": {"S1_BL": [112.15, -295.41]},
        "lid_top_xy_offset_mm": [0.0, 0.0],
        "center_robot_xy": [180.0, -370.0],
        "pick_z_station_mm": 289.0,
        "pick_z_floor_mm": 278.5,
    }
    cx, cy, _, _ = resolve_pick_target("CENTER", (tx, ty), trz, 177.67, hdata, pick_residual_fn=learner.predict_pick_residual)
    assert cx == pytest.approx(tx + pdx, abs=0.02)
    assert cy == pytest.approx(ty + pdy, abs=0.02)
    sx, sy, _, _ = resolve_pick_target("S1_BL", (tx, ty), 177.67, 177.67, hdata, pick_residual_fn=learner.predict_pick_residual)
    assert (sx, sy) == (112.15, -295.41)

    # Toggle off returns (0, 0)
    learner.set_enabled(False)
    assert learner.predict_pick_residual((tx, ty), trz) == (0.0, 0.0)
    learner.set_enabled(True)

    # Delete sample refits cleanly
    last_id = learner.summary()["recent_pick"][0]["id"]
    after_del = learner.delete_sample("pick", last_id)
    assert after_del["pick_count"] == 10

    # Extreme outlier clamps residual within +-20mm
    out_learner = R2CalibLearner(tmp_path / "clamp")
    out_learner.add_pick_sample("CENTER", [180.0, -370.0], [180.0, -370.0], 0.0, [240.0, -430.0], 0.0, 278.5)
    cdx, cdy = out_learner.predict_pick_residual((180.0, -370.0), 0.0)
    assert cdx == pytest.approx(20.0)
    assert cdy == pytest.approx(-20.0)


def test_r2_calib_learner_place_fit(tmp_path: Path) -> None:
    learner = R2CalibLearner(tmp_path)
    base_j_inv = np.array([[0.700, 0.091], [0.216, -1.439]], dtype=np.float64)
    J_inv_true = np.array([[0.740, 0.095], [0.220, -1.480]], dtype=np.float64)
    J_true = np.linalg.inv(J_inv_true)
    du_dz, dv_dz = 0.30, -1.01
    true_off = (92.5, -10.5)
    true_seat_z = 273.5
    lid_h = 24.8

    for i, (dxy_true, curr_z) in enumerate([
        ([0.0, -1.5], 288.0),
        ([1.2, 0.8], 288.0),
        ([-2.0, -0.5], 288.0),
        ([2.5, -2.5], 288.0),
        ([-3.0, 2.0], 300.0),
        ([1.5, 2.8], 300.0),
    ]):
        ou, ov = 940.0 + (i % 3), 500.0 - (i % 2)
        dz = (curr_z - true_seat_z) + lid_h
        tgt_u = ou + true_off[0] + du_dz * dz
        tgt_v = ov + true_off[1] + dv_dz * dz
        du, dv = J_true @ np.array(dxy_true, dtype=np.float64)
        lu, lv = tgt_u - du, tgt_v - dv
        rxy = [548.4, -227.5]
        txy = [rxy[0] + dxy_true[0], rxy[1] + dxy_true[1]]
        learner.add_place_sample([ou, ov], [lu, lv], curr_z, rxy, txy, true_z=true_seat_z, z_verified=True)

    fit = learner.fit_place_params(base_j_inv, du_dz, dv_dz, 274.41, lid_h)
    assert fit["ok"] is True
    assert fit["n_samples"] == 6
    assert fit["housing_tpl_to_4mag"][0] == pytest.approx(true_off[0], abs=0.2)
    assert fit["housing_tpl_to_4mag"][1] == pytest.approx(true_off[1], abs=0.2)
    assert fit["seat_z_mm"] == pytest.approx(true_seat_z, abs=0.1)
    assert fit["rmse_mm"] < 0.2
    for r in range(2):
        for c in range(2):
            bv = float(base_j_inv[r, c])
            margin = 0.25 * abs(bv) + 0.05
            assert bv - margin <= fit["j_inv_place"][r][c] <= bv + margin


def test_r2_learn_routes_and_ui() -> None:
    import station.app as station_app

    paths = {r.path for r in station_app.app.routes}
    for ep in (
        "/api/r2/learn/pick/probe",
        "/api/r2/learn/place/probe",
        "/api/r2/learn/jog",
        "/api/r2/learn/test",
        "/api/r2/learn/confirm",
        "/api/r2/learn/cancel",
        "/api/r2/learn/sample/delete",
        "/api/r2/learn/toggle",
        "/api/r2/z_heights",
    ):
        assert ep in paths
    html = (station_app.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "learnR2PickProbe()" in html
    assert "learnR2PlaceProbe()" in html
    assert "learnR2Confirm(true)" in html
    assert "saveR2ZHeights()" in html


def test_r2_unified_plc_trace_and_tab04_ui(monkeypatch) -> None:
    import station.app as station_app

    fake_r2 = {
        "available": True,
        "enabled": True,
        "connected": True,
        "ip": "192.168.3.130",
        "port": 5011,
        "tx": {"M420": 1},
        "actual": {"M420": 1, "M421": 0, "M521": 1, "M510": 1, "D420": 0, "D251": 0},
        "mismatches": [],
        "events": [{"ts": "14:55:00.123", "src": "R2", "dir": "TX", "summary": "M420=1"}],
    }
    monkeypatch.setattr(station_app, "_fetch_r2_plc_status", lambda: fake_r2)
    out = station_app.api_plc_trace()
    assert "connected" in out and "monitor" in out and "events" in out
    assert out["r2"]["tx"]["M420"] == 1
    assert out["r2"]["actual"]["M521"] == 1
    assert out["r2"]["events"][0]["src"] == "R2"

    paths = {getattr(r, "path", "") for r in station_app.app.routes}
    assert "/api/r2/plc/clear_error" in paths

    html = (station_app.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for token in ("brIncludeR2", "5020", "plcR2Badge", "clearR2PlcError()", "tfV2", "tfR2", "M420", "M421", "D420", "D251", "M521", "M510"):
        assert token in html


def test_single_port_plc_gateway_and_proxy_client(monkeypatch) -> None:
    import importlib
    import threading
    import types
    from src.vision_plc_bridge import MockPLC, start_plc_gateway

    # .venv intentionally excludes pyrealsense2/neuromeka (installed in system Python 3.12)
    monkeypatch.setitem(sys.modules, "pyrealsense2", types.ModuleType("pyrealsense2"))
    nm_mod = types.ModuleType("neuromeka")
    nm_mod.IndyDCP3 = object  # type: ignore[attr-defined]
    nm_enums = types.ModuleType("neuromeka.enums")
    nm_enums.DigitalState = types.SimpleNamespace(ON=1, OFF=0)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "neuromeka", nm_mod)
    monkeypatch.setitem(sys.modules, "neuromeka.enums", nm_enums)
    sys.modules.pop("station.r2_worker", None)
    r2_worker = importlib.import_module("station.r2_worker")
    ProxyMCClient = r2_worker.ProxyMCClient

    class _SilentMockPLC(MockPLC):
        def _cli(self) -> None:
            return

    mock_plc = _SilentMockPLC({"v2_trig": "M462", "v2_done": "M463", "v2_result": "D256", "v2_ng_code": "D257"})
    mock_plc.bits["M421"] = 1
    mock_plc.words["D710"] = 3

    plc_lock = threading.Lock()
    plc_holder = {"plc": mock_plc, "ip": "192.168.3.130", "port": 5020, "mock_plc": True}
    gw = start_plc_gateway(0, plc_lock, plc_holder)
    try:
        proxy = ProxyMCClient(f"http://127.0.0.1:{gw.port}")
        health = proxy.check_health()
        assert health["connected"] is True
        assert health["port"] == 5020

        # Read/write through gateway operates on the exact same MockPLC instance
        assert proxy.batchread_bitunits("M421", 1) == [1]
        assert proxy.batchread_wordunits("D710", 1) == [3]
        proxy.batchwrite_bitunits("M420", [1])
        proxy.batchwrite_wordunits("D421", [2])
        assert mock_plc.bits["M420"] == 1
        assert mock_plc.words["D421"] == 2

        ops_res = proxy.batch_ops([
            {"op": "write_bits", "head": "M422", "values": [1]},
            {"op": "read_bits", "head": "M420", "size": 3},
            {"op": "read_words", "head": "D420", "size": 2},
        ])
        assert ops_res[0] is None
        assert ops_res[1] == [1, 1, 1]
        assert ops_res[2] == [0, 2]

        # Disconnected PLC returns 503 error
        with plc_lock:
            plc_holder["plc"] = None
        with pytest.raises(RuntimeError, match="PLC"):
            proxy.batchread_bitunits("M420", 1)
        with pytest.raises(RuntimeError, match="PLC"):
            proxy.check_health()
    finally:
        gw.close()


def test_classify_lid_station_metric_margin() -> None:
    hdata = {
        "center_robot_xy": [183.65, -371.15],
        "lid_top_xy_offset_mm": [20.58, -30.78],
        "parallax_slope_x": [-0.05841, 0.0],
        "parallax_slope_y": [0.0, -0.05841],
        "station_fixed_xy_mm": {
            "S1_BL": [112.15, -295.41],
            "S2_BR": [253.12, -296.49],
            "S3_FR": [252.64, -447.29],
            "S4_FL": [116.68, -445.40],
        },
    }
    stations_px = {
        "S1_BL": (503.7, 411.1),
        "S2_BR": (648.6, 438.1),
        "S3_FR": (560.9, 555.8),
        "S4_FL": (400.8, 508.2),
    }

    # Lids on S1..S4 with pedestal parallax + wobble (including S3_FR shifted > 28 px vertically)
    off_x, off_y = 20.58, -30.78
    for st_name, (fx, fy) in hdata["station_fixed_xy_mm"].items():
        # Simulate raw_xy shifted by parallax + 8 mm wobble (and 10 mm pedestal parallax)
        approx_raw = (fx - off_x + 8.0, fy - off_y - 10.0)
        sx, sy = stations_px[st_name]
        # Deliberately pass center_px > 28 px away from (sx, sy - 24)
        far_px = (sx + 6.0, sy - 60.0)
        assert classify_lid_station(far_px, approx_raw, stations_px, hdata) == st_name

    # Real floor CENTER samples stay CENTER
    assert classify_lid_station((520.0, 460.0), (169.68, -344.88), stations_px, hdata) == "CENTER"
    assert classify_lid_station((530.0, 450.0), (180.67, -330.50), stations_px, hdata) == "CENTER"
    # Lid 55 mm adjacent to S2_BR stays CENTER
    adj_raw = (253.12 - off_x - 55.0, -296.49 - off_y)
    assert classify_lid_station((600.0, 420.0), adj_raw, stations_px, hdata) == "CENTER"

    # Pixel fallback when station_fixed_xy_mm is empty
    h_empty = {"station_fixed_xy_mm": {}}
    assert classify_lid_station((561.0, 520.0), (0.0, 0.0), stations_px, h_empty) == "S3_FR"
    assert classify_lid_station((500.0, 470.0), (0.0, 0.0), stations_px, h_empty) == "CENTER"


def test_resolve_pick_z_per_station_and_tilted_floor_plane() -> None:
    hdata = {
        "center_robot_xy": [183.65, -371.15],
        "pick_z_station_mm": 295.5,
        "pick_z_floor_mm": 289.0,
        "station_fixed_xy_mm": {
            "S1_BL": [112.15, -295.41],
            "S2_BR": [253.12, -296.49],
            "S3_FR": [252.64, -447.29],
            "S4_FL": [116.68, -445.40],
        },
        "station_pick_z_mm": {
            "S1_BL": 295.5,
            "S2_BR": 295.5,
            "S3_FR": 298.0,
            "S4_FL": 298.0,
        },
    }

    assert resolve_pick_z("S1_BL", (112.15, -295.41), hdata) == pytest.approx(295.5)
    assert resolve_pick_z("S2_BR", (253.12, -296.49), hdata) == pytest.approx(295.5)
    assert resolve_pick_z("S3_FR", (252.64, -447.29), hdata) == pytest.approx(298.0)
    assert resolve_pick_z("S4_FL", (116.68, -445.40), hdata) == pytest.approx(298.0)

    # CENTER midpoint stays at pick_z_floor_mm (289.0)
    assert resolve_pick_z("CENTER", (183.65, -371.15), hdata) == pytest.approx(289.0, abs=0.05)
    # Near front (S3/S4 side) tilts up ~ +1.25mm
    assert resolve_pick_z("CENTER", (183.65, -446.3), hdata) == pytest.approx(290.25, abs=0.1)
    # Near back (S1/S2 side) tilts down ~ -1.25mm
    assert resolve_pick_z("CENTER", (183.65, -295.9), hdata) == pytest.approx(287.75, abs=0.1)
    # Extreme coordinates clamp within +-6.0mm
    assert resolve_pick_z("CENTER", (183.65, -2000.0), hdata) == pytest.approx(295.0)
    assert resolve_pick_z("CENTER", (183.65, 2000.0), hdata) == pytest.approx(283.0)


def test_classify_housing_pack_type_4cell_vs_6cell() -> None:
    def _make_scene(is_6cell: bool) -> np.ndarray:
        img = np.full((720, 1280, 3), 40, dtype=np.uint8)
        ou, ov = 944, 485
        # 2x2 yellow/blue cells (BGR: yellow ~ (30,210,220), blue ~ (200,110,30))
        cv2.rectangle(img, (ou + 55, ov - 50), (ou + 85, ov - 20), (30, 210, 220), -1)
        cv2.rectangle(img, (ou + 95, ov - 45), (ou + 125, ov - 18), (200, 110, 30), -1)
        cv2.rectangle(img, (ou + 55, ov - 14), (ou + 82, ov + 5), (200, 110, 30), -1)
        cv2.rectangle(img, (ou + 90, ov - 12), (ou + 118, ov + 5), (30, 210, 220), -1)
        if is_6cell:
            # Extra front 3rd row extending downward into ov+2..ov+26
            cv2.rectangle(img, (ou + 52, ov + 4), (ou + 86, ov + 26), (30, 210, 220), -1)
            cv2.rectangle(img, (ou + 90, ov + 4), (ou + 126, ov + 26), (200, 110, 30), -1)
        return img

    r4 = classify_housing_pack_type(_make_scene(False), (944.0, 485.0))
    r6 = classify_housing_pack_type(_make_scene(True), (944.0, 485.0))
    assert r4["pack_type"] == "4cell" and r4["votes"] < 2
    assert r6["pack_type"] == "6cell" and r6["votes"] >= 2


def test_r2_profile_routes_and_ui() -> None:
    import station.app as station_app

    paths = {getattr(r, "path", "") for r in station_app.app.routes}
    for ep in (
        "/api/r2/profile",
        "/api/r2/profile/6cell/capture_housing",
        "/api/r2/profile/6cell/capture_lid",
    ):
        assert ep in paths
    html = (station_app.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for token in ("setR2ProfileMode", "captureR2SixCellHousing", "captureR2SixCellLid", "r2ProfBadge", "r2ZRelLbl"):
        assert token in html


def test_classify_lid_pack_type_and_select_matching_lids() -> None:
    # Build synthetic 1px=1mm robot-XY top-down scenes (robot +Y is image -Y).
    # H maps image (u, v) -> robot (u, -v).
    H = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)

    def _make_lid_scene(w: int, h: int, bearing_deg: float, cx: float = 200.0, cy: float = 200.0) -> np.ndarray:
        img = np.full((400, 400, 3), (35, 35, 165), dtype=np.uint8)  # dark red box background
        # Create white lid rectangle aligned vertically (length h along bearing axis, width w across)
        lid_mask = np.zeros((400, 400), dtype=np.uint8)
        cv2.rectangle(lid_mask, (int(round(cx - w / 2)), int(round(cy - h / 2))), (int(round(cx + w / 2)), int(round(cy + h / 2))), 255, -1)
        # Rotate by -bearing_deg so classify_lid_pack_type rotating by +bearing_deg restores vertical alignment
        rot = cv2.getRotationMatrix2D((cx, cy), -float(bearing_deg), 1.0)
        lid_rot = cv2.warpAffine(lid_mask, rot, (400, 400), flags=cv2.INTER_NEAREST)
        img[lid_rot > 0] = (232, 232, 232)
        return img

    for b in (0.0, 35.0, -70.0, 90.0, -175.0):
        r4 = classify_lid_pack_type(_make_lid_scene(66, 66, b), H, (200.0, -200.0), b)
        r6 = classify_lid_pack_type(_make_lid_scene(66, 98, b), H, (200.0, -200.0), b)
        assert r4["lid_type"] == "4cell", (b, r4)
        assert r6["lid_type"] == "6cell", (b, r6)

    # Singular/degenerate H falls back safely to 4cell
    r_bad = classify_lid_pack_type(_make_lid_scene(66, 98, 0.0), np.zeros((3, 3)), (200.0, -200.0), 0.0)
    assert r_bad["lid_type"] == "4cell"

    # Mixed selection filtering
    mixed = [
        {"station": "S1_BL", "lid_type": "4cell"},
        {"station": "S2_BR", "lid_type": "6cell"},
        {"station": "CENTER", "lid_type": "4cell"},
        {"station": "CENTER", "lid_type": "6cell"},
    ]
    assert [d["station"] for d in select_matching_lids(mixed, "4cell")] == ["S1_BL", "CENTER"]
    assert [d["station"] for d in select_matching_lids(mixed, "6cell")] == ["S2_BR", "CENTER"]
    assert select_matching_lids([{"station": "S1_BL", "lid_type": "4cell"}], "6cell") == []


def test_vote_stable_lids_preserves_lid_type() -> None:
    def mk(st: str, x: float, y: float, lt: str, sz: list[float]) -> dict:
        return {
            "station": st,
            "robot_xy": [x, y],
            "bearing_deg": 0.0,
            "target_rz": 177.0,
            "edge": "POSE2",
            "margin": 85.0,
            "center_px": [500.0, 400.0],
            "lid_type": lt,
            "lid_size_mm": sz,
        }

    frames = [
        [mk("CENTER", 180.0, -370.0, "6cell", [72.0, 102.0])],
        [mk("CENTER", 181.0, -371.0, "6cell", [73.0, 101.0])],
        [mk("CENTER", 179.0, -369.0, "4cell", [70.0, 82.0])],
    ]
    voted = vote_stable_lids(frames)
    assert len(voted) == 1
    assert voted[0]["lid_type"] == "6cell"
    assert voted[0]["lid_size_mm"] == [72.0, 101.0]


def test_is_lid_inside_pick_zone() -> None:
    corners = np.array([
        [112.15, -295.41],
        [253.12, -296.49],
        [252.64, -447.29],
        [116.68, -445.40],
    ])
    for st in ("S1_BL", "S2_BR", "S3_FR", "S4_FL"):
        assert is_lid_inside_pick_zone({"station": st, "robot_xy": [0.0, 0.0]}, corners) is True
    assert is_lid_inside_pick_zone({"station": "CENTER", "robot_xy": [185.1, -370.8]}, corners) is True
    assert is_lid_inside_pick_zone({"station": "CENTER", "robot_xy": [31.3, -664.0]}, corners) is False


def test_r2_resume_and_pass_current_routes_and_ui() -> None:
    import station.app as station_app

    paths = {getattr(r, "path", "") for r in station_app.app.routes}
    for ep in ("/api/r2/cycle/resume", "/api/r2/plc/pass_current", "/api/r2/plc/clear_error"):
        assert ep in paths
    html = (station_app.STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for token in ("btnR2Resume", "btnR2Pass", "btnPlcR2Pass", "resumeR2Cycle()", "passR2CurrentPack()", "M141"):
        assert token in html
    tpl6 = Path(__file__).resolve().parent.parent / "configs" / "r2" / "profiles" / "6cell" / "tpl_housing.png"
    assert tpl6.is_file()


def _resume_rig(bits: dict[str, int]):
    import threading
    from collections import deque

    from station.r2_worker import R2Supervisor

    class FakeMC:
        def __init__(self) -> None:
            self.writes: list[tuple[str, int]] = []

        def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
            self.writes.append((headdevice, values[0]))

        batchwrite_wordunits = batchwrite_bitunits

    sup = R2Supervisor.__new__(R2Supervisor)
    sup._lock = threading.RLock()
    sup.logs, sup.plc_events, sup.plc_tx = deque(), deque(), {}
    snap = {"M255": 0, "M300": 0, "M424": 0, "D420": 0, **bits}
    sup.plc_state = snap  # the PLC loop shares this object
    return sup, FakeMC(), snap


def test_hmi_resume_clears_error_and_turns_m255_off() -> None:
    sup, mc, snap = _resume_rig({"M255": 1, "M424": 1, "D420": 9})
    sup._plc_handle_resume_locked(mc, snap, first_read=False, running=False)
    assert mc.writes == [("M255", 0), ("M424", 0), ("D420", 0)]
    # A later error stays until the next press.
    snap["M424"] = 1
    mc.writes.clear()
    sup._plc_handle_resume_locked(mc, snap, first_read=False, running=False)
    assert mc.writes == [] and snap["M424"] == 1


@pytest.mark.parametrize("bits,first_read,running", [
    ({"M424": 0}, False, False),             # no error
    ({"M424": 1, "M300": 1}, False, False),  # EMG
    ({"M424": 1}, True, False),              # pressed before the program connected
    ({"M424": 1}, False, True),              # cycle still running
])
def test_hmi_resume_dropped_when_not_valid(bits: dict[str, int], first_read: bool, running: bool) -> None:
    sup, mc, snap = _resume_rig({"M255": 1, **bits})
    sup._plc_handle_resume_locked(mc, snap, first_read=first_read, running=running)
    assert mc.writes == [("M255", 0)]
    assert snap["M424"] == bits["M424"]
