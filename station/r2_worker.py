"""Persistent RealSense D435 + Indy7 R2 Vision & Robot Control Service (HTTP on 127.0.0.1:8511).

Runs with the system Python 3.12 interpreter that has pyrealsense2 and neuromeka installed,
leaving the main V2 .venv dependencies untouched. Strictly targets R2 D435 serial 043322074188
so it never conflicts with the V2 camera (044322072076).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pyrealsense2 as rs
from neuromeka import IndyDCP3
from neuromeka.enums import DigitalState

try:
    import pymcprotocol
except Exception:
    pymcprotocol = None

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from station.r2_logic import (
    ORDER_MAP,
    IncidentRecorder,
    OnnxLidPoseDetector,
    R2CalibLearner,
    R2TuningStore,
    build_lid_return_candidates,
    classify_housing_pack_type,
    classify_lid_pack_type,
    classify_lid_station,
    compute_base_pick_xy,
    decide_plc_error_outcome,
    evaluate_place_recovery_action,
    is_lid_inside_pick_zone,
    locate_held_lid_foreground,
    match_lid_template_robust,
    order_quad_cw,
    resolve_pick_offset,
    resolve_pick_target,
    score_four_sides_ncc,
    select_matching_lids,
    split_and_filter_contours,
    subpixel_peak,
    vote_stable_lids,
    wrap_deg,
)

R2_CFG_DIR = ROOT_DIR / "configs" / "r2"
R2_PROFILE_6CELL_DIR = R2_CFG_DIR / "profiles" / "6cell"
V2_CFG_PATH = ROOT_DIR / "configs" / "config.json"

SERIAL = "043322074188"
PREFERRED_SERIALS = ("043322074188", "042222071659")
EXCLUDED_V2_SERIALS = {"044322072076"}
ROBOT_IP = "192.168.3.6"
PLC_DEFAULT_IP = "192.168.3.130"
PLC_DEFAULT_PORT = 5020
PLC_GATEWAY_DEFAULT_URL = "http://127.0.0.1:8512"
PLACE_SERVO_Z_MM = 330.0


class ProxyMCClient:
    """Drop-in pymcprotocol-compatible client forwarding MC ops to the V2 bridge PLC gateway."""

    def __init__(self, gateway_url: str, timeout: float = 2.5) -> None:
        self.gateway_url = gateway_url.rstrip("/")
        self.timeout = float(timeout)

    def check_health(self, timeout: float = 1.0) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{self.gateway_url}/health",
            headers={"Connection": "close"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if not data.get("connected"):
            raise RuntimeError("브리지 PLC 연결 대기 중")
        return data

    def batch_ops(self, ops: list[dict[str, Any]]) -> list[Any]:
        body = json.dumps({"ops": ops}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.gateway_url}/mc/ops",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Connection": "close",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = f"HTTP {exc.code}"
            try:
                err_body = json.loads(exc.read().decode("utf-8"))
                detail = str(err_body.get("detail") or detail)
            except Exception:
                pass
            raise RuntimeError(detail) from exc
        if not data.get("ok"):
            raise RuntimeError(str(data.get("detail") or "PLC gateway error"))
        return list(data.get("results") or [])

    def batchread_bitunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        res = self.batch_ops([{"op": "read_bits", "head": headdevice, "size": int(readsize)}])
        return [int(v) for v in (res[0] or [])]

    def batchread_wordunits(self, headdevice: str, readsize: int = 1) -> list[int]:
        res = self.batch_ops([{"op": "read_words", "head": headdevice, "size": int(readsize)}])
        return [int(v) for v in (res[0] or [])]

    def batchwrite_bitunits(self, headdevice: str, values: list[int]) -> None:
        self.batch_ops([{"op": "write_bits", "head": headdevice, "values": [int(v) for v in values]}])

    def batchwrite_wordunits(self, headdevice: str, values: list[int]) -> None:
        self.batch_ops([{"op": "write_words", "head": headdevice, "values": [int(v) for v in values]}])

    def close(self) -> None:
        return

DO_CLOSE = 1
DO_OPEN = 0

PICK_Z_MM = 289.0
SEAT_Z_MM = 272.96
LID_H_MM = 24.8
Z_SAFE = 380.0
ACC_RATIO = 30

DU_DZ = 0.320
DV_DZ = -1.010
J_INV_PLACE = np.array([[0.700, 0.091], [0.216, -1.439]], dtype=np.float64)
HOUSING_TPL_TO_4MAG = (85.05, -17.73)

OP_STATE_NAMES = {
    0: "SYSTEM_OFF",
    1: "SYSTEM_ON",
    2: "VIOLATE",
    3: "RECOVER_HARD",
    4: "RECOVER_SOFT",
    5: "IDLE",
    6: "MOVING",
    7: "TEACHING",
    8: "COLLISION",
    9: "STOP_AND_OFF",
    10: "COMPLIANCE",
    11: "BRAKE_CONTROL",
    12: "SYSTEM_RESET",
    13: "SYSTEM_SWITCH",
    14: "VIOLATE_HARD",
    15: "MANUAL_RECOVER",
    16: "TELE_OP",
}

STAGES = [
    (0, "IDLE", "대기 (HOME)"),
    (1, "CAM_SCAN", "비전 인식 (4스테이션 + 중앙)"),
    (2, "PICK_MOVE", "픽업 이동 · 파지"),
    (3, "TRANSIT_PLACE", "컨베이어 상단 이동 (Z380→Z330)"),
    (4, "PLACE_SERVO", "실시간 XY 서보 보정 (6축 고정)"),
    (5, "SEAT_PRESS", "스프링 저속 안착 (그리퍼 개방 Z)"),
    (6, "RELEASE_HOME", "그리퍼 개방 · HOME 복귀"),
]


class R2Assets:
    """Loads calibrated homography, PLACE target pose, self-tuning store, and vision detectors."""

    def __init__(self) -> None:
        self.hdata = json.loads((R2_CFG_DIR / "r2_homography_rs.json").read_text(encoding="utf-8"))
        self.place_data = json.loads((R2_CFG_DIR / "r2_place_pose.json").read_text(encoding="utf-8"))
        self.tpl_housing = cv2.imread(str(R2_CFG_DIR / "tpl_housing_4mag.png"), cv2.IMREAD_GRAYSCALE)
        self.tpl_lid = cv2.imread(str(R2_CFG_DIR / "tpl_lid_4hole.png"), cv2.IMREAD_GRAYSCALE)
        self.tpl_lid_top: np.ndarray | None = None
        self.reload_top_template()
        self.ref_bg = cv2.imread(str(R2_CFG_DIR / "rs_color.jpg"), cv2.IMREAD_GRAYSCALE)
        self.place_p = list(self.place_data["p"])
        self.place_q = list(self.place_data["q"])
        pxy = self.place_data.get("place_xy")
        self.place_xy = [float(pxy[0]), float(pxy[1])] if (isinstance(pxy, list) and len(pxy) >= 2) else [547.32, -213.64]
        self.seat_z_mm = float(self.place_data.get("seat_z_mm", SEAT_Z_MM))
        self.release_z_mm = float(self.place_data.get("release_z_mm", self.seat_z_mm))
        ht = self.place_data.get("housing_tpl_to_4mag")
        self.housing_tpl_to_4mag = (float(ht[0]), float(ht[1])) if (isinstance(ht, list) and len(ht) >= 2) else HOUSING_TPL_TO_4MAG
        ji = self.place_data.get("j_inv_place")
        if isinstance(ji, list) and len(ji) == 2 and all(isinstance(r, list) and len(r) == 2 for r in ji):
            self.j_inv_place = np.array(ji, dtype=np.float64)
        else:
            self.j_inv_place = J_INV_PLACE.copy()
        self.place_rx, self.place_ry, self.place_rz = self.place_p[3], self.place_p[4], self.place_p[5]

        self.calib = R2CalibLearner(R2_CFG_DIR)
        if self.calib.data.get("pick_z_station_mm") is not None:
            self.hdata["pick_z_station_mm"] = float(self.calib.data["pick_z_station_mm"])
        if self.calib.data.get("pick_z_floor_mm") is not None:
            self.hdata["pick_z_floor_mm"] = float(self.calib.data["pick_z_floor_mm"])
        cal_st_z = self.calib.data.get("station_pick_z_mm") or {}
        if cal_st_z:
            dst_st_z = self.hdata.setdefault("station_pick_z_mm", {})
            for k, v in cal_st_z.items():
                if v is not None:
                    dst_st_z[str(k)] = round(float(v), 2)

        self.tuning = R2TuningStore(R2_CFG_DIR, self.place_xy, DU_DZ, DV_DZ)
        self.tuning.sync_place_base(
            f"{self.place_xy[0]:.2f},{self.place_xy[1]:.2f}|{self.housing_tpl_to_4mag[0]:.2f},{self.housing_tpl_to_4mag[1]:.2f}"
        )
        self.onnx_det = OnnxLidPoseDetector(R2_CFG_DIR / "lid_pose.onnx")
        self.p6: dict[str, Any] = {}
        self._load_6cell_profile(create_stores=False)

        self._sift = cv2.SIFT_create(1200)
        self._sift_mask = None
        self._ref_kp = None
        self._ref_des = None
        if self.ref_bg is not None:
            m = np.zeros(self.ref_bg.shape[:2], np.uint8)
            m[120:420, 500:950] = 255
            self._sift_mask = m
            self._ref_kp, self._ref_des = self._sift.detectAndCompute(self.ref_bg, m)

    def reload_top_template(self) -> bool:
        p = R2_CFG_DIR / "tpl_lid_top_ref.png"
        if p.is_file():
            img = cv2.imdecode(np.fromfile(str(p), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            self.tpl_lid_top = img
            return img is not None
        self.tpl_lid_top = None
        return False

    def drifted_homography(self, img_gray: np.ndarray) -> tuple[np.ndarray, int]:
        H_base = np.array(self.hdata["H_px_to_robot_xy"], dtype=np.float64)
        if self._ref_des is None or self._sift_mask is None:
            return H_base, 0
        kp2, des2 = self._sift.detectAndCompute(img_gray, self._sift_mask)
        if des2 is None or len(kp2) < 20:
            return H_base, 0
        matches = [
            x for x, y in cv2.BFMatcher().knnMatch(self._ref_des, des2, k=2)
            if x.distance < 0.72 * y.distance
        ]
        if len(matches) < 25:
            return H_base, 0
        pts1 = np.float32([self._ref_kp[x.queryIdx].pt for x in matches]).reshape(-1, 1, 2)
        pts2 = np.float32([kp2[x.trainIdx].pt for x in matches]).reshape(-1, 1, 2)
        Hc, mask = cv2.findHomography(pts1, pts2, cv2.RANSAC, 2.5)
        if Hc is None or mask is None:
            return H_base, 0
        inliers = int(mask.sum())
        if inliers < 25:
            return H_base, inliers
        return H_base @ np.linalg.inv(Hc), inliers

    def detect_pick_lids(
        self,
        img_bgr: np.ndarray,
        H: np.ndarray,
        depth_mm: np.ndarray | None = None,
    ) -> tuple[np.ndarray, dict[str, tuple[float, float]], list[dict[str, Any]]]:
        H_inv = np.linalg.inv(H)
        tuning_snap = self.tuning.snapshot()

        fixed_map = self.hdata.get("station_fixed_xy_mm") or {}
        def_corners = {
            "S1_BL": [112.15, -295.41],
            "S2_BR": [253.12, -296.49],
            "S3_FR": [252.64, -447.29],
            "S4_FL": [116.68, -445.40],
        }
        rb_corners = np.array(
            [
                fixed_map[k][:2] if (k in fixed_map and isinstance(fixed_map[k], (list, tuple)) and len(fixed_map[k]) >= 2) else def_corners[k]
                for k in ("S1_BL", "S2_BR", "S3_FR", "S4_FL")
            ],
            dtype=np.float32,
        )
        rb_roi = np.array(
            [[112.15 - 42.0, -295.41 + 32.0], [253.12 + 42.0, -296.49 + 32.0],
             [252.64 + 38.0, -447.29 - 18.0], [116.68 - 38.0, -445.40 - 18.0]],
            dtype=np.float32,
        )
        roi_px = cv2.perspectiveTransform(rb_roi.reshape(-1, 1, 2), H_inv).reshape(4, 2)
        roi_mask = np.zeros(img_bgr.shape[:2], dtype=np.uint8)
        cv2.fillPoly(roi_mask, [roi_px.astype(np.int32)], 255)
        st_px = cv2.perspectiveTransform(rb_corners.reshape(-1, 1, 2), H_inv).reshape(4, 2)
        stations = {
            "S1_BL": (float(st_px[0, 0]), float(st_px[0, 1])),
            "S2_BR": (float(st_px[1, 0]), float(st_px[1, 1])),
            "S3_FR": (float(st_px[2, 0]), float(st_px[2, 1])),
            "S4_FL": (float(st_px[3, 0]), float(st_px[3, 1])),
        }

        def _annotate_lid_types(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            for d in items:
                raw_xy = d.get("raw_robot_xy") or d.get("robot_xy") or (0.0, 0.0)
                bearing_deg = float(d.get("bearing_deg", 0.0))
                info = classify_lid_pack_type(img_bgr, H, raw_xy, bearing_deg)
                d["lid_type"] = info["lid_type"]
                d["lid_size_mm"] = [info["sx_mm"], info["sy_mm"]]
                d["lid_yx_ratio"] = info["yx_ratio"]
                if info["lid_type"] == "6cell" and info.get("center_shift_valid"):
                    dx_rb, dy_rb = info["center_shift_robot_mm"]
                    if math.hypot(dx_rb, dy_rb) >= 0.5:
                        new_rx = float(raw_xy[0]) + dx_rb
                        new_ry = float(raw_xy[1]) + dy_rb
                        sin_a = math.sin(math.radians(bearing_deg))
                        cos_a = math.cos(math.radians(bearing_deg))
                        pts_rb = np.array(
                            [[[new_rx, new_ry]], [[new_rx + 26.0 * sin_a, new_ry + 26.0 * cos_a]]],
                            dtype=np.float32,
                        )
                        px = cv2.perspectiveTransform(pts_rb, H_inv).reshape(2, 2)
                        new_cx, new_cy = float(px[0][0]), float(px[0][1])
                        new_ex, new_ey = float(px[1][0]), float(px[1][1])
                        old_c = d.get("center_px") or [new_cx, new_cy]
                        shift_u = new_cx - float(old_c[0])
                        shift_v = new_cy - float(old_c[1])
                        d["center_px"] = [round(new_cx, 1), round(new_cy, 1)]
                        d["edge_mid"] = np.array([new_ex, new_ey], dtype=np.float32)
                        if isinstance(d.get("box"), np.ndarray):
                            d["box"] = d["box"] + np.array([shift_u, shift_v], dtype=np.float32)
                        d["raw_robot_xy"] = [round(new_rx, 2), round(new_ry, 2)]
                        target_rz_raw = wrap_deg(self.place_rz - bearing_deg)
                        best_st = classify_lid_station((new_cx, new_cy), (new_rx, new_ry), stations, self.hdata)
                        base_x, base_y = compute_base_pick_xy(best_st, (new_rx, new_ry), self.hdata, tuning_snap)
                        pick_x, pick_y, pick_z, eff_rz = resolve_pick_target(
                            best_st,
                            (new_rx, new_ry),
                            target_rz_raw,
                            self.place_rz,
                            self.hdata,
                            tuning_snap,
                            pick_residual_fn=self.calib.predict_pick_residual,
                        )
                        d["station"] = best_st
                        d["base_robot_xy"] = [base_x, base_y]
                        d["robot_xy"] = [pick_x, pick_y]
                        d["pick_z_mm"] = pick_z
                        d["target_rz"] = eff_rz
                        d["center_shift_mm"] = [dx_rb, dy_rb]
            return items

        if self.onnx_det.available:
            onnx_dets = self.onnx_det.detect(
                img_bgr,
                H,
                stations,
                self.place_rz,
                self.hdata,
                tuning_snap,
                pick_residual_fn=self.calib.predict_pick_residual,
            )
            onnx_dets = [d for d in onnx_dets if is_lid_inside_pick_zone(d, rb_corners, margin_mm=55.0)]
            if onnx_dets:
                return roi_mask, stations, _annotate_lid_types(onnx_dets)

        hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        white_mask = cv2.inRange(hsv, (0, 0, 105), (180, 115, 255))
        cand_mask = cv2.bitwise_and(roi_mask, white_mask)

        if depth_mm is not None and depth_mm.shape[:2] == img_bgr.shape[:2]:
            roi_d = depth_mm[(roi_mask > 0) & (depth_mm > 150.0) & (depth_mm < 1500.0)]
            if roi_d.size >= 400:
                bg_mm = float(self.hdata.get("depth_bg_mm") or np.percentile(roi_d, 75))
                h_rng = self.hdata.get("depth_height_mm_range", [12.0, 42.0])
                elev = bg_mm - depth_mm
                depth_elev = ((depth_mm > 150.0) & (elev >= float(h_rng[0])) & (elev <= float(h_rng[1]))).astype(np.uint8) * 255
                kd = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
                depth_elev = cv2.dilate(depth_elev, kd, iterations=1)
                inter = cv2.bitwise_and(cand_mask, depth_elev)
                if cv2.countNonZero(inter) >= 900:
                    cand_mask = inter

        k = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        cand_mask = cv2.morphologyEx(cand_mask, cv2.MORPH_OPEN, k)
        cand_mask = cv2.morphologyEx(cand_mask, cv2.MORPH_CLOSE, k)

        b_ch = img_bgr[:, :, 0]
        k3 = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        k5_ell = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        strict_top_mask = cv2.inRange(hsv, (0, 0, 158), (180, 30, 255))
        size_rng = self.hdata.get("lid_size_mm_range", [42.0, 108.0])
        min_mm, max_mm = float(size_rng[0]), float(size_rng[1])
        detections: list[dict[str, Any]] = []

        def _extract_top_contours(region_mask: np.ndarray, single_slot: bool = False) -> list[np.ndarray]:
            if single_slot:
                m_strict = cv2.bitwise_and(region_mask, strict_top_mask)
                m_strict = cv2.morphologyEx(m_strict, cv2.MORPH_OPEN, k5_ell)
                m_strict = cv2.morphologyEx(m_strict, cv2.MORPH_CLOSE, k5_ell)
                s_cnts, _ = cv2.findContours(m_strict, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                valid_s = [c for c in s_cnts if cv2.contourArea(c) >= 900]
                if valid_s:
                    return [max(valid_s, key=cv2.contourArea)]

            cnts, _ = cv2.findContours(region_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            tops: list[np.ndarray] = []
            for cnt in cnts:
                area = cv2.contourArea(cnt)
                if area < 1200 or area > 55000:
                    continue
                blob_mask = np.zeros(img_bgr.shape[:2], dtype=np.uint8)
                cv2.drawContours(blob_mask, [cnt], -1, 255, thickness=-1)
                blob_vals = gray[blob_mask > 0]
                if blob_vals.size == 0:
                    continue
                if single_slot:
                    top_thresh = max(132.0, min(168.0, float(np.percentile(blob_vals, 42))))
                    b_thresh = max(132.0, min(168.0, float(np.percentile(b_ch[blob_mask > 0], 45))))
                    top_mask = ((blob_mask > 0) & (gray >= top_thresh) & (b_ch >= b_thresh)).astype(np.uint8) * 255
                    top_mask = cv2.morphologyEx(top_mask, cv2.MORPH_OPEN, k3)
                    top_mask = cv2.morphologyEx(top_mask, cv2.MORPH_CLOSE, k3)
                    t_cnts, _ = cv2.findContours(top_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    valid_tc = [c for c in t_cnts if cv2.contourArea(c) >= 950]
                    if valid_tc:
                        tops.append(max(valid_tc, key=cv2.contourArea))
                else:
                    top_thresh = max(120.0, min(145.0, float(np.percentile(blob_vals, 30))))
                    b_thresh = max(120.0, min(145.0, float(np.percentile(b_ch[blob_mask > 0], 35))))
                    top_mask = ((blob_mask > 0) & (gray >= top_thresh) & (b_ch >= b_thresh)).astype(np.uint8) * 255
                    top_mask = cv2.morphologyEx(top_mask, cv2.MORPH_CLOSE, k3)
                    top_mask = cv2.morphologyEx(top_mask, cv2.MORPH_OPEN, k3)
                    tops.extend(split_and_filter_contours(top_mask, H, min_area_px=950, min_mm=min_mm, max_mm=max_mm))
            return tops

        def _build_det(top_cnt: np.ndarray, forced_station: str | None = None) -> dict[str, Any] | None:
            pts_rb = cv2.perspectiveTransform(top_cnt.reshape(-1, 1, 2).astype(np.float32), H).reshape(-1, 2)
            rect_rb = cv2.minAreaRect(pts_rb.astype(np.float32))
            rw_mm, rh_mm = float(rect_rb[1][0]), float(rect_rb[1][1])
            max_ratio = 2.25 if forced_station is not None else 1.85
            max_span = 145.0 if forced_station is not None else max_mm
            if min(rw_mm, rh_mm) < 1.0 or max(rw_mm, rh_mm) > max_span or max(rw_mm, rh_mm) / min(rw_mm, rh_mm) > max_ratio:
                return None
            box_rb = cv2.boxPoints(rect_rb)
            box = order_quad_cw(cv2.perspectiveTransform(box_rb.reshape(-1, 1, 2), H_inv).reshape(4, 2))
            dst = np.array([[0, 0], [119, 0], [119, 119], [0, 119]], dtype=np.float32)
            flat = cv2.warpPerspective(img_bgr, cv2.getPerspectiveTransform(box, dst), (120, 120))
            side, scores = score_four_sides_ncc(flat, self.tpl_lid_top)

            edge_idx = {"TOP": (0, 1), "RIGHT": (1, 2), "BOTTOM": (2, 3), "LEFT": (3, 0)}[side]
            edge_mid = 0.5 * (box[edge_idx[0]] + box[edge_idx[1]])
            center = box.mean(axis=0)
            pts = np.array([[[center[0], center[1]]], [[edge_mid[0], edge_mid[1]]]], dtype=np.float32)
            rb = cv2.perspectiveTransform(pts, H).reshape(2, 2)
            vec = rb[1] - rb[0]
            bearing = math.degrees(math.atan2(float(vec[0]), float(vec[1])))
            target_rz = wrap_deg(self.place_rz - bearing)

            vals = sorted(scores.values(), reverse=True)
            margin = round(vals[0] - vals[1], 2)

            raw_x, raw_y = float(rb[0][0]), float(rb[0][1])
            if forced_station is not None:
                best_st = forced_station
            else:
                best_st = classify_lid_station((float(center[0]), float(center[1])), (raw_x, raw_y), stations, self.hdata)

            base_x, base_y = compute_base_pick_xy(best_st, (raw_x, raw_y), self.hdata, tuning_snap)
            pick_x, pick_y, pick_z, eff_rz = resolve_pick_target(
                best_st,
                (raw_x, raw_y),
                target_rz,
                self.place_rz,
                self.hdata,
                tuning_snap,
                pick_residual_fn=self.calib.predict_pick_residual,
            )
            return {
                "station": best_st,
                "center_px": [round(float(center[0]), 1), round(float(center[1]), 1)],
                "raw_robot_xy": [round(raw_x, 2), round(raw_y, 2)],
                "base_robot_xy": [base_x, base_y],
                "robot_xy": [pick_x, pick_y],
                "pick_z_mm": pick_z,
                "bearing_deg": round(bearing, 2),
                "target_rz": eff_rz,
                "edge": side,
                "margin": margin,
                "box": box,
                "edge_mid": edge_mid,
                "raw_flat": cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY),
            }

        # 1) Inspect each black station slot independently so adjacent lids cannot merge
        all_st_mask = np.zeros(img_bgr.shape[:2], dtype=np.uint8)
        for st_name, (sx, sy) in stations.items():
            st_mask = np.zeros(img_bgr.shape[:2], dtype=np.uint8)
            cv2.circle(st_mask, (int(round(sx + 4.0)), int(round(sy - 20.0))), 44, 255, -1)
            all_st_mask = cv2.bitwise_or(all_st_mask, st_mask)
            st_cand = cv2.bitwise_and(cand_mask, st_mask)
            st_dets: list[dict[str, Any]] = []
            for tc in _extract_top_contours(st_cand, single_slot=True):
                d = _build_det(tc, forced_station=st_name)
                if d is not None:
                    st_dets.append(d)
            if st_dets:
                st_dets.sort(key=lambda x: math.hypot(x["center_px"][0] - sx, x["center_px"][1] - (sy - 24.0)))
                detections.append(st_dets[0])

        # 2) Inspect free white-plate region excluding the 4 station slots
        free_mask = cv2.bitwise_and(cand_mask, cv2.bitwise_not(all_st_mask))
        for tc in _extract_top_contours(free_mask):
            d = _build_det(tc, forced_station=None)
            if d is None:
                continue
            rx, ry = d["robot_xy"]
            if any(math.hypot(rx - ex["robot_xy"][0], ry - ex["robot_xy"][1]) < 24.0 for ex in detections):
                continue
            detections.append(d)

        detections.sort(key=lambda d: (ORDER_MAP.get(d["station"], 9), -d["margin"]))
        return roi_mask, stations, _annotate_lid_types(detections)

    def _load_6cell_profile(self, create_stores: bool = False) -> None:
        pdir = R2_PROFILE_6CELL_DIR
        pose_path = pdir / "r2_place_pose.json"
        h_tpl_path = pdir / "tpl_housing.png"
        l_tpl_path = pdir / "tpl_lid.png"
        ready = pose_path.is_file()
        tpl_h = cv2.imdecode(np.fromfile(str(h_tpl_path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE) if h_tpl_path.is_file() else None
        tpl_l = cv2.imdecode(np.fromfile(str(l_tpl_path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE) if l_tpl_path.is_file() else None
        pdata: dict[str, Any] = {}
        if ready:
            try:
                pdata = json.loads(pose_path.read_text(encoding="utf-8"))
            except Exception:
                pdata = {}
                ready = False
        pxy = pdata.get("place_xy")
        place_xy = [float(pxy[0]), float(pxy[1])] if (isinstance(pxy, list) and len(pxy) >= 2) else list(self.place_xy)
        seat_z = float(pdata.get("seat_z_mm", self.seat_z_mm))
        rel_z = float(pdata.get("release_z_mm", self.release_z_mm))
        ht = pdata.get("housing_tpl_to_4mag")
        ht_off = (float(ht[0]), float(ht[1])) if (isinstance(ht, list) and len(ht) >= 2) else tuple(self.housing_tpl_to_4mag)
        ji = pdata.get("j_inv_place")
        if isinstance(ji, list) and len(ji) == 2 and all(isinstance(r, list) and len(r) == 2 for r in ji):
            j_inv = np.array(ji, dtype=np.float64)
        else:
            j_inv = self.j_inv_place.copy()
        sr = pdata.get("search_roi")
        if isinstance(sr, list) and len(sr) == 4:
            search_roi = (int(sr[0]), int(sr[1]), int(sr[2]), int(sr[3]))
        elif tpl_h is not None and self.tpl_housing is not None and tpl_h.shape == self.tpl_housing.shape:
            search_roi = (910, 460, 1120, 600)
        elif tpl_h is not None:
            search_roi = (900, 390, 1150, 620)
        else:
            search_roi = (910, 460, 1120, 600)
        tuning = None
        calib = None
        if create_stores or pdir.is_dir():
            pdir.mkdir(parents=True, exist_ok=True)
            tuning = R2TuningStore(pdir, place_xy, DU_DZ, DV_DZ)
            tuning.sync_place_base(f"{place_xy[0]:.2f},{place_xy[1]:.2f}|{ht_off[0]:.2f},{ht_off[1]:.2f}")
            calib = R2CalibLearner(pdir)
        self.p6 = {
            "ready": ready,
            "has_housing_tpl": tpl_h is not None,
            "has_lid_tpl": tpl_l is not None,
            "tpl_housing": tpl_h,
            "tpl_lid": tpl_l,
            "place_data": pdata,
            "place_xy": place_xy,
            "seat_z_mm": seat_z,
            "release_z_mm": rel_z,
            "housing_tpl_to_4mag": ht_off,
            "j_inv_place": j_inv,
            "search_roi": search_roi,
            "tuning": tuning,
            "calib": calib,
            "cfg_dir": pdir,
        }

    def p6_ready(self) -> bool:
        return bool(self.p6.get("ready"))

    def get_place_bundle(self, profile: str = "4cell") -> dict[str, Any]:
        if profile != "6cell":
            return {
                "profile": "4cell",
                "search_roi": (910, 460, 1120, 600),
                "tpl_housing": self.tpl_housing,
                "tpl_lid": self.tpl_lid,
                "housing_tpl_to_4mag": self.housing_tpl_to_4mag,
                "place_xy": self.place_xy,
                "seat_z_mm": self.seat_z_mm,
                "release_z_mm": self.release_z_mm,
                "j_inv_place": self.j_inv_place,
                "tuning": self.tuning,
                "calib": self.calib,
                "place_data": self.place_data,
                "cfg_dir": R2_CFG_DIR,
            }
        if self.p6.get("tuning") is None or self.p6.get("calib") is None:
            self._load_6cell_profile(create_stores=True)
        return {
            "profile": "6cell",
            "search_roi": self.p6["search_roi"],
            "tpl_housing": self.p6["tpl_housing"] if self.p6["tpl_housing"] is not None else self.tpl_housing,
            "tpl_lid": self.p6["tpl_lid"] if self.p6["tpl_lid"] is not None else self.tpl_lid,
            "housing_tpl_to_4mag": self.p6["housing_tpl_to_4mag"],
            "place_xy": self.p6["place_xy"],
            "seat_z_mm": self.p6["seat_z_mm"],
            "release_z_mm": self.p6["release_z_mm"],
            "j_inv_place": self.p6["j_inv_place"],
            "tuning": self.p6["tuning"],
            "calib": self.p6["calib"],
            "place_data": self.p6["place_data"],
            "cfg_dir": R2_PROFILE_6CELL_DIR,
        }

    def detect_pack_type(self, img_bgr: np.ndarray) -> dict[str, Any]:
        """Detect whether the conveyor housing is 4cell or 6cell using dual 4cell/6cell anchors."""
        if self.tpl_housing is None:
            return {"ok": False, "pack_type": "4cell", "votes": 0}
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
        sx0, sy0 = 910, 460
        roi = gray[sy0:600, sx0:1120]
        rh = cv2.matchTemplate(roi, self.tpl_housing, cv2.TM_CCOEFF_NORMED)
        _, ch, _, mlh = cv2.minMaxLoc(rh)
        best_ch, best_ml, best_rh = float(ch), mlh, rh
        tpl6_h = self.p6.get("tpl_housing")
        if tpl6_h is not None and tpl6_h.shape == self.tpl_housing.shape:
            rh6 = cv2.matchTemplate(roi, tpl6_h, cv2.TM_CCOEFF_NORMED)
            _, ch6, _, mlh6 = cv2.minMaxLoc(rh6)
            if float(ch6) > best_ch:
                best_ch, best_ml, best_rh = float(ch6), mlh6, rh6
        if best_ch < 0.48:
            return {"ok": False, "pack_type": "4cell", "votes": 0, "housing_corr": round(best_ch, 3)}
        hm_x, hm_y = subpixel_peak(best_rh, best_ml[0], best_ml[1])
        ou, ov = sx0 + hm_x, sy0 + hm_y
        if img_bgr.ndim == 2:
            return {"ok": True, "pack_type": "4cell", "votes": 0, "housing_corr": round(best_ch, 3)}
        res = classify_housing_pack_type(img_bgr, (ou, ov))
        return {"ok": True, **res, "housing_corr": round(best_ch, 3)}

    def measure_place_xy(
        self,
        img_gray: np.ndarray,
        curr_z_mm: float,
        wide: bool = False,
        profile: str = "4cell",
        img_bgr: np.ndarray | None = None,
        bg_gray: np.ndarray | None = None,
    ) -> dict[str, Any]:
        """Pure-XY magnet-to-hole alignment measurement (6th axis locked at PLACE)."""
        b = self.get_place_bundle(profile)
        tpl_h = b["tpl_housing"]
        tpl_l = b["tpl_lid"]
        if tpl_h is None or tpl_l is None:
            return {"ok": False, "reason": "Templates missing", "profile": b["profile"]}

        sx0, sy0, sx1, sy1 = b["search_roi"]
        if sy1 - sy0 <= tpl_h.shape[0] or sx1 - sx0 <= tpl_h.shape[1]:
            sx0, sy0, sx1, sy1 = 900, 390, 1160, 630
        rh = cv2.matchTemplate(img_gray[sy0:sy1, sx0:sx1], tpl_h, cv2.TM_CCOEFF_NORMED)
        _, ch, _, mlh = cv2.minMaxLoc(rh)
        ch_min = 0.48 if b["profile"] == "6cell" else 0.55
        if ch < ch_min:
            return {"ok": False, "reason": f"Housing not found (corr={ch:.2f})", "housing_corr": round(float(ch), 3), "profile": b["profile"]}
        hm_x, hm_y = subpixel_peak(rh, mlh[0], mlh[1])
        origin_u = sx0 + hm_x
        origin_v = sy0 + hm_y
        hx = origin_u + b["housing_tpl_to_4mag"][0]
        hy = origin_v + b["housing_tpl_to_4mag"][1]

        du_dz, dv_dz = b["tuning"].effective_du_dv()
        dz_total = (float(curr_z_mm) - float(b["seat_z_mm"])) + LID_H_MM
        target_u = hx + du_dz * dz_total
        target_v = hy + dv_dz * dz_total

        x1, x2 = max(920, int(target_u - 130)), min(1270, int(target_u + 130))
        y1, y2 = max(240, int(target_v - 95)), min(620, int(target_v + 105), int(hy - 12))
        if float(curr_z_mm) > 350.0 or x2 - x1 <= tpl_l.shape[1] or y2 - y1 <= tpl_l.shape[0]:
            return {
                "ok": False,
                "reason": "하우징 기준 OK · PLACE 진입 시 XY 서보 추적",
                "housing_corr": round(float(ch), 3),
                "housing_4mag_px": [round(hx, 2), round(hy, 2)],
                "profile": b["profile"],
            }

        h, w = tpl_l.shape
        cl0, cx0, cy0, best_deg = match_lid_template_robust(
            img_gray[y1:y2, x1:x2], tpl_l, angles_deg=(), fast_accept_corr=0.0, min_patch_mean=120.0
        )
        lid_u = x1 + cx0
        lid_v = y1 + cy0

        # Step 1: multi-angle search inside standard ROI first (avoids white gripper/arm above target)
        if cl0 < 0.62 and (wide or float(curr_z_mm) >= 300.0):
            cl_s, cx_s, cy_s, deg_s = match_lid_template_robust(
                img_gray[y1:y2, x1:x2], tpl_l, fast_accept_corr=0.62, min_patch_mean=120.0
            )
            if cl_s > cl0:
                cl0 = cl_s
                lid_u = x1 + cx_s
                lid_v = y1 + cy_s
                best_deg = deg_s

        # Step 2: wide + multi-angle fallback only if standard ROI still misses
        if cl0 < 0.62 and (wide or float(curr_z_mm) >= 300.0):
            wx1, wx2 = max(920, int(target_u - 180)), min(1280, int(target_u + 180))
            wy1, wy2 = max(240, int(target_v - 95)), min(660, int(target_v + 135), int(hy - 12))
            if wx2 - wx1 > w and wy2 - wy1 > h:
                cl_w, cx_w, cy_w, deg_w = match_lid_template_robust(
                    img_gray[wy1:wy2, wx1:wx2], tpl_l, fast_accept_corr=0.62, min_patch_mean=120.0
                )
                if cl_w > cl0:
                    cl0 = cl_w
                    lid_u = wx1 + cx_w
                    lid_v = wy1 + cy_w
                    best_deg = deg_w

        min_lid_corr = 0.56 if (wide or best_deg != 0) else 0.60
        lid_source = "template"

        # Step 3: Tier 2 foreground white-lid fallback for extreme edge grips or occluded holes
        if cl0 < min_lid_corr and (wide or float(curr_z_mm) >= 300.0):
            eff_bg = bg_gray if bg_gray is not None else self.ref_bg
            fx1 = max(720, int(target_u - 220))
            fx2 = min(1275, int(target_u + 220))
            fy1 = max(240, int(target_v - 105))
            fy2 = min(640, int(target_v + 135), int(hy - 10))
            fg = locate_held_lid_foreground(
                img_bgr if img_bgr is not None else img_gray,
                eff_bg,
                (fx1, fy1, fx2, fy2),
            )
            if fg is not None:
                used_fg_tpl = False
                lx1 = max(fx1, int(fg["lid_u"] - 65))
                lx2 = min(fx2, int(fg["lid_u"] + 65))
                ly1 = max(fy1, int(fg["lid_v"] - 55))
                ly2 = min(fy2, int(fg["lid_v"] + 55))
                if (lx2 - lx1) > w and (ly2 - ly1) > h:
                    cl_l, cx_l, cy_l, deg_l = match_lid_template_robust(
                        img_gray[ly1:ly2, lx1:lx2], tpl_l, fast_accept_corr=0.60
                    )
                    if cl_l >= 0.48:
                        cl0 = cl_l
                        lid_u = lx1 + cx_l
                        lid_v = ly1 + cy_l
                        best_deg = deg_l
                        lid_source = "fg_tpl"
                        used_fg_tpl = True
                if not used_fg_tpl:
                    lid_u = float(fg["lid_u"])
                    lid_v = float(fg["lid_v"])
                    cl0 = max(cl0, 0.56)
                    lid_source = "fg_blob"

        if lid_source == "template" and cl0 < min_lid_corr:
            return {
                "ok": False,
                "reason": f"No lid above housing (corr={cl0:.2f})",
                "housing_corr": round(float(ch), 3),
                "lid_corr": round(float(cl0), 3),
                "lid_match_deg": int(best_deg),
                "lid_source": lid_source,
                "housing_4mag_px": [round(hx, 2), round(hy, 2)],
                "target_px": [round(target_u, 2), round(target_v, 2)],
                "profile": b["profile"],
            }

        err_u = target_u - lid_u
        err_v = target_v - lid_v
        dxy = b["j_inv_place"] @ np.array([err_u, err_v], dtype=np.float64)
        return {
            "ok": True,
            "housing_corr": round(float(ch), 3),
            "lid_corr": round(float(cl0), 3),
            "lid_match_deg": int(best_deg),
            "lid_source": lid_source,
            "housing_tpl_origin": [round(origin_u, 2), round(origin_v, 2)],
            "housing_4mag_px": [round(hx, 2), round(hy, 2)],
            "target_px": [round(target_u, 2), round(target_v, 2)],
            "lid_px": [round(lid_u, 2), round(lid_v, 2)],
            "err_px": [round(err_u, 2), round(err_v, 2)],
            "corr_xy_mm": [round(float(dxy[0]), 2), round(float(dxy[1]), 2)],
            "profile": b["profile"],
        }

    def check_lid_visible_at_hover(
        self,
        img_gray: np.ndarray,
        profile: str = "4cell",
        img_bgr: np.ndarray | None = None,
        bg_gray: np.ndarray | None = None,
    ) -> tuple[bool, float]:
        """Check whether a lid is held in the hover zone independent of housing detection."""
        if bg_gray is not None and bg_gray.shape[:2] == img_gray.shape[:2]:
            fg = locate_held_lid_foreground(
                img_bgr if img_bgr is not None else img_gray,
                bg_gray,
                (760, 240, 1270, 520),
            )
            if fg is not None:
                return True, 0.90
        b = self.get_place_bundle(profile)
        tpl_l = b["tpl_lid"]
        if tpl_l is None:
            return True, 0.0
        h, w = tpl_l.shape
        # Exclude x < 940 where static background fixture matches rotated lid templates at ~0.72
        roi = img_gray[240:520, 940:1270]
        if roi.shape[0] <= h or roi.shape[1] <= w:
            return True, 0.0
        cl, _, _, _ = match_lid_template_robust(
            roi, tpl_l, angles_deg=(-6, 6, -12, 12, -18, 18), fast_accept_corr=0.58
        )
        if bg_gray is not None:
            return float(cl) >= 0.62, round(float(cl), 3)
        return float(cl) >= 0.52, round(float(cl), 3)


class R2Supervisor:
    """Thread-safe coordinator owning RealSense 043322074188, Indy7 telemetry, and cycle execution."""

    def __init__(self) -> None:
        self.assets = R2Assets()
        self._lock = threading.RLock()
        self._cmd_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._abort_event = threading.Event()
        self._frame_cond = threading.Condition()

        self.stage_step = 0
        self.stage_id = "IDLE"
        self.stage_label = "대기 (HOME)"
        self.cycle_running = False
        self.last_cycle_s: float | None = None
        self.last_error: str | None = None
        self.logs: deque[dict[str, str]] = deque(maxlen=160)

        self.camera_connected = False
        self.camera_error: str | None = None
        self.camera_fps = 0.0
        self.active_serial = SERIAL
        self.camera_usb = "?"
        self.depth_enabled = False
        self.latest_bgr: np.ndarray | None = None
        self.latest_hud_bgr: np.ndarray | None = None
        self.latest_depth_mm: np.ndarray | None = None
        self.latest_top_flat: np.ndarray | None = None
        self.latest_jpg: bytes | None = None
        self.frame_seq = 0
        self.cached_H = np.array(self.assets.hdata["H_px_to_robot_xy"], dtype=np.float64)
        self.sift_inliers = 0
        self.last_lids: list[dict[str, Any]] = []
        self.last_place_servo: dict[str, Any] = {}
        self._place_bg_gray: np.ndarray | None = None

        self.error_policy = "pass_through"
        self.max_retries = 2
        self.auto_tune = True
        self.last_retry_count = 0
        self.learn_session: dict[str, Any] | None = None
        self.incidents = IncidentRecorder(ROOT_DIR / "logs" / "r2_incidents")
        self.dataset_dir = ROOT_DIR / "data" / "r2_dataset" / "raw"
        self.dataset_dir.mkdir(parents=True, exist_ok=True)

        self.robot_connected = False
        self.robot_error: str | None = None
        self.robot_data: dict[str, Any] = {
            "op_state": -1,
            "op_state_name": "DISCONNECTED",
            "q": [0.0] * 6,
            "p": [0.0] * 6,
            "gripper_closed": None,
        }

        self._cam_reset_req = threading.Event()
        self._plc_lock = threading.Lock()
        self._plc_mc: Any = None
        self.plc_enabled = False
        self.plc_connected = False
        self.plc_ip = PLC_DEFAULT_IP
        self.plc_port = PLC_DEFAULT_PORT
        self.plc_gateway_url = ""
        self.plc_error: str | None = None
        self.plc_cycles = 0
        self.plc_speed = 45
        self.plc_servo_speed = 20
        self.plc_press_speed = 3
        self.plc_state: dict[str, int] = {
            "M101": 0, "M102": 0, "M300": 0,
            "M420": 0, "M421": 0, "M422": 0, "M423": 0, "M424": 0,
            "M505": 0, "M507": 0, "M510": 0, "M518": 0, "M521": 0, "M526": 0,
            "M244": 0, "M245": 0, "M255": 0,
            "D159": 0, "D216": 0, "D250": 0, "D251": 0, "D252": 0, "D253": 0,
            "D420": 0, "D421": 0, "D710": 0,
        }
        self.plc_tx: dict[str, int] = {}
        self.plc_events: deque[dict[str, str]] = deque(maxlen=150)
        self.plc_last_read_at: str | None = None
        self.plc_last_trig_at: str | None = None
        self.pack_profile_mode: str = "auto"
        self.detected_pack_type: str = "4cell"
        self.detected_pack_info: dict[str, Any] = {}
        self._pack_votes: deque[str] = deque(maxlen=3)
        self.active_cycle_profile: str | None = None

        self.log("R2 비전·로봇 관제 워커 초기화 (기본 V2 단독 모드 · PLC 연동 OFF)")
        threading.Thread(target=self._camera_loop, daemon=True).start()
        threading.Thread(target=self._robot_poll_loop, daemon=True).start()
        threading.Thread(target=self._plc_loop, daemon=True).start()

    def resolve_effective_profile(self, detected_type: str | None = None) -> str:
        with self._lock:
            mode = self.pack_profile_mode
            det = detected_type or self.detected_pack_type
        if mode == "4cell":
            return "4cell"
        if mode == "6cell":
            return "6cell"
        if det == "6cell" and self.assets.p6_ready():
            return "6cell"
        return "4cell"

    def resolve_desired_lid_type(self, detected_type: str | None = None) -> str:
        with self._lock:
            mode = self.pack_profile_mode
            det = detected_type or self.detected_pack_type
        if mode == "6cell":
            return "6cell"
        if mode == "4cell":
            return "4cell"
        return "6cell" if det == "6cell" else "4cell"

    def set_pack_profile_mode(self, mode: str) -> dict[str, Any]:
        m = str(mode or "").strip().lower()
        if m not in ("auto", "4cell", "6cell"):
            raise ValueError(f"알 수 없는 프로파일 모드: {mode} (auto/4cell/6cell)")
        with self._lock:
            self.pack_profile_mode = m
            eff = self.resolve_effective_profile()
        self.log(f"[프로파일] 모드 변경 → {m.upper()} (적용={eff.upper()})")
        return {"ok": True, "mode": m, "effective": eff, "six_cell_ready": self.assets.p6_ready()}

    def capture_6cell_housing_template(self) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 템플릿을 캡처할 수 없습니다.")
            curr_z = float(self.robot_data["p"][2]) if self.robot_connected else 522.0
        if curr_z <= 350.0:
            raise RuntimeError("로봇을 컨베이어 위에서 치운 뒤(Z > 350mm / HOME) 캡처해 주세요.")
        img, _ = self.grab_fresh(timeout=2.0)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if self.assets.tpl_housing is None:
            raise RuntimeError("기준 하우징 템플릿(tpl_housing_4mag.png)이 없습니다.")
        sx0, sy0 = 910, 460
        roi = gray[sy0:600, sx0:1120]
        rh = cv2.matchTemplate(roi, self.assets.tpl_housing, cv2.TM_CCOEFF_NORMED)
        _, ch, _, mlh = cv2.minMaxLoc(rh)
        best_ch, best_ml = float(ch), mlh
        tpl6_h = self.assets.p6.get("tpl_housing")
        if tpl6_h is not None and tpl6_h.shape == self.assets.tpl_housing.shape:
            rh6 = cv2.matchTemplate(roi, tpl6_h, cv2.TM_CCOEFF_NORMED)
            _, ch6, _, mlh6 = cv2.minMaxLoc(rh6)
            if float(ch6) > best_ch:
                best_ch, best_ml = float(ch6), mlh6
        if best_ch < 0.45:
            raise RuntimeError(f"컨베이어에서 6셀 하우징을 찾지 못했습니다 (corr={best_ch:.2f})")
        ou = int(round(sx0 + best_ml[0]))
        ov = int(round(sy0 + best_ml[1]))
        th, tw = self.assets.tpl_housing.shape[:2]
        ih, iw = gray.shape[:2]
        if ov < 0 or ou < 0 or ov + th > ih or ou + tw > iw:
            raise RuntimeError("6셀 하우징 크롭 영역이 이미지 범위를 벗어났습니다.")
        crop = gray[ov:ov + th, ou:ou + tw]

        R2_PROFILE_6CELL_DIR.mkdir(parents=True, exist_ok=True)
        out_p = R2_PROFILE_6CELL_DIR / "tpl_housing.png"
        ok, buf = cv2.imencode(".png", crop)
        if not ok:
            raise RuntimeError("PNG 인코딩 실패")
        out_p.write_bytes(buf.tobytes())

        pose_p = R2_PROFILE_6CELL_DIR / "r2_place_pose.json"
        if not pose_p.is_file():
            pdata = {
                "profile": "6cell",
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "housing_tpl_to_4mag": [
                    round(float(self.assets.housing_tpl_to_4mag[0]), 2),
                    round(float(self.assets.housing_tpl_to_4mag[1]), 2),
                ],
                "place_xy": list(self.assets.place_xy),
                "p": list(self.assets.place_p),
                "q": list(self.assets.place_q),
                "seat_z_mm": float(self.assets.seat_z_mm),
                "release_z_mm": float(self.assets.release_z_mm),
                "j_inv_place": self.assets.j_inv_place.tolist(),
                "search_roi": [910, 460, 1120, 600],
                "notes": "Isolated 6-cell PLACE profile. Existing 4-cell files in configs/r2/ remain untouched.",
            }
            pose_p.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            try:
                pdata = json.loads(pose_p.read_text(encoding="utf-8"))
                pdata["timestamp"] = datetime.now().isoformat(timespec="seconds")
                pdata["search_roi"] = [910, 460, 1120, 600]
                pose_p.write_text(json.dumps(pdata, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass

        with self._lock:
            self.assets._load_6cell_profile(create_stores=True)
        self.log(f"[6셀] 하우징 템플릿 캡처 완료 ({crop.shape[1]}x{crop.shape[0]}px, anchor corr={best_ch:.2f})")
        return {"ok": True, "size": [int(crop.shape[1]), int(crop.shape[0])], "housing_corr": round(best_ch, 3), "six_cell_ready": self.assets.p6_ready()}

    def capture_6cell_lid_template(self) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 템플릿을 캡처할 수 없습니다.")
            rp = list(self.robot_data["p"]) if self.robot_connected else [0.0] * 6
        if rp[0] < 450.0 or rp[2] > 350.0:
            raise RuntimeError(f"6셀 뚜껑을 잡은 채 하우징 위(X>=450, Z<=350mm)로 이동한 뒤 캡처해 주세요. (현재 X={rp[0]:.0f}, Z={rp[2]:.0f})")
        img, _ = self.grab_fresh(timeout=2.0)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        ry0, ry1, rx0, rx1 = 220, 540, 860, 1240
        sub_mask = cv2.inRange(hsv[ry0:ry1, rx0:rx1], (0, 0, 155), (180, 45, 255))
        k5 = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        sub_mask = cv2.morphologyEx(sub_mask, cv2.MORPH_OPEN, k5)
        cnts, _ = cv2.findContours(sub_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            raise RuntimeError("하우징 위에서 흰색 6셀 뚜껑을 찾지 못했습니다.")
        c = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(c) < 1200:
            raise RuntimeError("검출된 뚜껑 영역이 너무 작습니다.")
        x, y, w, h = cv2.boundingRect(c)
        cx = rx0 + x + w // 2
        cy = ry0 + y + h // 2
        cw, ch_px = 92, 60
        x0 = max(0, min(gray.shape[1] - cw, cx - cw // 2))
        y0 = max(0, min(gray.shape[0] - ch_px, cy - ch_px // 2))
        crop = gray[y0:y0 + ch_px, x0:x0 + cw]

        R2_PROFILE_6CELL_DIR.mkdir(parents=True, exist_ok=True)
        out_p = R2_PROFILE_6CELL_DIR / "tpl_lid.png"
        ok, buf = cv2.imencode(".png", crop)
        if not ok:
            raise RuntimeError("PNG 인코딩 실패")
        out_p.write_bytes(buf.tobytes())
        with self._lock:
            self.assets._load_6cell_profile(create_stores=True)
        self.log(f"[6셀] 뚜껑 템플릿 캡처 완료 ({cw}x{ch_px}px, center=({cx},{cy}))")
        return {"ok": True, "size": [cw, ch_px], "center_px": [int(cx), int(cy)]}

    def log(self, msg: str, level: str = "INFO") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.logs.append({"ts": ts, "level": level, "msg": msg})

    def _set_stage(self, step: int, stage_id: str, label: str) -> None:
        with self._lock:
            self.stage_step = step
            self.stage_id = stage_id
            self.stage_label = label

    def _v2_usb_port_token(self) -> str:
        try:
            cfg = json.loads(V2_CFG_PATH.read_text(encoding="utf-8"))
            dev_path = str(cfg.get("cameras", {}).get("v2", {}).get("device_path", "")).lower()
            parts = dev_path.split("#")
            if len(parts) >= 3 and "&" in parts[2]:
                segs = parts[2].split("&")
                return segs[1] if len(segs) >= 2 else parts[2]
        except Exception:
            pass
        return "1b78680"

    def _select_r2_device(self) -> tuple[str | None, str, str]:
        """Select non-V2 RealSense device, preferring calibrated serials without touching V2 camera."""
        v2_tok = self._v2_usb_port_token()
        ctx = rs.context()
        candidates: list[tuple[str, str, str]] = []
        for dev in ctx.query_devices():
            try:
                sn = dev.get_info(rs.camera_info.serial_number)
                phys = (
                    dev.get_info(rs.camera_info.physical_port).lower()
                    if dev.supports(rs.camera_info.physical_port)
                    else ""
                )
                usb_t = (
                    dev.get_info(rs.camera_info.usb_type_descriptor)
                    if dev.supports(rs.camera_info.usb_type_descriptor)
                    else "?"
                )
                name = dev.get_info(rs.camera_info.name) if dev.supports(rs.camera_info.name) else "RealSense"
                if "platform camera" in name.lower():
                    continue
                if sn in EXCLUDED_V2_SERIALS or (v2_tok and v2_tok in phys):
                    continue
                candidates.append((sn, usb_t, name))
            except Exception:
                continue
        if not candidates:
            return None, "?", ""
        for pref in PREFERRED_SERIALS:
            for sn, usb_t, name in candidates:
                if sn == pref:
                    return sn, usb_t, name
        return candidates[0]

    def _camera_loop(self) -> None:
        consec_failures = 0
        last_hw_reset = 0.0
        last_no_dev_log = 0.0
        while not self._stop_event.is_set():
            pipe = rs.pipeline()
            started = False
            depth_scale_mm = 1.0
            align = None
            use_depth = False
            sel_serial, sel_usb, _ = self._select_r2_device()
            if not sel_serial:
                with self._lock:
                    self.camera_connected = False
                    self.camera_error = "R2 RealSense 카메라 미연결 (V2 카메라 제외 검색 결과 0대)"
                    self.camera_usb = "?"
                if time.time() - last_no_dev_log > 15.0:
                    last_no_dev_log = time.time()
                    self.log("R2 RealSense 카메라를 찾을 수 없습니다 (USB 케이블/포트 확인)", "WARN")
                time.sleep(2.0)
                continue

            try:
                is_usb2 = str(sel_usb).startswith("2.")
                if is_usb2 and self.assets.onnx_det.available:
                    # On USB 2.1, keep single-stream Color 1280x720@6fps to share bus safely with V2.
                    d_specs: tuple[tuple[int, int] | None, ...] = (None,)
                elif is_usb2:
                    d_specs = ((640, 480), None)
                else:
                    d_specs = ((848, 480), (640, 480), None)

                for d_spec in d_specs:
                    try:
                        cfg = rs.config()
                        cfg.enable_device(sel_serial)
                        cfg.enable_stream(rs.stream.color, 1280, 720, rs.format.bgr8, 6)
                        if d_spec is not None:
                            cfg.enable_stream(rs.stream.depth, d_spec[0], d_spec[1], rs.format.z16, 6)
                        prof = pipe.start(cfg)
                        started = True
                        try:
                            cs = prof.get_device().first_color_sensor()
                            if cs.supports(rs.option.enable_auto_exposure):
                                cs.set_option(rs.option.enable_auto_exposure, 1.0)
                        except Exception:
                            pass
                        if d_spec is not None:
                            ds = prof.get_device().first_depth_sensor()
                            depth_scale_mm = float(ds.get_depth_scale()) * 1000.0
                            align = rs.align(rs.stream.color)
                            use_depth = True
                        break
                    except Exception:
                        if started:
                            try:
                                pipe.stop()
                            except Exception:
                                pass
                            started = False
                        pipe = rs.pipeline()
                        if d_spec is None:
                            raise

                for _ in range(4):
                    pipe.wait_for_frames(5000)
                consec_failures = 0
                with self._lock:
                    self.camera_connected = True
                    self.camera_error = None
                    self.active_serial = sel_serial
                    self.camera_usb = sel_usb
                    self.depth_enabled = use_depth
                mode_lbl = "+ Depth 정렬 " if use_depth else f"(USB {sel_usb} 컬러 전용) "
                self.log(f"RealSense D435 ({sel_serial}) 1280x720@6fps {mode_lbl}스트림 연결 완료")
                t_prev = time.time()
                frame_idx = 0

                while not self._stop_event.is_set() and not self._cam_reset_req.is_set():
                    frames = pipe.wait_for_frames(5000)
                    if use_depth and align is not None:
                        frames = align.process(frames)
                        dframe = frames.get_depth_frame()
                        depth_mm = (np.asanyarray(dframe.get_data()).astype(np.float32) * depth_scale_mm) if dframe else None
                    else:
                        depth_mm = None
                    cframe = frames.get_color_frame()
                    if not cframe:
                        continue
                    img = np.asanyarray(cframe.get_data()).copy()
                    now = time.time()
                    dt = max(1e-3, now - t_prev)
                    t_prev = now
                    frame_idx += 1

                    # Re-estimate static-rail drift once every 18 frames (~3s) so overlay stays locked at 6 fps
                    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    if frame_idx == 1 or frame_idx % 18 == 0:
                        H_new, inl = self.assets.drifted_homography(gray)
                        with self._lock:
                            self.cached_H = H_new
                            self.sift_inliers = inl

                    with self._lock:
                        H_use = self.cached_H.copy()
                        curr_z = float(self.robot_data["p"][2]) if self.robot_connected else 522.0
                        stage_lbl = self.stage_id

                    roi_mask, stations, lids = self.assets.detect_pick_lids(img, H_use, depth_mm=depth_mm)
                    if curr_z > 350.0:
                        if (not self.cycle_running) and float(self.robot_data.get("p", [0])[0]) < 400.0:
                            if self._place_bg_gray is None or frame_idx % 30 == 0:
                                self._place_bg_gray = gray.copy()
                        dp = self.assets.detect_pack_type(img)
                        if dp.get("ok"):
                            with self._lock:
                                self._pack_votes.append(str(dp["pack_type"]))
                                maj = "6cell" if self._pack_votes.count("6cell") >= (len(self._pack_votes) + 1) // 2 and self._pack_votes.count("6cell") > self._pack_votes.count("4cell") else "4cell"
                                self.detected_pack_type = maj
                                self.detected_pack_info = dp
                    eff_prof = self.active_cycle_profile or self.resolve_effective_profile()
                    if (curr_z < 360.0 and self.robot_data.get("p", [0])[0] > 420.0) or stage_lbl in ("PLACE_SERVO", "SEAT_PRESS"):
                        place_eval = self.assets.measure_place_xy(
                            gray, curr_z, wide=True, profile=eff_prof, img_bgr=img, bg_gray=self._place_bg_gray
                        )
                    else:
                        place_eval = self.assets.measure_place_xy(
                            gray, curr_z, wide=False, profile=eff_prof, img_bgr=img, bg_gray=self._place_bg_gray
                        )

                    vis = self._render_hud(img, roi_mask, stations, lids, place_eval, curr_z)
                    ok, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 78])
                    jpg = buf.tobytes() if ok else b""
                    top_flat = lids[0].get("raw_flat") if lids else None

                    clean_lids = [
                        {
                            "station": d["station"],
                            "center_px": d["center_px"],
                            "edge_mid_px": [round(float(d["edge_mid"][0]), 1), round(float(d["edge_mid"][1]), 1)],
                            "bbox_px": [
                                round(float(d["box"][:, 0].min()), 1),
                                round(float(d["box"][:, 1].min()), 1),
                                round(float(d["box"][:, 0].max() - d["box"][:, 0].min()), 1),
                                round(float(d["box"][:, 1].max() - d["box"][:, 1].min()), 1),
                            ],
                            "robot_xy": d["robot_xy"],
                            "pick_z_mm": d.get("pick_z_mm", PICK_Z_MM),
                            "target_rz": d["target_rz"],
                            "edge": d["edge"],
                            "margin": d["margin"],
                            "lid_type": d.get("lid_type", "4cell"),
                            "lid_size_mm": d.get("lid_size_mm", [0.0, 0.0]),
                            "lid_yx_ratio": d.get("lid_yx_ratio", 1.0),
                        }
                        for d in lids
                    ]
                    with self._frame_cond:
                        self.latest_bgr = img
                        self.latest_hud_bgr = vis
                        self.latest_depth_mm = depth_mm
                        if top_flat is not None:
                            self.latest_top_flat = top_flat
                        if jpg:
                            self.latest_jpg = jpg
                        self.frame_seq += 1
                        self.camera_fps = round(1.0 / dt, 1)
                        self.last_lids = clean_lids
                        self.last_place_servo = place_eval
                        self._frame_cond.notify_all()

            except Exception as exc:
                consec_failures += 1
                with self._lock:
                    self.camera_connected = False
                    self.camera_error = str(exc)
                self.log(f"카메라 스트림 복구 시도 ({sel_serial}: {exc})", "WARN")
                want_reset = self._cam_reset_req.is_set()
                self._cam_reset_req.clear()
                now_ts = time.time()
                if (want_reset or (consec_failures >= 3 and "didn't arrive" in str(exc))) and (now_ts - last_hw_reset > 25.0):
                    last_hw_reset = now_ts
                    consec_failures = 0
                    try:
                        ctx = rs.context()
                        for dev in ctx.query_devices():
                            if dev.get_info(rs.camera_info.serial_number) == sel_serial:
                                dev.hardware_reset()
                                break
                        time.sleep(3.5)
                    except Exception:
                        time.sleep(1.5)
                else:
                    time.sleep(1.5)
            finally:
                self._cam_reset_req.clear()
                if started:
                    try:
                        pipe.stop()
                    except Exception:
                        pass

    def _render_hud(
        self,
        img: np.ndarray,
        roi_mask: np.ndarray,
        stations: dict[str, tuple[float, float]],
        lids: list[dict[str, Any]],
        place_eval: dict[str, Any],
        curr_z: float,
    ) -> np.ndarray:
        vis = img.copy()
        roi_cnts, _ = cv2.findContours(roi_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(vis, roi_cnts, -1, (255, 220, 60), 1)
        for sn, (sx, sy) in stations.items():
            cv2.circle(vis, (int(sx), int(sy)), 4, (255, 220, 60), -1)
            cv2.putText(vis, sn.split("_")[0], (int(sx) + 6, int(sy) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 220, 60), 1)

        desired_lid = self.resolve_desired_lid_type()
        first_match_drawn = False
        for dt in lids:
            box = dt["box"].astype(np.int32).reshape(-1, 1, 2)
            lt = str(dt.get("lid_type", "4cell"))
            lt_tag = "6C" if lt == "6cell" else "4C"
            is_match = lt == desired_lid
            if is_match and not first_match_drawn:
                col = (0, 255, 160)
                first_match_drawn = True
            elif is_match:
                col = (80, 200, 255)
            else:
                col = (140, 140, 165)
            cv2.polylines(vis, [box], True, col, 2)
            cx, cy = dt["center_px"]
            emx, emy = int(round(dt["edge_mid"][0])), int(round(dt["edge_mid"][1]))
            cv2.arrowedLine(vis, (int(round(cx)), int(round(cy))), (emx, emy), (0, 120, 255), 3, tipLength=0.35)
            lbl = f"{dt['station']}[{lt_tag}] ({dt['robot_xy'][0]:.0f},{dt['robot_xy'][1]:.0f}) {dt['target_rz']:.0f}deg"
            cv2.putText(vis, lbl, (max(10, int(cx) - 85), max(28, int(cy) - 34)), cv2.FONT_HERSHEY_SIMPLEX, 0.46, col, 2)

        # Draw conveyor housing 4-magnet center + live servo arrow
        h_mag = place_eval.get("housing_4mag_px")
        if h_mag:
            hx, hy = int(round(h_mag[0])), int(round(h_mag[1]))
            cv2.drawMarker(vis, (hx, hy), (0, 255, 0), cv2.MARKER_CROSS, 16, 2)
        with self._lock:
            det_pt = self.detected_pack_type
            p_mode = self.pack_profile_mode
        if place_eval.get("ok"):
            tx, ty = int(round(place_eval["target_px"][0])), int(round(place_eval["target_px"][1]))
            lx, ly = int(round(place_eval["lid_px"][0])), int(round(place_eval["lid_px"][1]))
            dx_mm, dy_mm = place_eval["corr_xy_mm"]
            cv2.circle(vis, (tx, ty), 5, (0, 255, 255), -1)
            cv2.circle(vis, (lx, ly), 5, (0, 120, 255), -1)
            cv2.arrowedLine(vis, (lx, ly), (tx, ty), (0, 255, 255), 2, tipLength=0.4)
            cv2.putText(vis, f"SERVO dXY=({dx_mm:+.1f},{dy_mm:+.1f})mm", (890, 342), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
        elif h_mag:
            eff_p = str(place_eval.get("profile") or self.resolve_effective_profile())
            tag_col = (0, 255, 255) if eff_p == "6cell" else (0, 255, 0)
            if det_pt == "6cell" and p_mode == "auto" and not self.assets.p6_ready():
                cv2.putText(vis, "HOUSING 6CELL (NO CAL->4CELL)", (860, 342), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 200, 255), 2)
            elif p_mode != "auto" and det_pt != eff_p:
                cv2.putText(vis, f"HOUSING {det_pt.upper()} (LOCK:{eff_p.upper()})", (860, 342), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (0, 180, 255), 2)
            elif p_mode != "auto":
                cv2.putText(vis, f"HOUSING {eff_p.upper()} LOCK (Z={curr_z:.0f}mm)", (865, 342), cv2.FONT_HERSHEY_SIMPLEX, 0.5, tag_col, 2)
            else:
                cv2.putText(vis, f"HOUSING {eff_p.upper()} OK (Z={curr_z:.0f}mm)", (875, 342), cv2.FONT_HERSHEY_SIMPLEX, 0.5, tag_col, 2)

        # Compact HUD top bar
        n4 = sum(1 for d in lids if str(d.get("lid_type", "4cell")) == "4cell")
        n6 = len(lids) - n4
        tgt_lbl = f"{desired_lid.upper()}(LOCK)" if p_mode != "auto" else desired_lid.upper()
        cv2.rectangle(vis, (0, 0), (1280, 30), (16, 18, 22), -1)
        st_txt = f"STAGE: {self.stage_id} | LIDS: {len(lids)} (4C:{n4} 6C:{n6}) | TGT:{tgt_lbl} | Z={curr_z:.1f}mm"
        cv2.putText(vis, st_txt, (12, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 236, 244), 1)
        return vis

    def _robot_poll_loop(self) -> None:
        indy: IndyDCP3 | None = None
        while not self._stop_event.is_set():
            try:
                if indy is None:
                    indy = IndyDCP3(ROBOT_IP)
                d = indy.get_robot_data()
                do_sigs = indy.get_do().get("signals", [])
                do0 = next((s["state"] for s in do_sigs if s["address"] == DO_OPEN), None)
                do1 = next((s["state"] for s in do_sigs if s["address"] == DO_CLOSE), None)
                op_num = int(d.get("op_state", -1))
                with self._lock:
                    self.robot_connected = True
                    self.robot_error = None
                    self.robot_data = {
                        "op_state": op_num,
                        "op_state_name": OP_STATE_NAMES.get(op_num, f"STATE_{op_num}"),
                        "q": [round(float(x), 2) for x in d.get("q", [0.0] * 6)],
                        "p": [round(float(x), 2) for x in d.get("p", [0.0] * 6)],
                        "gripper_closed": (int(do1) == 1 and int(do0) == 0) if (do0 is not None and do1 is not None) else None,
                    }
            except Exception as exc:
                indy = None
                with self._lock:
                    self.robot_connected = False
                    self.robot_error = str(exc)
                    self.robot_data["op_state_name"] = "DISCONNECTED"
            time.sleep(0.12)

    def grab_fresh_with_depth(self, timeout: float = 2.0) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
        with self._frame_cond:
            target_seq = self.frame_seq + 1
            deadline = time.time() + timeout
            while self.frame_seq < target_seq:
                rem = deadline - time.time()
                if rem <= 0 or self.latest_bgr is None:
                    break
                self._frame_cond.wait(rem)
            if self.latest_bgr is None:
                raise RuntimeError("카메라 프레임 대기 시간 초과")
            depth_copy = self.latest_depth_mm.copy() if self.latest_depth_mm is not None else None
            return self.latest_bgr.copy(), self.cached_H.copy(), depth_copy

    def grab_fresh(self, timeout: float = 2.0) -> tuple[np.ndarray, np.ndarray]:
        img, H_use, _ = self.grab_fresh_with_depth(timeout=timeout)
        return img, H_use

    def grab_stable_lids(self, n_frames: int = 4) -> tuple[list[dict[str, Any]], np.ndarray, np.ndarray]:
        frame_dets: list[list[dict[str, Any]]] = []
        last_img: np.ndarray | None = None
        last_H: np.ndarray | None = None
        for _ in range(max(1, n_frames)):
            img, H_use, depth_mm = self.grab_fresh_with_depth()
            _, _, dets = self.assets.detect_pick_lids(img, H_use, depth_mm=depth_mm)
            frame_dets.append(dets)
            last_img = img
            last_H = H_use
        assert last_img is not None and last_H is not None
        return vote_stable_lids(frame_dets), last_img, last_H

    def _wait_motion(self, indy: IndyDCP3, timeout: float = 30.0) -> None:
        t0 = time.time()
        while time.time() - t0 < 1.0:
            if self._abort_event.is_set() or self._stop_event.is_set():
                raise RuntimeError("사용자 긴급 정지")
            if indy.get_motion_data()["is_in_motion"]:
                break
            time.sleep(0.02)
        end = time.time() + timeout
        while time.time() < end:
            if self._abort_event.is_set() or self._stop_event.is_set():
                raise RuntimeError("사용자 긴급 정지")
            m = indy.get_motion_data()
            if m["is_target_reached"] and not m["is_in_motion"]:
                return
            st = int(indy.get_robot_data()["op_state"])
            if st not in (5, 6):
                raise RuntimeError(f"로봇 상태 정지 (op_state={st} {OP_STATE_NAMES.get(st, '')})")
            time.sleep(0.04)
        raise TimeoutError("로봇 이동 시간 초과")

    def _set_gripper(self, indy: IndyDCP3, close: bool) -> None:
        on, off = DigitalState.ON, DigitalState.OFF
        indy.set_do([
            {"address": DO_CLOSE, "state": on if close else off},
            {"address": DO_OPEN, "state": off if close else on},
        ])
        time.sleep(0.35)

    def _dataset_count(self) -> int:
        try:
            return sum(1 for p in self.dataset_dir.glob("*.jpg"))
        except Exception:
            return 0

    def status_payload(self) -> dict[str, Any]:
        with self._lock:
            return {
                "stages": [{"step": s, "id": sid, "label": lbl} for s, sid, lbl in STAGES],
                "stage_step": self.stage_step,
                "stage_id": self.stage_id,
                "stage_label": self.stage_label,
                "cycle_running": self.cycle_running,
                "last_cycle_s": self.last_cycle_s,
                "last_error": self.last_error,
                "last_retry_count": self.last_retry_count,
                "camera": {
                    "connected": self.camera_connected,
                    "serial": self.active_serial,
                    "usb_type": self.camera_usb,
                    "fps": self.camera_fps,
                    "depth_enabled": self.depth_enabled,
                    "sift_inliers": self.sift_inliers,
                    "error": self.camera_error,
                },
                "robot": {
                    "connected": self.robot_connected,
                    "ip": ROBOT_IP,
                    **self.robot_data,
                    "error": self.robot_error,
                },
                "vision": {
                    "lids": self.last_lids,
                    "place_servo": self.last_place_servo,
                    "rz_locked_deg": round(self.assets.place_rz, 2),
                    "detector_mode": "YOLO11n-pose" if self.assets.onnx_det.available else ("OpenCV+Depth" if self.depth_enabled else "OpenCV"),
                    "has_template": self.assets.tpl_lid_top is not None,
                },
                "policy": {
                    "error_policy": self.error_policy,
                    "max_retries": self.max_retries,
                    "auto_tune": self.auto_tune,
                },
                "tuning": self.assets.tuning.snapshot(),
                "profile": {
                    "mode": self.pack_profile_mode,
                    "detected": self.detected_pack_type,
                    "detected_info": dict(self.detected_pack_info),
                    "desired_lid_type": self.resolve_desired_lid_type(),
                    "effective": self.active_cycle_profile or self.resolve_effective_profile(),
                    "six_cell_ready": self.assets.p6_ready(),
                    "six_cell_has_housing_tpl": bool(self.assets.p6.get("has_housing_tpl")),
                    "six_cell_has_lid_tpl": bool(self.assets.p6.get("has_lid_tpl")),
                    "six_cell_place_count": (self.assets.p6["calib"].summary()["place_count"] if self.assets.p6.get("calib") is not None else 0),
                    "six_cell_release_z_mm": round(float(self.assets.p6.get("release_z_mm", self.assets.release_z_mm)), 2),
                    "four_cell_release_z_mm": round(float(self.assets.release_z_mm), 2),
                },
                "learn": {
                    "session": dict(self.learn_session) if self.learn_session else None,
                    "calib": (
                        {
                            **self.assets.calib.summary(),
                            "place_count": self.assets.p6["calib"].summary()["place_count"],
                            "recent_place": self.assets.p6["calib"].summary()["recent_place"],
                        }
                        if (self.resolve_effective_profile() == "6cell" and self.assets.p6.get("calib") is not None)
                        else self.assets.calib.summary()
                    ),
                    "pick_z_station_mm": float(self.assets.hdata.get("pick_z_station_mm", 295.5)),
                    "pick_z_floor_mm": float(self.assets.hdata.get("pick_z_floor_mm", 289.0)),
                    "station_pick_z_mm": {
                        k: round(float((self.assets.hdata.get("station_pick_z_mm") or {}).get(k, self.assets.hdata.get("pick_z_station_mm", 295.5))), 2)
                        for k in ("S1_BL", "S2_BR", "S3_FR", "S4_FL")
                    },
                    "seat_z_mm": float(self.assets.p6.get("seat_z_mm", self.assets.seat_z_mm) if self.resolve_effective_profile() == "6cell" else self.assets.seat_z_mm),
                    "release_z_mm": float(self.assets.p6.get("release_z_mm", self.assets.release_z_mm) if self.resolve_effective_profile() == "6cell" else self.assets.release_z_mm),
                },
                "dataset_count": self._dataset_count(),
                "incidents": self.incidents.list_incidents(limit=8),
                "plc": {
                    "enabled": self.plc_enabled,
                    "connected": self.plc_connected,
                    "ip": self.plc_ip,
                    "port": self.plc_port,
                    "gateway_url": self.plc_gateway_url,
                    "shared_port": bool(self.plc_gateway_url),
                    "error": self.plc_error,
                    "cycles": self.plc_cycles,
                    "state": dict(self.plc_state),
                    "tx": dict(self.plc_tx),
                    "actual": dict(self.plc_state),
                    "mismatches": self._plc_mismatches_locked(),
                    "events": list(self.plc_events),
                    "last_read_at": self.plc_last_read_at,
                    "last_trig_at": self.plc_last_trig_at,
                },
                "logs": list(self.logs),
            }

    def _plc_add_event(self, direction: str, summary: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        with self._lock:
            self.plc_events.append({
                "ts": ts,
                "src": "R2",
                "dir": direction,
                "summary": summary,
            })

    def _plc_mismatches_locked(self) -> list[dict[str, Any]]:
        if not self.plc_connected:
            return []
        out: list[dict[str, Any]] = []
        for k in ("M420", "M422", "M423", "M424", "D251", "D252", "D253", "D420", "D421"):
            if k in self.plc_tx and k in self.plc_state:
                tv = int(self.plc_tx[k])
                av = int(self.plc_state[k])
                if tv != av:
                    out.append({"device": k, "tx": tv, "actual": av})
        return out

    def _plc_close_locked(self) -> None:
        mc = self._plc_mc
        self._plc_mc = None
        if mc is not None:
            try:
                mc.close()
            except Exception:
                sock = getattr(mc, "_sock", None)
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
        with self._lock:
            self.plc_connected = False

    def _plc_connect_locked(self, ip: str, port: int, gateway_url: str = "") -> Any:
        gw = (gateway_url or "").strip().rstrip("/")
        if gw:
            if isinstance(self._plc_mc, ProxyMCClient) and self._plc_mc.gateway_url == gw:
                return self._plc_mc
            mc = ProxyMCClient(gw)
            mc.check_health(timeout=1.0)
            self._plc_mc = mc
            with self._lock:
                self.plc_connected = True
                self.plc_error = None
            return mc
        if pymcprotocol is None:
            raise RuntimeError("pymcprotocol 미설치")
        if self._plc_mc is not None and not isinstance(self._plc_mc, ProxyMCClient):
            return self._plc_mc
        mc = pymcprotocol.Type3E(plctype="Q")
        mc.setaccessopt(commtype="binary")
        mc.connect(ip, port)
        self._plc_mc = mc
        with self._lock:
            self.plc_connected = True
            self.plc_error = None
        return mc

    def _plc_read_snapshot_locked(self, mc: Any) -> dict[str, int]:
        if isinstance(mc, ProxyMCClient):
            res = mc.batch_ops([
                {"op": "read_bits", "head": "M101", "size": 2},
                {"op": "read_bits", "head": "M300", "size": 1},
                {"op": "read_bits", "head": "M420", "size": 5},
                {"op": "read_bits", "head": "M505", "size": 3},
                {"op": "read_bits", "head": "M510", "size": 1},
                {"op": "read_bits", "head": "M518", "size": 1},
                {"op": "read_bits", "head": "M521", "size": 1},
                {"op": "read_bits", "head": "M526", "size": 1},
                {"op": "read_bits", "head": "M244", "size": 2},
                {"op": "read_bits", "head": "M255", "size": 1},
                {"op": "read_words", "head": "D159", "size": 1},
                {"op": "read_words", "head": "D216", "size": 1},
                {"op": "read_words", "head": "D250", "size": 4},
                {"op": "read_words", "head": "D420", "size": 2},
                {"op": "read_words", "head": "D710", "size": 1},
            ])
            (
                m_run, m_emg, m_hs, m_mode, m_m510, m_m518, m_m521, m_m526,
                m_man, m_m255, d_cnt, d_v1, d_step, d_res, d_710,
            ) = res
        else:
            m_run = mc.batchread_bitunits(headdevice="M101", readsize=2)
            m_emg = mc.batchread_bitunits(headdevice="M300", readsize=1)
            m_hs = mc.batchread_bitunits(headdevice="M420", readsize=5)
            m_mode = mc.batchread_bitunits(headdevice="M505", readsize=3)
            m_m510 = mc.batchread_bitunits(headdevice="M510", readsize=1)
            m_m518 = mc.batchread_bitunits(headdevice="M518", readsize=1)
            m_m521 = mc.batchread_bitunits(headdevice="M521", readsize=1)
            m_m526 = mc.batchread_bitunits(headdevice="M526", readsize=1)
            m_man = mc.batchread_bitunits(headdevice="M244", readsize=2)
            m_m255 = mc.batchread_bitunits(headdevice="M255", readsize=1)
            d_cnt = mc.batchread_wordunits(headdevice="D159", readsize=1)
            d_v1 = mc.batchread_wordunits(headdevice="D216", readsize=1)
            d_step = mc.batchread_wordunits(headdevice="D250", readsize=4)
            d_res = mc.batchread_wordunits(headdevice="D420", readsize=2)
            d_710 = mc.batchread_wordunits(headdevice="D710", readsize=1)
        return {
            "M101": int(m_run[0]),
            "M102": int(m_run[1]),
            "M300": int(m_emg[0]),
            "M420": int(m_hs[0]),
            "M421": int(m_hs[1]),
            "M422": int(m_hs[2]),
            "M423": int(m_hs[3]),
            "M424": int(m_hs[4]),
            "M505": int(m_mode[0]),
            "M507": int(m_mode[2]),
            "M510": int(m_m510[0]),
            "M518": int(m_m518[0]),
            "M521": int(m_m521[0]),
            "M526": int(m_m526[0]),
            "M244": int(m_man[0]),
            "M245": int(m_man[1]),
            "M255": int(m_m255[0]),
            "D159": int(d_cnt[0]),
            "D216": int(d_v1[0]),
            "D250": int(d_step[0]),
            "D251": int(d_step[1]),
            "D252": int(d_step[2]),
            "D253": int(d_step[3]),
            "D420": int(d_res[0]),
            "D421": int(d_res[1]),
            "D710": int(d_710[0]),
        }

    def _plc_write_bit(self, dev: str, on: bool) -> None:
        v = 1 if on else 0
        with self._plc_lock:
            if self._plc_mc is not None:
                self._plc_mc.batchwrite_bitunits(headdevice=dev, values=[v])
                with self._lock:
                    self.plc_state[dev] = v
                    self.plc_tx[dev] = v
                self._plc_add_event("TX", f"{dev}={v}")

    def _plc_write_word(self, dev: str, val: int) -> None:
        v = int(val)
        with self._plc_lock:
            if self._plc_mc is not None:
                self._plc_mc.batchwrite_wordunits(headdevice=dev, values=[v])
                with self._lock:
                    self.plc_state[dev] = v
                    self.plc_tx[dev] = v
                self._plc_add_event("TX", f"{dev}={v}")

    def _plc_handle_resume_locked(self, mc: Any, snap: dict[str, int], first_read: bool, running: bool) -> None:
        """Consume the HMI resume request (M255, bit-set button): always turn it off, act on it only when valid.

        A press left over from before this connection, made during EMG or a running cycle, or without an
        R2 error is dropped, so it can never clear a later error by itself.
        """
        if snap.get("M255", 0) != 1:
            return
        # M255 first: if a write fails the press is lost, never left on.
        mc.batchwrite_bitunits(headdevice="M255", values=[0])
        with self._lock:
            self.plc_state["M255"] = 0
        if first_read or snap["M300"] == 1 or running or snap["M424"] != 1:
            self._plc_add_event("TX", "M255=0 (HMI 재개 무시: 이전 입력·비상정지·운전 중·에러 없음)")
            return
        mc.batchwrite_bitunits(headdevice="M424", values=[0])
        mc.batchwrite_wordunits(headdevice="D420", values=[0])
        with self._lock:
            self.plc_state["M424"] = 0
            self.plc_state["D420"] = 0
            self.plc_tx["M424"] = 0
            self.plc_tx["D420"] = 0
        self._plc_add_event("TX", "HMI 재개(M255=1) → M255=0, M424=0, D420=0")
        self.log("[PLC] HMI 재개(M255=1) 수신 → M424=0, D420=0 알람 해제")

    def _plc_loop(self) -> None:
        prev_m300 = 0
        prev_snap: dict[str, int] | None = None
        last_err_str: str | None = None
        watch_keys = ("M421", "M300", "M101", "M102", "M518", "D710", "M521", "M510", "M255", "M507")
        while not self._stop_event.is_set():
            with self._lock:
                enabled = self.plc_enabled
                ip = self.plc_ip
                port = self.plc_port
                gateway_url = self.plc_gateway_url
                cam_ok = self.camera_connected
                rob_ok = self.robot_connected
                op_st = int(self.robot_data.get("op_state", -1))
                running = self.cycle_running
                spd = self.plc_speed
                sspd = self.plc_servo_speed
                pspd = self.plc_press_speed

            if not enabled:
                prev_snap = None
                last_err_str = None
                if self._plc_mc is not None:
                    with self._plc_lock:
                        try:
                            if self._plc_mc is not None:
                                self._plc_mc.batchwrite_bitunits(headdevice="M420", values=[0])
                                self._plc_mc.batchwrite_bitunits(headdevice="M422", values=[0])
                                with self._lock:
                                    self.plc_tx["M420"] = 0
                                    self.plc_tx["M422"] = 0
                                self._plc_add_event("TX", "M420=0, M422=0 (연동 해제)")
                        except Exception:
                            pass
                        self._plc_close_locked()
                time.sleep(0.25)
                continue

            try:
                with self._plc_lock:
                    mc = self._plc_connect_locked(ip, port, gateway_url)
                    snap = self._plc_read_snapshot_locked(mc)
                    now_hms = datetime.now().strftime("%H:%M:%S")
                    with self._lock:
                        self.plc_state = snap
                        self.plc_error = None
                        self.plc_last_read_at = now_hms
                        if prev_snap is not None and prev_snap.get("M421", 0) == 0 and snap["M421"] == 1:
                            self.plc_last_trig_at = now_hms
                    last_err_str = None
                    if prev_snap is None:
                        tag = f"공유 {port}" if gateway_url else f"{port}"
                        self._plc_add_event("SYS", f"R2 PLC 연결됨 ({ip}:{tag})")
                    else:
                        changes = [f"{k}:{prev_snap.get(k)}→{snap[k]}" for k in watch_keys if prev_snap.get(k) != snap[k]]
                        if changes:
                            self._plc_add_event("RX", " ".join(changes))
                    first_read = prev_snap is None
                    prev_snap = dict(snap)

                    if snap["M300"] == 1:
                        if prev_m300 == 0:
                            self.log("[PLC] 비상정지(M300=1) 감지 → 로봇 정지 및 M420=0", "WARN")
                            self._plc_add_event("ERR", "비상정지(M300=1) 감지 → M420=0, M422=0")
                            try:
                                self.stop_robot()
                            except Exception:
                                pass
                        if snap["M420"] != 0:
                            mc.batchwrite_bitunits(headdevice="M420", values=[0])
                            with self._lock:
                                self.plc_tx["M420"] = 0
                                self.plc_state["M420"] = 0
                            self._plc_add_event("TX", "M420=0 (EMG)")
                        if snap["M422"] != 0:
                            mc.batchwrite_bitunits(headdevice="M422", values=[0])
                            with self._lock:
                                self.plc_tx["M422"] = 0
                                self.plc_state["M422"] = 0
                            self._plc_add_event("TX", "M422=0 (EMG)")
                        self._plc_handle_resume_locked(mc, snap, first_read, running)
                        prev_m300 = 1
                        time.sleep(0.15)
                        continue
                    prev_m300 = 0

                    self._plc_handle_resume_locked(mc, snap, first_read, running)

                    ready_bit = 1 if (cam_ok and rob_ok and ((op_st in (5, 6)) if running else (op_st == 5))) else 0
                    if snap["M420"] != ready_bit:
                        mc.batchwrite_bitunits(headdevice="M420", values=[ready_bit])
                        with self._lock:
                            self.plc_state["M420"] = ready_bit
                            self.plc_tx["M420"] = ready_bit
                        self._plc_add_event("TX", f"M420={ready_bit} (READY)")

                    should_start = (
                        ready_bit == 1
                        and op_st == 5
                        and not running
                        and snap["M101"] == 1
                        and snap["M424"] == 0
                        and snap["M423"] == 0
                        and snap["M421"] == 1
                    )
                if should_start:
                    with self._lock:
                        if not self.cycle_running:
                            self.cycle_running = True
                            self.last_error = None
                            self.log(f"[PLC] START(M421=1) 수신 · D710={snap['D710']} · 자동 픽앤플레이스 시작")
                            self._plc_add_event("RX", f"START(M421=1) → 자동 사이클 시작 (D710={snap['D710']}, D250={snap.get('D250', 0)})")
                            threading.Thread(
                                target=self._run_cycle,
                                args=(False, spd, sspd, pspd, True),
                                daemon=True,
                            ).start()
            except Exception as exc:
                prev_snap = None
                err_s = str(exc)
                with self._plc_lock:
                    self._plc_close_locked()
                with self._lock:
                    self.plc_error = err_s
                if err_s != last_err_str:
                    self._plc_add_event("ERR", f"R2 PLC 오류: {err_s}")
                    last_err_str = err_s
                time.sleep(1.0)
                continue
            time.sleep(0.12)

    def set_plc_mode(
        self,
        enabled: bool,
        ip: str = PLC_DEFAULT_IP,
        port: int = PLC_DEFAULT_PORT,
        speed: int = 45,
        servo_speed: int = 20,
        press_speed: int = 3,
        gateway_url: str = "",
    ) -> dict[str, Any]:
        gw = (gateway_url or "").strip().rstrip("/")
        if enabled and not gw and pymcprotocol is None:
            raise RuntimeError("pymcprotocol이 설치되어 있지 않습니다.")
        with self._lock:
            self.plc_ip = ip
            self.plc_port = int(port)
            self.plc_speed = int(speed)
            self.plc_servo_speed = int(servo_speed)
            self.plc_press_speed = int(press_speed)
            self.plc_enabled = bool(enabled)
            if enabled:
                self.plc_gateway_url = gw
                self.plc_error = None
        if enabled:
            try:
                with self._plc_lock:
                    mc = self._plc_connect_locked(self.plc_ip, self.plc_port, gw)
                    snap = self._plc_read_snapshot_locked(mc)
                    with self._lock:
                        cam_ok = self.camera_connected
                        rob_ok = self.robot_connected
                        op_st = int(self.robot_data.get("op_state", -1))
                        running = self.cycle_running
                    ready_bit = 1 if (cam_ok and rob_ok and ((op_st in (5, 6)) if running else (op_st == 5)) and snap["M300"] == 0) else 0
                    mc.batchwrite_bitunits(headdevice="M420", values=[ready_bit])
                    snap["M420"] = ready_bit
                    with self._lock:
                        self.plc_state = snap
                        self.plc_tx["M420"] = ready_bit
                        self.plc_last_read_at = datetime.now().strftime("%H:%M:%S")
                tag = f"공유 {port}" if gw else f"{port}"
                self._plc_add_event("SYS", f"R2 PLC 연동 ON ({ip}:{tag}) · M420={ready_bit}")
                self.log(f"[PLC] 통합 연동 ON ({ip}:{tag} · M420={ready_bit}, M421 대기)")
                return {"ok": True, "enabled": True, "connected": True, "shared_port": bool(gw)}
            except Exception as exc:
                if gw:
                    with self._plc_lock:
                        self._plc_close_locked()
                    with self._lock:
                        self.plc_connected = False
                        self.plc_error = "브리지 PLC 연결 대기 중"
                    self._plc_add_event("SYS", f"R2 PLC 연동 예약 ({ip}:공유 {port}) · 브리지 연결 대기 중")
                    self.log(f"[PLC] 통합 연동 대기 ({ip}:공유 {port} · {exc})")
                    return {"ok": True, "enabled": True, "connected": False, "waiting_bridge": True, "shared_port": True}
                raise
        else:
            with self._plc_lock:
                try:
                    if self._plc_mc is not None:
                        self._plc_mc.batchwrite_bitunits(headdevice="M420", values=[0])
                        self._plc_mc.batchwrite_bitunits(headdevice="M422", values=[0])
                except Exception:
                    pass
                self._plc_close_locked()
            with self._lock:
                self.plc_gateway_url = ""
                self.plc_state["M420"] = 0
                self.plc_state["M422"] = 0
                self.plc_tx["M420"] = 0
                self.plc_tx["M422"] = 0
            self._plc_add_event("SYS", "R2 PLC 연동 OFF · M420=0, M422=0")
            self.log("[PLC] V2 단독 모드 전환 (R2 PLC 연동 OFF · M420=0)", "WARN")
        return {"ok": True, "enabled": self.plc_enabled, "connected": self.plc_connected}

    def set_plc_skip_robot(self, skip: bool) -> dict[str, Any]:
        with self._lock:
            gw = self.plc_gateway_url
            ip = self.plc_ip
            port = self.plc_port
        if not gw and pymcprotocol is None:
            raise RuntimeError("pymcprotocol이 설치되어 있지 않습니다.")
        v = 1 if skip else 0
        with self._plc_lock:
            was_open = self._plc_mc is not None
            mc = self._plc_connect_locked(ip, port, gw)
            try:
                mc.batchwrite_bitunits(headdevice="M507", values=[v])
                snap = self._plc_read_snapshot_locked(mc)
                with self._lock:
                    self.plc_state = snap
                    self.plc_tx["M507"] = v
                    self.plc_last_read_at = datetime.now().strftime("%H:%M:%S")
            finally:
                if not was_open and not self.plc_enabled:
                    self._plc_close_locked()
        self._plc_add_event("TX", f"M507={v} ({'로봇생략 ON' if skip else '로봇실행'})")
        self.log(f"[PLC] .130 R2 생략 비트 M507 = {v} ({'ON · V2 직통' if skip else 'OFF · R2 실행'})")
        return {"ok": True, "M507": v}

    def _plc_clear_alarm_locked(self, mc: Any) -> dict[str, int]:
        """Clear R2 error registers and pulse M141 to reset .130 alarm latches without resetting D710/M101."""
        mc.batchwrite_bitunits(headdevice="M424", values=[0])
        mc.batchwrite_wordunits(headdevice="D420", values=[0])
        mc.batchwrite_bitunits(headdevice="M141", values=[1])
        time.sleep(0.25)
        mc.batchwrite_bitunits(headdevice="M141", values=[0])
        snap = self._plc_read_snapshot_locked(mc)
        with self._lock:
            self.plc_state = snap
            self.plc_tx["M424"] = 0
            self.plc_tx["D420"] = 0
            self.plc_last_read_at = datetime.now().strftime("%H:%M:%S")
        return snap

    def clear_plc_error(self) -> dict[str, Any]:
        with self._lock:
            gw = self.plc_gateway_url
            ip = self.plc_ip
            port = self.plc_port
        if not gw and pymcprotocol is None:
            raise RuntimeError("pymcprotocol이 설치되어 있지 않습니다.")
        with self._plc_lock:
            was_open = self._plc_mc is not None
            mc = self._plc_connect_locked(ip, port, gw)
            try:
                snap = self._plc_clear_alarm_locked(mc)
            finally:
                if not was_open and not self.plc_enabled:
                    self._plc_close_locked()
        self._plc_add_event("TX", f"M424=0, D420=0, M141 펄스 (알람 해제 · M102={snap.get('M102', 0)})")
        self.log(f"[PLC] M424=0, D420=0, M141 펄스 알람 해제 완료 (M102={snap.get('M102', 0)}, D710={snap.get('D710', 0)})")
        return {
            "ok": True,
            "M424": 0,
            "D420": 0,
            "M102": snap.get("M102", 0),
            "D710": snap.get("D710", 0),
        }

    def start_cycle(self, dry_run: bool = False, speed: int = 35, servo_speed: int = 20, press_speed: int = 3) -> None:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("이미 R2 사이클이 실행 중입니다.")
            self.cycle_running = True
            self.last_error = None
        threading.Thread(
            target=self._run_cycle,
            args=(dry_run, speed, servo_speed, press_speed, False),
            daemon=True,
        ).start()

    def _run_resume_cycle(self, speed: int, servo_speed: int, press_speed: int) -> None:
        entered_cycle = False
        try:
            with self._cmd_lock:
                self._abort_event.clear()
                indy = IndyDCP3(ROBOT_IP)
                d = indy.get_robot_data()
                st = int(d.get("op_state", -1))
                if st != 5:
                    self.log(f"[재개] 로봇 상태 복구 시도 (op_state={st} {OP_STATE_NAMES.get(st, '')})...", "WARN")
                    st = self._recover_and_lift_safe(indy, speed)
                    if st != 5:
                        raise RuntimeError(f"로봇 IDLE 복구 실패 (op_state={st})")
                do_sigs = indy.get_do().get("signals", [])
                do0 = next((s["state"] for s in do_sigs if s["address"] == DO_OPEN), None)
                do1 = next((s["state"] for s in do_sigs if s["address"] == DO_CLOSE), None)
                grip_closed = bool(do0 is not None and do1 is not None and int(do1) == 1 and int(do0) == 0)

            sync_plc = False
            with self._lock:
                plc_on = self.plc_enabled and self.plc_connected
                m424 = int(self.plc_state.get("M424", 0))
                m102 = int(self.plc_state.get("M102", 0))
            if plc_on:
                with self._plc_lock:
                    if self._plc_mc is not None and (m424 == 1 or m102 == 1):
                        snap = self._plc_clear_alarm_locked(self._plc_mc)
                        self._plc_add_event("TX", f"재개 알람 해제 M424=0, D420=0, M141 펄스 (M102={snap.get('M102', 0)})")
                    elif self._plc_mc is not None:
                        snap = self._plc_read_snapshot_locked(self._plc_mc)
                        with self._lock:
                            self.plc_state = snap
                with self._lock:
                    snap_now = dict(self.plc_state)
                sync_plc = bool(
                    int(snap_now.get("D710", 0)) == 3
                    and int(snap_now.get("M101", 0)) == 1
                    and int(snap_now.get("M300", 0)) == 0
                )

            mode_lbl = "PLACE부터 (뚜껑 파지 유지)" if grip_closed else "PICK→PLACE (그리퍼 열림)"
            self.log(f"[재개] 이어서 재개 시작: {mode_lbl} · PLC완료동기화={'ON (D710=3)' if sync_plc else 'OFF'}")
            entered_cycle = True
            self._run_cycle(False, speed, servo_speed, press_speed, from_plc=sync_plc, resume_place_only=grip_closed)
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            self.log(f"[재개 오류] {exc}", "ERR")
            self._set_stage(0, "ERROR", f"재개 실패: {exc}")
        finally:
            if not entered_cycle:
                with self._lock:
                    self.cycle_running = False

    def resume_cycle(self, speed: int = 35, servo_speed: int = 20, press_speed: int = 3) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("이미 R2 사이클이 실행 중입니다.")
            self.cycle_running = True
            self.last_error = None
        threading.Thread(
            target=self._run_resume_cycle,
            args=(int(speed), int(servo_speed), int(press_speed)),
            daemon=True,
        ).start()
        return {"ok": True, "started": True}

    def pass_current_pack_plc(self, result_code: int = 2) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 강제 통과할 수 없습니다.")
            gw = self.plc_gateway_url
            ip = self.plc_ip
            port = self.plc_port
        if not gw and pymcprotocol is None:
            raise RuntimeError("pymcprotocol이 설치되어 있지 않습니다.")

        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            st = self._recover_and_lift_safe(indy, 25)
            if st == 5:
                d = indy.get_robot_data()
                home_j = list(indy.get_home_pos()["jpos"])
                cur_q = list(d.get("q", []))
                if len(cur_q) == 6 and max(abs(a - b) for a, b in zip(cur_q, home_j)) >= 3.0:
                    cur_p = list(d["p"])
                    if cur_p[2] < Z_SAFE - 5.0:
                        indy.movel(ttarget=[cur_p[0], cur_p[1], Z_SAFE, cur_p[3], cur_p[4], cur_p[5]], vel_ratio=20, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    indy.movej(jtarget=home_j, vel_ratio=25, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
            else:
                self.log(f"[강제통과] 로봇 IDLE 복구 미완료(op_state={st}) → 안전 확인 후 PLC 진행", "WARN")

        with self._plc_lock:
            was_open = self._plc_mc is not None
            mc = self._plc_connect_locked(ip, port, gw)
            try:
                snap0 = self._plc_read_snapshot_locked(mc)
                if int(snap0.get("M300", 0)) == 1:
                    raise RuntimeError("비상정지(M300=1) 상태에서는 강제 통과할 수 없습니다.")
                self._plc_clear_alarm_locked(mc)
                mc.batchwrite_bitunits(headdevice="M422", values=[0])
                mc.batchwrite_wordunits(headdevice="D421", values=[int(result_code)])
                mc.batchwrite_bitunits(headdevice="M423", values=[1])
                with self._lock:
                    self.plc_tx["M422"] = 0
                    self.plc_tx["D421"] = int(result_code)
                    self.plc_tx["M423"] = 1
                self._plc_add_event("TX", f"강제 통과: M424=0, D420=0, M141펄스, D421={int(result_code)}, M423=1")
            finally:
                if not was_open and not self.plc_enabled:
                    self._plc_close_locked()

        self._wait_plc_done_ack(min_hold_s=0.6, timeout_s=10.0)

        with self._plc_lock:
            was_open = self._plc_mc is not None
            mc = self._plc_connect_locked(ip, port, gw)
            try:
                mc.batchwrite_bitunits(headdevice="M423", values=[0])
                mc.batchwrite_wordunits(headdevice="D251", values=[0])
                snap_end = self._plc_read_snapshot_locked(mc)
                with self._lock:
                    self.plc_state = snap_end
                    self.plc_tx["M423"] = 0
                    self.plc_tx["D251"] = 0
                    self.plc_last_read_at = datetime.now().strftime("%H:%M:%S")
            finally:
                if not was_open and not self.plc_enabled:
                    self._plc_close_locked()

        self._set_stage(0, "IDLE", "대기 · 현재 팩 수동 V2 통과 완료")
        self.log(f"[PLC] 현재 팩 수동 V2 통과 완료 (D421={int(result_code)}, D710={snap_end.get('D710', 0)}, M102={snap_end.get('M102', 0)})", "WARN")
        return {
            "ok": True,
            "D710": int(snap_end.get("D710", 0)),
            "M102": int(snap_end.get("M102", 0)),
        }

    def _recover_and_lift_safe(self, indy: IndyDCP3, speed: int) -> int:
        """Recover from COLLISION/VIOLATE faults (3 attempts) and peel off gently to Z_SAFE."""
        st = -1
        for _rec_try in range(3):
            if self._abort_event.is_set() or self._stop_event.is_set():
                return st
            d = indy.get_robot_data()
            st = int(d.get("op_state", -1))
            if st == 6:
                indy.stop_motion()
                time.sleep(0.4)
                st = int(indy.get_robot_data().get("op_state", -1))
            if st != 5:
                try:
                    indy.recover()
                except Exception:
                    pass
                deadline = time.time() + 6.0
                while time.time() < deadline:
                    if self._abort_event.is_set() or self._stop_event.is_set():
                        return st
                    st = int(indy.get_robot_data().get("op_state", -1))
                    if st == 5:
                        break
                    time.sleep(0.15)
            if st == 5:
                time.sleep(0.35)
                st = int(indy.get_robot_data().get("op_state", -1))
                if st == 5:
                    break
        if st != 5:
            return st

        d_lift = indy.get_robot_data()
        p = list(d_lift["p"])
        if p[2] < Z_SAFE - 5.0:
            if p[2] < Z_SAFE - 25.0:
                z_steps = [
                    (min(Z_SAFE, p[2] + 18.0), 8),
                    (Z_SAFE, min(20, speed)),
                ]
            else:
                z_steps = [(Z_SAFE, min(20, speed))]
            for z_t, z_vel in z_steps:
                if self._abort_event.is_set() or self._stop_event.is_set():
                    break
                tgt_p = [p[0], p[1], z_t, p[3], p[4], p[5]]
                try:
                    indy.movel(ttarget=tgt_p, vel_ratio=z_vel, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
                except Exception:
                    if self._abort_event.is_set() or self._stop_event.is_set():
                        break
                    try:
                        indy.recover()
                    except Exception:
                        pass
                    dl = time.time() + 5.0
                    while time.time() < dl:
                        if int(indy.get_robot_data().get("op_state", -1)) == 5:
                            break
                        time.sleep(0.15)
                    q_now = list(indy.get_robot_data().get("q", []))
                    ik = indy.inverse_kin(tgt_p, q_now)
                    if ik.get("response", {}).get("code") == "0":
                        indy.movej(jtarget=list(ik["jpos"]), vel_ratio=12, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    else:
                        raise
        return int(indy.get_robot_data().get("op_state", -1))

    def _return_lid_safely(
        self,
        indy: IndyDCP3,
        candidates: list[tuple[str, list[float]]],
        home_j: list[float],
        speed: int,
    ) -> bool:
        """Set a still-held lid gently back down at its pick station or box center and open gripper."""
        drop_vel = max(12, min(20, speed // 2))
        for label, drop_pose in candidates:
            if self._abort_event.is_set() or self._stop_event.is_set():
                return False
            try:
                st = self._recover_and_lift_safe(indy, speed)
                if st != 5:
                    continue
                above_pose = [drop_pose[0], drop_pose[1], Z_SAFE, drop_pose[3], drop_pose[4], drop_pose[5]]
                ik_a = indy.inverse_kin(above_pose, home_j)
                if ik_a.get("response", {}).get("code") != "0":
                    continue
                ik_d = indy.inverse_kin(drop_pose, list(ik_a["jpos"]))
                if ik_d.get("response", {}).get("code") != "0":
                    continue
                self.log(f"[복구] 미안착 뚜껑 반환 이동 → {label} XY=({drop_pose[0]}, {drop_pose[1]})", "WARN")
                indy.movej(jtarget=list(ik_a["jpos"]), vel_ratio=min(25, speed), acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                indy.movel(ttarget=drop_pose, vel_ratio=drop_vel, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                self._set_gripper(indy, close=False)
                indy.movel(ttarget=above_pose, vel_ratio=min(25, speed), acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                self.log(f"[복구] 뚜껑 반환 완료 ({label} · 그리퍼 개방)")
                return True
            except Exception as ret_exc:
                if self._abort_event.is_set() or self._stop_event.is_set():
                    return False
                self.log(f"[복구] 뚜껑 반환 시도 실패 ({label}: {ret_exc}) → 다음 위치 확인", "WARN")
        return False

    def _safe_home_after_fault(self, indy: IndyDCP3, home_j: list[float], speed: int) -> bool:
        """Move safely back to HOME without opening the gripper on fault."""
        try:
            st = self._recover_and_lift_safe(indy, speed)
            if st != 5:
                return False
            indy.movej(jtarget=home_j, vel_ratio=min(25, speed), acc_ratio=ACC_RATIO)
            self._wait_motion(indy)
            return True
        except Exception as rec_exc:
            self.log(f"[복구] 안전 HOME 복귀 실패: {rec_exc}", "ERR")
            return False

    def _wait_plc_done_ack(self, min_hold_s: float = 0.6, timeout_s: float = 15.0) -> None:
        t0 = time.time()
        deadline = t0 + timeout_s
        while time.time() < deadline and self.plc_enabled and not self._stop_event.is_set():
            elapsed = time.time() - t0
            if elapsed >= min_hold_s:
                with self._lock:
                    m421 = int(self.plc_state.get("M421", 0))
                    d710 = int(self.plc_state.get("D710", 0))
                    m102 = int(self.plc_state.get("M102", 0))
                if m421 == 0 and d710 != 3:
                    return
                if m102 == 1 and elapsed >= 1.5:
                    return
            time.sleep(0.08)

    def _run_cycle(
        self,
        dry_run: bool,
        speed: int,
        servo_speed: int,
        press_speed: int,
        from_plc: bool = False,
        resume_place_only: bool = False,
    ) -> None:
        t_start = time.time()
        self._abort_event.clear()
        err_code = 9
        holding_lid = False
        recovered_home = False
        home_j: list[float] | None = None
        pick_at: list[float] | None = None
        tgt_station: str | None = None
        indy: IndyDCP3 | None = None

        def p_bit(dev: str, val: bool) -> None:
            if from_plc:
                self._plc_write_bit(dev, val)

        def p_word(dev: str, val: int) -> None:
            if from_plc:
                self._plc_write_word(dev, val)

        with self._lock:
            self.last_retry_count = 0
            err_policy = self.error_policy
            max_retries = self.max_retries
            auto_tune = self.auto_tune

        try:
            self.incidents.begin_cycle({"from_plc": from_plc, "dry_run": dry_run, "error_policy": err_policy})
            if from_plc:
                p_bit("M424", False)
                p_word("D420", 0)
                p_word("D421", 0)
                p_word("D252", 0)
                p_word("D253", 0)
                p_word("D251", 1)
                p_bit("M422", True)

            with self._cmd_lock:
                indy = IndyDCP3(ROBOT_IP)
                d_now = indy.get_robot_data()
                home_j = list(indy.get_home_pos()["jpos"])
                if not dry_run and int(d_now["op_state"]) == 6:
                    wait_end = time.time() + 4.0
                    while time.time() < wait_end and not self._abort_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.15)
                        d_now = indy.get_robot_data()
                        if int(d_now["op_state"]) != 6:
                            break
                if not dry_run and int(d_now["op_state"]) != 5:
                    raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d_now['op_state']}")

                if resume_place_only:
                    if not dry_run and int(d_now["op_state"]) != 5:
                        st_r = self._recover_and_lift_safe(indy, speed)
                        if st_r != 5:
                            raise RuntimeError(f"로봇이 IDLE(5)로 복구되지 않았습니다: op_state={st_r}")
                        d_now = indy.get_robot_data()
                    cur_p = list(d_now["p"])
                    if cur_p[2] < Z_SAFE - 5.0:
                        indy.movel(ttarget=[cur_p[0], cur_p[1], Z_SAFE, cur_p[3], cur_p[4], cur_p[5]], vel_ratio=min(20, speed), acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    holding_lid = True
                    p_word("D253", 1)
                    tgt_station = "RESUME"
                    pick_at = None
                    tgt = {"station": "RESUME", "lid_type": "unknown"}
                    img_pick, _ = self.grab_fresh(timeout=2.0)
                    det_pack = self.assets.detect_pack_type(img_pick)
                    det_type = str(det_pack["pack_type"]) if det_pack.get("ok") else None
                    cycle_profile = self.resolve_effective_profile(det_type)
                    with self._lock:
                        self.active_cycle_profile = cycle_profile
                        if det_pack.get("ok"):
                            self.detected_pack_type = det_type or "4cell"
                            self.detected_pack_info = det_pack
                    pb = self.assets.get_place_bundle(cycle_profile)
                    self.log(f"[재개] PLACE 단계 직행 · 프로파일={cycle_profile.upper()} (감지={(det_type or self.detected_pack_type).upper()})")

                    rx, ry, rz_place = self.assets.place_rx, self.assets.place_ry, self.assets.place_rz
                    px_h, py_h = pb["tuning"].effective_place_xy()
                    place_above = [px_h, py_h, Z_SAFE, rx, ry, rz_place]
                    place_hover = [px_h, py_h, PLACE_SERVO_Z_MM, rx, ry, rz_place]
                    iks = {}
                    for lbl, pose in [("PLACE_ABOVE", place_above), ("PLACE_HOVER", place_hover)]:
                        ik = indy.inverse_kin(pose, self.assets.place_q)
                        if ik.get("response", {}).get("code") != "0":
                            raise RuntimeError(f"IK 실패 ({lbl}): {ik}")
                        iks[lbl] = list(ik["jpos"])
                else:
                    if not dry_run:
                        for home_try in range(2):
                            try:
                                self._set_stage(1, "CAM_SCAN", "HOME 이동 · 뚜껑 인식 준비")
                                self._set_gripper(indy, close=False)
                                cur_q = list(d_now["q"])
                                if max(abs(a - b) for a, b in zip(cur_q, home_j)) >= 2.0:
                                    cur_p = list(d_now["p"])
                                    if cur_p[2] < Z_SAFE - 5.0:
                                        indy.movel(ttarget=[cur_p[0], cur_p[1], Z_SAFE, cur_p[3], cur_p[4], cur_p[5]], vel_ratio=speed, acc_ratio=ACC_RATIO)
                                        self._wait_motion(indy)
                                    indy.movej(jtarget=home_j, vel_ratio=speed, acc_ratio=ACC_RATIO)
                                    self._wait_motion(indy)
                                break
                            except Exception as home_exc:
                                with self._lock:
                                    emg_h = bool(self.plc_state.get("M300", 0))
                                if self._abort_event.is_set() or emg_h or home_try >= 1:
                                    raise
                                self.log(f"[복구] 초기 HOME 이동 오류 → 자동 복구 후 1회 재시도: {home_exc}", "WARN")
                                st_h = self._recover_and_lift_safe(indy, speed)
                                if st_h != 5:
                                    raise
                                d_now = indy.get_robot_data()
                    else:
                        self._set_stage(1, "CAM_SCAN", "비전 인식 (드라이런)")

                    dets, img_pick, _ = self.grab_stable_lids(4)
                    self._place_bg_gray = cv2.cvtColor(img_pick, cv2.COLOR_BGR2GRAY)
                    det_pack = self.assets.detect_pack_type(img_pick)
                    det_type = str(det_pack["pack_type"]) if det_pack.get("ok") else None
                    desired_lid_type = self.resolve_desired_lid_type(det_type)
                    cycle_profile = self.resolve_effective_profile(det_type)
                    with self._lock:
                        self.active_cycle_profile = cycle_profile
                        if det_pack.get("ok"):
                            self.detected_pack_type = det_type or "4cell"
                            self.detected_pack_info = det_pack
                    pb = self.assets.get_place_bundle(cycle_profile)
                    self.log(f"[프로파일] 몸통={(det_type or '?').upper()} → 뚜껑선별={desired_lid_type.upper()} · PLACE={cycle_profile.upper()} (모드={self.pack_profile_mode})")

                    if not dets:
                        err_code = 2
                        raise RuntimeError("픽업 스테이션(S1~S4 / CENTER)에서 뚜껑을 찾지 못했습니다.")

                    matched_dets = select_matching_lids(dets, desired_lid_type)
                    if not matched_dets:
                        n4 = sum(1 for d in dets if str(d.get("lid_type", "4cell")) == "4cell")
                        n6 = len(dets) - n4
                        err_code = 2
                        raise RuntimeError(
                            f"현재 팩({desired_lid_type.upper()})에 맞는 뚜껑이 없습니다 (검출: 4셀 {n4}개, 6셀 {n6}개)"
                        )

                    tgt = matched_dets[0]
                    tgt_lid_type = str(tgt.get("lid_type", "4cell"))
                    lt_tag = "6C" if tgt_lid_type == "6cell" else "4C"
                    tgt_station = str(tgt.get("station", ""))
                    pick_x, pick_y = tgt["robot_xy"]
                    pick_z = float(tgt.get("pick_z_mm", PICK_Z_MM))
                    target_rz = tgt["target_rz"]
                    self.incidents.add_frame("pick_target", self.latest_hud_bgr if self.latest_hud_bgr is not None else img_pick)
                    self.incidents.add_event("CAM_SCAN", {
                        "count": len(dets),
                        "matched_count": len(matched_dets),
                        "desired_lid_type": desired_lid_type,
                        "lid_type": tgt_lid_type,
                        "target_station": tgt["station"],
                        "robot_xy": [pick_x, pick_y],
                        "pick_z": pick_z,
                        "target_rz": target_rz,
                        "edge": tgt.get("edge"),
                        "votes": tgt.get("votes", 1),
                    })
                    self.log(f"[비전] 전체 {len(dets)}개 / 일치 {len(matched_dets)}개 → 1순위 {tgt['station']}[{lt_tag}] XY=({pick_x}, {pick_y}) Z={pick_z} rz={target_rz}°")

                    rx, ry, rz_place = self.assets.place_rx, self.assets.place_ry, self.assets.place_rz
                    px_h, py_h = pb["tuning"].effective_place_xy()
                    pick_above = [pick_x, pick_y, Z_SAFE, rx, ry, target_rz]
                    pick_at = [pick_x, pick_y, pick_z, rx, ry, target_rz]
                    place_above = [px_h, py_h, Z_SAFE, rx, ry, rz_place]
                    place_hover = [px_h, py_h, PLACE_SERVO_Z_MM, rx, ry, rz_place]

                    iks = {}
                    for lbl, pose, seed_key in [
                        ("PICK_ABOVE", pick_above, None),
                        ("PICK_AT", pick_at, "PICK_ABOVE"),
                        ("PLACE_ABOVE", place_above, "place_q"),
                        ("PLACE_HOVER", place_hover, "place_q"),
                    ]:
                        seed = home_j if seed_key is None else (self.assets.place_q if seed_key == "place_q" else iks[seed_key])
                        ik = indy.inverse_kin(pose, seed)
                        if ik.get("response", {}).get("code") != "0":
                            raise RuntimeError(f"IK 실패 ({lbl}): {ik}")
                        iks[lbl] = list(ik["jpos"])

                    if dry_run:
                        self.log("[드라이런] 전체 웨이포인트 · IK 검증 통과 (모션 없음)")
                        with self._lock:
                            self.last_cycle_s = round(time.time() - t_start, 2)
                        self._set_stage(0, "IDLE", "드라이런 검증 완료")
                        return

                    # Pick with single safe auto-recovery retry if motion violates before leaving pick zone
                    for pick_try in range(2):
                        try:
                            p_word("D251", 2)
                            self._set_stage(2, "PICK_MOVE", f"픽업 이동 · 파지 ({tgt['station']})")
                            indy.movej(jtarget=iks["PICK_ABOVE"], vel_ratio=speed, acc_ratio=ACC_RATIO)
                            self._wait_motion(indy)
                            indy.movel(ttarget=pick_at, vel_ratio=max(15, speed // 2), acc_ratio=ACC_RATIO)
                            self._wait_motion(indy)
                            self._set_gripper(indy, close=True)
                            holding_lid = True
                            p_word("D253", 1)
                            indy.movel(ttarget=pick_above, vel_ratio=speed, acc_ratio=ACC_RATIO)
                            self._wait_motion(indy)
                            self.log(f"[픽업] {tgt['station']} 파지 완료")
                            break
                        except Exception as pick_exc:
                            err_code = 1
                            if self._abort_event.is_set():
                                raise
                            if pick_try == 0 and not self.plc_state.get("M300", 0):
                                self.log(f"[픽업] 이상 감지({pick_exc}) → 자동 복구 후 재시도", "WARN")
                                st_rec = self._recover_and_lift_safe(indy, speed)
                                if st_rec == 5:
                                    self._set_gripper(indy, close=False)
                                    holding_lid = False
                                    p_word("D253", 0)
                                    continue
                            raise

                p_word("D251", 3)
                self._set_stage(3, "TRANSIT_PLACE", "컨베이어 상단 이동 (Z=380→310)")
                indy.movej(jtarget=iks["PLACE_ABOVE"], vel_ratio=speed, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                indy.movel(ttarget=place_hover, vel_ratio=speed, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)

                # PLACE servo + SEAT_PRESS retry state machine (holding_lid stays True until seated!)
                init_err_xy: tuple[float, float] | None = None
                z_drift_px: tuple[float, float] | None = None
                final_place_xy: tuple[float, float] | None = None
                seat_x, seat_y = px_h, py_h
                nudge_x, nudge_y = 0.0, 0.0
                attempt = 0

                while True:
                    with self._lock:
                        self.last_retry_count = attempt
                    tol_310 = 0.6
                    eff_press_spd = press_speed if attempt == 0 else min(press_speed, 2)
                    cur_stage = "PLACE_SERVO"

                    try:
                        p_word("D251", 4)
                        self._set_stage(4, "PLACE_SERVO", f"실시간 XY 서보 보정 Z={int(PLACE_SERVO_Z_MM)} (시도 {attempt + 1}/{max_retries + 1}, 6축 고정)")
                        last_err_mag = 999.0

                        for z_lvl, max_it, tol, spd in [
                            (PLACE_SERVO_Z_MM, 8, tol_310, servo_speed),
                        ]:
                            last_lid_source = "template"
                            p_cur = list(indy.get_robot_data()["p"])
                            if abs(p_cur[2] - z_lvl) > 2.0:
                                indy.movel(ttarget=[p_cur[0], p_cur[1], z_lvl, rx, ry, rz_place], vel_ratio=max(15, servo_speed), acc_ratio=ACC_RATIO)
                                self._wait_motion(indy)
                            for it in range(1, max_it + 1):
                                p_now = list(indy.get_robot_data()["p"])
                                n_samples = 3 if it >= 2 else 1
                                step_spd = spd if it == 1 else max(10, spd // 2)
                                valid_samples: list[tuple[dict[str, Any], np.ndarray]] = []
                                last_frame: np.ndarray | None = None
                                last_res: dict[str, Any] | None = None
                                for _ in range(n_samples):
                                    fs, _ = self.grab_fresh()
                                    rs = self.assets.measure_place_xy(
                                        cv2.cvtColor(fs, cv2.COLOR_BGR2GRAY),
                                        p_now[2],
                                        wide=True,
                                        profile=cycle_profile,
                                        img_bgr=fs,
                                        bg_gray=self._place_bg_gray,
                                    )
                                    last_frame = fs
                                    last_res = rs
                                    if rs.get("ok"):
                                        valid_samples.append((rs, fs))
                                if valid_samples:
                                    frame_s = valid_samples[-1][1]
                                    res = dict(valid_samples[-1][0])
                                    if len(valid_samples) > 1:
                                        res["corr_xy_mm"] = [
                                            round(float(np.median([s[0]["corr_xy_mm"][0] for s in valid_samples])), 3),
                                            round(float(np.median([s[0]["corr_xy_mm"][1] for s in valid_samples])), 3),
                                        ]
                                        err_samples = [s[0].get("err_px") for s in valid_samples if s[0].get("err_px")]
                                        if len(err_samples) == len(valid_samples):
                                            res["err_px"] = [
                                                round(float(np.median([ep[0] for ep in err_samples])), 3),
                                                round(float(np.median([ep[1] for ep in err_samples])), 3),
                                            ]
                                else:
                                    frame_s = last_frame
                                    res = last_res or {"ok": False, "reason": "No frame"}
                                self.incidents.add_frame(f"servo_a{attempt}_z{int(z_lvl)}_{it}", self.latest_hud_bgr if self.latest_hud_bgr is not None else frame_s)
                                if not res.get("ok"):
                                    err_code = 1
                                    self.incidents.add_event("PLACE_SERVO", {
                                        "attempt": attempt, "z_lvl": z_lvl, "it": it, "p": p_now,
                                        "housing_corr": res.get("housing_corr"), "lid_corr": res.get("lid_corr"),
                                        "reason": res.get("reason"),
                                    })
                                    raise RuntimeError(f"PLACE 서보 인식 실패: {res}")

                                dx_mm, dy_mm = res["corr_xy_mm"]
                                err_mag = math.hypot(dx_mm, dy_mm)
                                last_err_mag = err_mag
                                if init_err_xy is None and abs(z_lvl - PLACE_SERVO_Z_MM) < 2.0 and it == 1:
                                    init_err_xy = (dx_mm, dy_mm)
                                if z_drift_px is None and abs(z_lvl - 288.0) < 2.0 and it == 1 and res.get("err_px"):
                                    z_drift_px = (float(res["err_px"][0]), float(res["err_px"][1]))

                                cdx = max(-30.0, min(30.0, dx_mm))
                                cdy = max(-30.0, min(30.0, dy_mm))
                                next_x = p_now[0] + cdx
                                next_y = p_now[1] + cdy
                                cum_mag = math.hypot(next_x - px_h, next_y - py_h)
                                clamp_hit = cum_mag > 85.0 or abs(dx_mm) > 30.0 or abs(dy_mm) > 30.0
                                if cum_mag > 85.0:
                                    scale_c = 85.0 / cum_mag
                                    next_x = px_h + (next_x - px_h) * scale_c
                                    next_y = py_h + (next_y - py_h) * scale_c

                                last_lid_source = str(res.get("lid_source", "template"))
                                self.incidents.add_event("PLACE_SERVO", {
                                    "attempt": attempt, "z_lvl": z_lvl, "it": it, "p": p_now,
                                    "housing_corr": res.get("housing_corr"), "lid_corr": res.get("lid_corr"),
                                    "lid_match_deg": res.get("lid_match_deg", 0),
                                    "lid_source": last_lid_source,
                                    "err_px": res.get("err_px"), "corr_xy_mm": [dx_mm, dy_mm],
                                    "move_mm": [round(next_x - p_now[0], 2), round(next_y - p_now[1], 2)],
                                    "clamp_hit": clamp_hit,
                                })
                                match_deg = int(res.get("lid_match_deg", 0) or 0)
                                deg_txt = f" deg={match_deg:+d}°" if match_deg != 0 else ""
                                src_txt = f" src={last_lid_source}" if last_lid_source != "template" else ""
                                self.log(f"[XY서보 Z={int(z_lvl)} #{it}] err=({dx_mm:+.2f}, {dy_mm:+.2f})mm corr=({res.get('lid_corr')}){deg_txt}{src_txt}")
                                if err_mag <= tol:
                                    break
                                next_p = [next_x, next_y, p_now[2], rx, ry, rz_place]
                                ik_s = indy.inverse_kin(next_p, indy.get_robot_data()["q"])
                                if ik_s.get("response", {}).get("code") != "0":
                                    raise RuntimeError("PLACE 서보 보정 IK 실패")
                                indy.movel(ttarget=next_p, vel_ratio=step_spd, acc_ratio=ACC_RATIO)
                                self._wait_motion(indy)

                        conv_limit = 2.5 if last_lid_source == "fg_blob" else 1.5
                        if last_err_mag > conv_limit:
                            err_code = 1
                            raise RuntimeError(f"PLACE 서보 미수렴 (잔여 오차 {last_err_mag:.2f}mm > {conv_limit:.1f}mm)")

                        cur_stage = "SEAT_PRESS"
                        p_word("D251", 5)
                        p_word("D252", 1)
                        self._set_stage(5, "SEAT_PRESS", f"스프링 저속 안착 ({cycle_profile.upper()}, Z={pb['release_z_mm']}, vel={eff_press_spd}%)")
                        p2 = list(indy.get_robot_data()["p"])
                        sox, soy = pb["tuning"].data.get("seat_offset_mm", [0.0, 0.0])
                        nudge_x, nudge_y = [(0.0, 0.0), (0.0, -1.2), (0.0, 1.2), (-1.2, 0.0), (1.2, 0.0)][min(attempt, 4)]
                        total_ox = max(-6.0, min(6.0, float(sox) + nudge_x))
                        total_oy = max(-6.0, min(6.0, float(soy) + nudge_y))
                        seat_x = p2[0] + total_ox
                        seat_y = p2[1] + total_oy
                        final_place_xy = (float(seat_x), float(seat_y))
                        pre_s, _ = self.grab_fresh()
                        self.incidents.add_frame("pre_seat", self.latest_hud_bgr if self.latest_hud_bgr is not None else pre_s)
                        self.incidents.add_event("SEAT_PRESS", {
                            "attempt": attempt,
                            "p": p2,
                            "vel": eff_press_spd,
                            "seat_offset_mm": [round(float(sox), 2), round(float(soy), 2)],
                            "nudge_mm": [nudge_x, nudge_y],
                        })

                        if abs(total_ox) > 1e-6 or abs(total_oy) > 1e-6:
                            self.log(
                                f"[안착보정] 오프셋=({float(sox):+.2f}, {float(soy):+.2f}) + 재시도=({nudge_x:+.2f}, {nudge_y:+.2f})mm → 최종=({total_ox:+.2f}, {total_oy:+.2f})mm"
                            )
                            indy.movel(ttarget=[seat_x, seat_y, p2[2], rx, ry, rz_place], vel_ratio=max(8, eff_press_spd * 2), acc_ratio=ACC_RATIO)
                            self._wait_motion(indy)
                        rel_z = float(pb["release_z_mm"])
                        if p2[2] > 294.0 and rel_z < 292.0:
                            indy.movel(ttarget=[seat_x, seat_y, 292.0, rx, ry, rz_place], vel_ratio=max(12, servo_speed // 2), acc_ratio=ACC_RATIO)
                            self._wait_motion(indy)
                        indy.movel(ttarget=[seat_x, seat_y, rel_z, rx, ry, rz_place], vel_ratio=eff_press_spd, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                        p_word("D252", 2)
                        self.log("[안착] 하우징 4코너 자석·스프링 안착 완료")
                        break

                    except Exception as place_exc:
                        if self._abort_event.is_set():
                            raise
                        err_code = 1 if err_code == 9 else err_code
                        fault_op = -1
                        fault_p = [0.0] * 6
                        try:
                            d_f = indy.get_robot_data()
                            fault_op = int(d_f.get("op_state", -1))
                            fault_p = [round(float(v), 2) for v in d_f.get("p", [0.0] * 6)]
                        except Exception:
                            pass
                        self.incidents.add_event("FAULT", {"stage_err": cur_stage, "attempt": attempt, "op_state": fault_op, "p": fault_p, "err": str(place_exc)})
                        try:
                            f_err, _ = self.grab_fresh(timeout=0.8)
                            self.incidents.add_frame("on_fault", self.latest_hud_bgr if self.latest_hud_bgr is not None else f_err)
                        except Exception:
                            pass
                        inc_info = self.incidents.save_incident(f"{cur_stage}_{fault_op}", {"attempt": attempt, "station": tgt["station"]})
                        self.log(f"[블랙박스] 진단 리포트 저장: {inc_info['id']} ({inc_info['category']})", "WARN")

                        with self._lock:
                            emg_now = bool(self.plc_state.get("M300", 0))
                        if emg_now:
                            raise RuntimeError(f"비상정지(M300) 중 오류: {place_exc}")

                        if from_plc and err_policy == "pass_through" and (time.time() - t_start) >= 18.0:
                            self.log("[복구] PLC 30초 타임아웃(T14) 임박 → 재시도 생략 후 즉시 안전 복귀·통과 처리", "WARN")
                            raise RuntimeError(f"T14 보호 즉시 통과: {place_exc}")

                        st_rec = self._recover_and_lift_safe(indy, speed)
                        lid_visible = False
                        if st_rec == 5 and holding_lid:
                            try:
                                indy.movel(ttarget=place_hover, vel_ratio=min(25, speed), acc_ratio=ACC_RATIO)
                                self._wait_motion(indy)
                                f_chk, _ = self.grab_fresh(timeout=1.5)
                                gray_chk = cv2.cvtColor(f_chk, cv2.COLOR_BGR2GRAY)
                                chk_res = self.assets.measure_place_xy(
                                    gray_chk,
                                    PLACE_SERVO_Z_MM,
                                    wide=True,
                                    profile=cycle_profile,
                                    img_bgr=f_chk,
                                    bg_gray=self._place_bg_gray,
                                )
                                if chk_res.get("ok"):
                                    lid_visible = True
                                else:
                                    lid_visible, _ = self.assets.check_lid_visible_at_hover(
                                        gray_chk,
                                        cycle_profile,
                                        img_bgr=f_chk,
                                        bg_gray=self._place_bg_gray,
                                    )
                            except Exception:
                                lid_visible = False

                        action = evaluate_place_recovery_action(
                            attempt=attempt,
                            max_retries=max_retries,
                            op_state=st_rec if st_rec == 5 else fault_op,
                            holding_lid=holding_lid,
                            lid_visible_at_hover=lid_visible,
                            emg_active=emg_now,
                        )
                        if action == "retry":
                            attempt += 1
                            self.log(f"[복구] 그리퍼 유지 · 재접근 재시도 ({attempt}/{max_retries})", "WARN")
                            continue
                        if action == "abort_drop":
                            holding_lid = False
                            p_word("D253", 0)
                            raise RuntimeError(f"뚜껑 낙하/분실 감지 ({place_exc}) → 안전 HOME 복귀")
                        raise RuntimeError(f"PLACE 재시도 초과 ({attempt}/{max_retries}): {place_exc}")

                p_word("D251", 6)
                self._set_stage(6, "RELEASE_HOME", "그리퍼 개방 · HOME 복귀")
                self._set_gripper(indy, close=False)
                holding_lid = False
                p_word("D253", 0)
                indy.movel(ttarget=[seat_x, seat_y, Z_SAFE, rx, ry, rz_place], vel_ratio=speed, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                indy.movej(jtarget=home_j, vel_ratio=speed, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)

                # Update bounded online self-tuning store after verified clean placement
                try:
                    pb["tuning"].record_place_success(
                        station=tgt["station"],
                        init_err_xy=None,  # Do not feed PLACE Z=310 hover error back into PICK station_offsets_mm
                        z_drift_px=z_drift_px,
                        dz_mm=-22.0,
                        final_place_xy=final_place_xy,
                        seat_nudge_mm=(nudge_x, nudge_y),
                        auto_apply=auto_tune,
                    )
                except Exception as tune_exc:
                    self.log(f"[파인튜닝] 갱신 생략: {tune_exc}", "WARN")

                if from_plc:
                    p_word("D421", 1)
                    p_bit("M422", False)
                    p_bit("M423", True)
                    with self._lock:
                        self.plc_cycles += 1
                    self.log("[PLC] 결과 D421=1, DONE(M423=1) 송신 · PLC D710 이송 확인 대기")
                    self._wait_plc_done_ack(min_hold_s=0.6, timeout_s=15.0)
                    p_bit("M423", False)
                    p_word("D251", 0)

                dt_total = round(time.time() - t_start, 2)
                with self._lock:
                    self.last_cycle_s = dt_total
                self.log(f"[완료] 전체 1사이클 성공 ({dt_total}초)")
                self._set_stage(0, "IDLE", f"대기 · 직전 사이클 성공 ({dt_total}초)")
        except Exception as exc:
            with self._lock:
                emg_active = bool(self.plc_state.get("M300", 0))
            aborted = self._abort_event.is_set()
            passed_through = False
            fast_pass = bool(
                from_plc and err_policy == "pass_through" and (not dry_run) and (not emg_active) and (not aborted)
            )
            if fast_pass and indy is not None and home_j is not None:
                self._set_stage(6, "RELEASE_HOME", "오류 후 컨베이어 즉시 이탈 · 통과 처리 중")
                recovered_home = self._safe_home_after_fault(indy, home_j, speed)
                try:
                    outcome = decide_plc_error_outcome(err_policy, False, recovered_home, err_code)
                    p_word("D420", outcome["D420"])
                    p_word("D421", outcome["D421"])
                    p_bit("M422", bool(outcome["M422"]))
                    p_bit("M424", bool(outcome["M424"]))
                    if outcome["M423"]:
                        passed_through = True
                        p_bit("M423", True)
                        self.log(f"[PLC] 복구 불가 오류 → 라인 무정지 V2 즉시 통과 송신 (D420=0, D421=2, M423=1, 원인코드={err_code})", "WARN")
                        self._wait_plc_done_ack(min_hold_s=0.6, timeout_s=15.0)
                        p_bit("M423", False)
                        p_word("D251", 0)
                except Exception:
                    pass
                if holding_lid and recovered_home:
                    self._set_stage(6, "RELEASE_HOME", "미안착 뚜껑 반환 중 (제자리/박스 중앙)")
                    cands = build_lid_return_candidates(
                        tgt_station, pick_at, self.assets.hdata,
                        self.assets.place_rx, self.assets.place_ry, self.assets.place_rz,
                    )
                    if cands and self._return_lid_safely(indy, cands, home_j, speed):
                        holding_lid = False
                        p_word("D253", 0)
                    self._safe_home_after_fault(indy, home_j, speed)
            else:
                if (not dry_run) and (not emg_active) and (not aborted) and (indy is not None) and (home_j is not None):
                    if holding_lid:
                        self._set_stage(6, "RELEASE_HOME", "미안착 뚜껑 반환 중 (제자리/박스 중앙)")
                        cands = build_lid_return_candidates(
                            tgt_station, pick_at, self.assets.hdata,
                            self.assets.place_rx, self.assets.place_ry, self.assets.place_rz,
                        )
                        if cands and self._return_lid_safely(indy, cands, home_j, speed):
                            holding_lid = False
                            p_word("D253", 0)
                    self._set_stage(6, "RELEASE_HOME", "오류 후 안전 HOME 복귀 중")
                    recovered_home = self._safe_home_after_fault(indy, home_j, speed)

                if from_plc:
                    try:
                        outcome = decide_plc_error_outcome(err_policy, emg_active or aborted, recovered_home, err_code)
                        p_word("D420", outcome["D420"])
                        p_word("D421", outcome["D421"])
                        p_bit("M422", bool(outcome["M422"]))
                        p_bit("M424", bool(outcome["M424"]))
                        if outcome["M423"]:
                            passed_through = True
                            p_bit("M423", True)
                            self.log(f"[PLC] 복구 불가 오류 → 라인 무정지 V2 통과 송신 (D420=0, D421=2, M423=1, 원인코드={err_code})", "WARN")
                            self._wait_plc_done_ack(min_hold_s=0.6, timeout_s=15.0)
                            p_bit("M423", False)
                            p_word("D251", 0)
                    except Exception:
                        pass
            with self._lock:
                self.last_error = str(exc)
            self.log(f"[오류] {exc}", "ERR")
            if passed_through:
                self._set_stage(0, "IDLE", f"대기 · 직전 팩 V2 통과 처리 ({exc})")
            else:
                self._set_stage(0, "ERROR", f"오류 정지: {exc}")
        finally:
            if from_plc:
                try:
                    p_bit("M422", False)
                except Exception:
                    pass
            with self._lock:
                self.active_cycle_profile = None
                self.cycle_running = False

    def stop_robot(self) -> dict[str, Any]:
        self._abort_event.set()
        indy = IndyDCP3(ROBOT_IP)
        res = indy.stop_motion()
        self.log("긴급 정지(stop_motion) 명령 전송", "WARN")
        return {"ok": True, "res": res}

    def recover_robot(self) -> dict[str, Any]:
        acquired = self._cmd_lock.acquire(timeout=2.0)
        try:
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            st = int(d.get("op_state", -1))
            if st == 6:
                indy.stop_motion()
                time.sleep(0.4)
                st = int(indy.get_robot_data().get("op_state", -1))
            res: Any = None
            if st != 5:
                res = indy.recover()
                deadline = time.time() + 4.0
                while time.time() < deadline:
                    st = int(indy.get_robot_data().get("op_state", -1))
                    if st == 5:
                        break
                    time.sleep(0.15)
            st_name = OP_STATE_NAMES.get(st, f"STATE_{st}")
            self.log(f"로봇 에러 복구(recover) 결과 → op_state={st} ({st_name})")
            return {"ok": True, "op_state": st, "op_state_name": st_name, "res": res}
        finally:
            if acquired:
                self._cmd_lock.release()

    def home_robot(self, speed: int = 25) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 홈 복귀를 시작할 수 없습니다.")
        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            if int(d["op_state"]) != 5:
                raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d['op_state']}")
            self._set_stage(6, "RELEASE_HOME", "안전 수직 상승 · HOME 이동")
            p = list(d["p"])
            if p[2] < Z_SAFE - 5.0:
                indy.movel(ttarget=[p[0], p[1], Z_SAFE, p[3], p[4], p[5]], vel_ratio=min(20, speed), acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
            home_j = list(indy.get_home_pos()["jpos"])
            indy.movej(jtarget=home_j, vel_ratio=speed, acc_ratio=ACC_RATIO)
            self._wait_motion(indy)
            self._set_stage(0, "IDLE", "대기 (HOME)")
            self.log("안전 HOME 복귀 완료")
            return {"ok": True}

    def reset_camera(self) -> dict[str, Any]:
        self._cam_reset_req.set()
        self.log("RealSense D435 스트림 재연결 요청", "WARN")
        return {"ok": True}

    def set_gripper_manual(self, close: bool) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 수동 그리퍼를 조작할 수 없습니다.")
        with self._cmd_lock:
            indy = IndyDCP3(ROBOT_IP)
            self._set_gripper(indy, close=close)
        do_lbl = "DO.1 (닫힘)" if close else "DO.0 (열림)"
        self.log(f"[수동 그리퍼] {do_lbl} 명령 완료")
        return {"ok": True, "closed": bool(close), "do": "DO.1" if close else "DO.0"}

    def set_policy(
        self,
        error_policy: str | None = None,
        max_retries: int | None = None,
        auto_tune: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if error_policy is not None:
                if error_policy not in ("pass_through", "halt"):
                    raise ValueError(f"허용되지 않는 error_policy: {error_policy}")
                self.error_policy = error_policy
            if max_retries is not None:
                self.max_retries = max(0, min(5, int(max_retries)))
            if auto_tune is not None:
                self.auto_tune = bool(auto_tune)
            out = {"error_policy": self.error_policy, "max_retries": self.max_retries, "auto_tune": self.auto_tune}
        self.log(f"[정책] error_policy={out['error_policy']}, retries={out['max_retries']}, auto_tune={out['auto_tune']}")
        return {"ok": True, **out}

    def capture_dataset_sample(self) -> dict[str, Any]:
        with self._frame_cond:
            if self.latest_bgr is None:
                raise RuntimeError("저장할 카메라 프레임이 아직 없습니다.")
            bgr = self.latest_bgr.copy()
            depth = self.latest_depth_mm.copy() if self.latest_depth_mm is not None else None
            lids = list(self.last_lids)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        img_path = self.dataset_dir / f"r2_{ts}.jpg"
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not ok:
            raise RuntimeError("JPEG 인코딩 실패")
        img_path.write_bytes(buf.tobytes())
        depth_name = None
        if depth is not None:
            dp = self.dataset_dir / f"r2_{ts}_depth.npy"
            np.save(str(dp), depth.astype(np.float32))
            depth_name = dp.name
        meta_path = self.dataset_dir / f"r2_{ts}.json"
        meta_path.write_text(json.dumps({"ts": ts, "lids": lids, "depth_file": depth_name}, ensure_ascii=False, indent=2), encoding="utf-8")
        cnt = self._dataset_count()
        self.log(f"[데이터셋] 학습 스냅샷 저장: {img_path.name} (누적 {cnt}장)")
        return {"ok": True, "file": img_path.name, "has_depth": depth_name is not None, "count": cnt}

    def capture_lid_template(self) -> dict[str, Any]:
        with self._frame_cond:
            if self.latest_top_flat is None:
                raise RuntimeError("검출된 뚜껑 윗면 패치가 없습니다. 먼저 뚜껑 1개를 정방향(TOP)으로 놓아주세요.")
            patch = self.latest_top_flat.copy()
        out_path = R2_CFG_DIR / "tpl_lid_top_ref.png"
        ok, buf = cv2.imencode(".png", patch)
        if not ok:
            raise RuntimeError("템플릿 PNG 인코딩 실패")
        out_path.write_bytes(buf.tobytes())
        self.assets.reload_top_template()
        self.log("[비전] 정방향 기준 뚜껑 템플릿(tpl_lid_top_ref.png) 저장 완료 → 4방향 NCC 활성화")
        return {"ok": True, "file": out_path.name}

    def rollback_tuning(self) -> dict[str, Any]:
        res = self.assets.tuning.rollback()
        self.log("[파인튜닝] 모든 자동 보정 값을 초기 캘리브레이션으로 롤백 완료", "WARN")
        return {"ok": True, **res}

    def nudge_seat_offset(self, dx_mm: float = 0.0, dy_mm: float = 0.0, reset: bool = False) -> dict[str, Any]:
        with self._lock:
            res = self.assets.tuning.nudge_seat_offset(dx_mm=dx_mm, dy_mm=dy_mm, reset=reset)
        so = res.get("seat_offset_mm", [0.0, 0.0])
        self.log(f"[미세보정] 안착 오프셋: XY=({float(so[0]):+.2f}, {float(so[1]):+.2f})mm")
        return {"ok": True, **res}

    def teach_station(self, station: str) -> dict[str, Any]:
        if station not in ("S1_BL", "S2_BR", "S3_FR", "S4_FL"):
            raise ValueError(f"허용되지 않는 스테이션: {station}")
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 스테이션 좌표를 저장할 수 없습니다.")
        with self._cmd_lock:
            indy = IndyDCP3(ROBOT_IP)
            p = list(indy.get_robot_data()["p"])
        xy = [round(float(p[0]), 2), round(float(p[1]), 2)]
        z_val = round(float(p[2]), 2)
        with self._lock:
            self.assets.hdata.setdefault("station_fixed_xy_mm", {})[station] = xy
            (self.assets.hdata.get("station_offsets_mm") or {}).pop(station, None)
            (R2_CFG_DIR / "r2_homography_rs.json").write_text(
                json.dumps(self.assets.hdata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tun = self.assets.tuning
            (tun.data.get("station_offsets_mm") or {}).pop(station, None)
            (tun.data.get("station_samples") or {}).pop(station, None)
            tun._save()
        self.log(f"[티칭] {station} 고정 픽업 XY 저장 완료: ({xy[0]}, {xy[1]}) (현재 Z={z_val})")
        return {"ok": True, "station": station, "xy": xy, "z": z_val}

    def teach_place(self) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 PLACE 기준을 저장할 수 없습니다.")
        with self._cmd_lock:
            indy = IndyDCP3(ROBOT_IP)
            rd = indy.get_robot_data()
            p = list(rd["p"])
            q = list(rd["q"])
        curr_z = float(p[2])
        if curr_z > 335.0:
            raise RuntimeError(f"로봇이 너무 높습니다 (Z={curr_z:.1f}mm). 뚜껑을 잡은 채 하우징에 맞춘 위치(또는 바로 위 10~20mm)에서 저장해 주세요.")
        frame, _ = self.grab_fresh()
        res = self.assets.measure_place_xy(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), curr_z, wide=True)
        if not res.get("ok"):
            raise RuntimeError(f"하우징/뚜껑 동시 인식 실패: {res.get('reason', res)}")
        orig_u, orig_v = res["housing_tpl_origin"]
        lid_u, lid_v = res["lid_px"]
        du_dz, dv_dz = self.assets.tuning.effective_du_dv()
        new_seat_z = round(curr_z, 2) if curr_z <= 280.0 else self.assets.seat_z_mm
        dz_total = (curr_z - new_seat_z) + LID_H_MM
        off_u = round(float(lid_u) - du_dz * dz_total - float(orig_u), 2)
        off_v = round(float(lid_v) - dv_dz * dz_total - float(orig_v), 2)
        new_xy = [round(float(p[0]), 2), round(float(p[1]), 2)]
        with self._lock:
            self.assets.place_p = [round(float(v), 5) for v in p]
            self.assets.place_q = [round(float(v), 5) for v in q]
            self.assets.place_xy = list(new_xy)
            self.assets.seat_z_mm = new_seat_z
            self.assets.housing_tpl_to_4mag = (off_u, off_v)
            self.assets.place_rx, self.assets.place_ry, self.assets.place_rz = (
                self.assets.place_p[3], self.assets.place_p[4], self.assets.place_p[5]
            )
            self.assets.place_data.update({
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "p": self.assets.place_p,
                "q": self.assets.place_q,
                "place_xy": new_xy,
                "seat_z_mm": new_seat_z,
                "housing_tpl_to_4mag": [off_u, off_v],
            })
            (R2_CFG_DIR / "r2_place_pose.json").write_text(
                json.dumps(self.assets.place_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tun = self.assets.tuning
            tun.base_place_xy = list(new_xy)
            tun.data["place_xy_delta_mm"] = [0.0, 0.0]
            tun.data["seat_offset_mm"] = [0.0, 0.0]
            tun.data["place_base_sig"] = f"{new_xy[0]:.2f},{new_xy[1]:.2f}|{off_u:.2f},{off_v:.2f}"
            tun._save()
        self.log(f"[티칭] PLACE 기준 저장 완료: XY={new_xy}, seat_Z={new_seat_z}, offset=({off_u}, {off_v})px")
        return {"ok": True, "xy": new_xy, "seat_z_mm": new_seat_z, "housing_tpl_to_4mag": [off_u, off_v]}

    def reload_model(self) -> dict[str, Any]:
        ok = self.assets.onnx_det.reload()
        self.log(
            f"[AI모델] {'YOLO11n-pose ONNX 로드 완료 (' + self.assets.onnx_det.backend + ')' if ok else 'ONNX 모델 없음 → OpenCV 모드 유지'}"
        )
        return {"ok": ok, "available": self.assets.onnx_det.available, "backend": self.assets.onnx_det.backend}

    def _apply_fitted_place(self, fit: dict[str, Any], profile: str = "4cell") -> None:
        off_u, off_v = float(fit["housing_tpl_to_4mag"][0]), float(fit["housing_tpl_to_4mag"][1])
        new_xy = [round(float(fit["place_xy"][0]), 2), round(float(fit["place_xy"][1]), 2)]
        new_seat_z = round(float(fit["seat_z_mm"]), 2)
        new_j = fit["j_inv_place"]
        with self._lock:
            if profile == "6cell":
                self.assets.p6["housing_tpl_to_4mag"] = (off_u, off_v)
                self.assets.p6["place_xy"] = list(new_xy)
                self.assets.p6["seat_z_mm"] = new_seat_z
                keep_rel_z = float(self.assets.p6["place_data"]["release_z_mm"]) if "release_z_mm" in self.assets.p6["place_data"] else max(new_seat_z, float(self.assets.p6["release_z_mm"]))
                self.assets.p6["release_z_mm"] = keep_rel_z
                self.assets.p6["j_inv_place"] = np.array(new_j, dtype=np.float64)
                self.assets.p6["ready"] = True
                self.assets.p6["place_data"].update({
                    "profile": "6cell",
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "housing_tpl_to_4mag": [off_u, off_v],
                    "place_xy": new_xy,
                    "seat_z_mm": new_seat_z,
                    "release_z_mm": keep_rel_z,
                    "j_inv_place": new_j,
                })
                R2_PROFILE_6CELL_DIR.mkdir(parents=True, exist_ok=True)
                (R2_PROFILE_6CELL_DIR / "r2_place_pose.json").write_text(
                    json.dumps(self.assets.p6["place_data"], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                tun = self.assets.p6["tuning"]
                if tun is not None:
                    tun.base_place_xy = list(new_xy)
                    tun.sync_place_base(f"{new_xy[0]:.2f},{new_xy[1]:.2f}|{off_u:.2f},{off_v:.2f}")
                return
            self.assets.housing_tpl_to_4mag = (off_u, off_v)
            self.assets.place_xy = list(new_xy)
            self.assets.seat_z_mm = new_seat_z
            keep_rel_z = float(self.assets.place_data["release_z_mm"]) if "release_z_mm" in self.assets.place_data else max(new_seat_z, self.assets.release_z_mm)
            self.assets.release_z_mm = keep_rel_z
            self.assets.j_inv_place = np.array(new_j, dtype=np.float64)
            self.assets.place_data.update({
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "housing_tpl_to_4mag": [off_u, off_v],
                "place_xy": new_xy,
                "seat_z_mm": new_seat_z,
                "release_z_mm": keep_rel_z,
                "j_inv_place": new_j,
            })
            (R2_CFG_DIR / "r2_place_pose.json").write_text(
                json.dumps(self.assets.place_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tun = self.assets.tuning
            tun.base_place_xy = list(new_xy)
            tun.sync_place_base(f"{new_xy[0]:.2f},{new_xy[1]:.2f}|{off_u:.2f},{off_v:.2f}")

    def learn_pick_probe(self, hover_z: float = 315.0, speed: int = 25) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 학습 센터를 시작할 수 없습니다.")
        hz = max(305.0, min(335.0, float(hover_z)))
        spd = max(10, min(50, int(speed)))
        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            if int(d["op_state"]) != 5:
                raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d['op_state']}")
            self._set_gripper(indy, close=False)
            p_cur = list(d["p"])
            home_j = list(indy.get_home_pos()["jpos"])
            if p_cur[2] < Z_SAFE - 5.0:
                indy.movel(ttarget=[p_cur[0], p_cur[1], Z_SAFE, p_cur[3], p_cur[4], p_cur[5]], vel_ratio=min(20, spd), acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
            if p_cur[2] < 420.0:
                indy.movej(jtarget=home_j, vel_ratio=spd, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                time.sleep(0.25)

            dets, img_probe, _ = self.grab_stable_lids(4)
            self._place_bg_gray = cv2.cvtColor(img_probe, cv2.COLOR_BGR2GRAY)
            if not dets:
                raise RuntimeError("카메라에서 픽업할 뚜껑을 찾지 못했습니다. 박스에 뚜껑을 올려 주세요.")
            det_type = None
            with self._lock:
                p_mode = self.pack_profile_mode
            if p_mode == "auto":
                dp = self.assets.detect_pack_type(img_probe)
                if dp.get("ok"):
                    det_type = str(dp["pack_type"])
            desired_lid = self.resolve_desired_lid_type(det_type)
            matched = select_matching_lids(dets, desired_lid)
            if not matched:
                raise RuntimeError(
                    f"현재 프로파일({desired_lid.upper()})에 맞는 뚜껑을 찾지 못했습니다 (전체 {len(dets)}개 검출)."
                )
            tgt = matched[0]
            tgt_lid_type = str(tgt.get("lid_type", "4cell"))
            lt_tag = "6C" if tgt_lid_type == "6cell" else "4C"
            px, py = float(tgt["robot_xy"][0]), float(tgt["robot_xy"][1])
            rz = float(tgt["target_rz"])
            rx, ry = self.assets.place_rx, self.assets.place_ry
            pick_above = [px, py, Z_SAFE, rx, ry, rz]
            pick_hover = [px, py, hz, rx, ry, rz]

            ik_a = indy.inverse_kin(pick_above, home_j)
            if ik_a.get("response", {}).get("code") != "0":
                raise RuntimeError(f"PICK 상공 IK 실패: {ik_a}")
            ik_h = indy.inverse_kin(pick_hover, list(ik_a["jpos"]))
            if ik_h.get("response", {}).get("code") != "0":
                raise RuntimeError(f"PICK 호버 IK 실패: {ik_h}")

            self._set_stage(2, "LEARN_PICK", f"학습 센터(PICK): {tgt['station']}[{lt_tag}] 상공(Z={hz:.0f}) 이동 중")
            indy.movej(jtarget=list(ik_a["jpos"]), vel_ratio=spd, acc_ratio=ACC_RATIO)
            self._wait_motion(indy)
            indy.movel(ttarget=pick_hover, vel_ratio=max(12, spd // 2), acc_ratio=ACC_RATIO)
            self._wait_motion(indy)

            sess = {
                "mode": "pick",
                "station": str(tgt["station"]),
                "lid_type": tgt_lid_type,
                "raw_xy": list(tgt.get("raw_robot_xy", tgt["robot_xy"])),
                "base_xy": list(tgt.get("base_robot_xy", tgt["robot_xy"])),
                "pred_xy": [round(px, 2), round(py, 2)],
                "target_rz": round(rz, 2),
                "pick_z_mm": float(tgt.get("pick_z_mm", PICK_Z_MM)),
                "hover_z": hz,
                "origin_p": [round(v, 2) for v in pick_hover],
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
            with self._lock:
                self.learn_session = sess
            self._set_stage(2, "LEARN_PICK", f"학습 센터(PICK): {tgt['station']}[{lt_tag}] 상공(Z={hz:.0f}) 확인 대기")
        self.log(f"[학습센터] PICK 상공 이동 완료: {sess['station']}[{lt_tag}] XY=({px:.2f}, {py:.2f}) Z={hz:.0f} rz={rz:.1f}° — 맞는지 확인해 주세요")
        return {"ok": True, "session": sess}

    def learn_place_probe(self, hover_z: float = PLACE_SERVO_Z_MM, speed: int = 25, servo_speed: int = 18) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 학습 센터를 시작할 수 없습니다.")
        hz = max(288.0, min(345.0, float(hover_z)))
        spd = max(10, min(50, int(speed)))
        s_spd = max(8, min(30, int(servo_speed)))
        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            if int(d["op_state"]) != 5:
                raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d['op_state']}")
            p_cur = list(d["p"])
            if p_cur[2] < Z_SAFE - 5.0:
                indy.movel(ttarget=[p_cur[0], p_cur[1], Z_SAFE, p_cur[3], p_cur[4], p_cur[5]], vel_ratio=min(20, spd), acc_ratio=ACC_RATIO)
                self._wait_motion(indy)

            active_prof = self.resolve_effective_profile()
            pb = self.assets.get_place_bundle(active_prof)
            rx, ry, rz_place = self.assets.place_rx, self.assets.place_ry, self.assets.place_rz
            px_h, py_h = pb["tuning"].effective_place_xy()
            place_above = [px_h, py_h, Z_SAFE, rx, ry, rz_place]
            place_hover = [px_h, py_h, hz, rx, ry, rz_place]
            ik_a = indy.inverse_kin(place_above, self.assets.place_q)
            if ik_a.get("response", {}).get("code") != "0":
                raise RuntimeError(f"PLACE 상공 IK 실패: {ik_a}")
            ik_h = indy.inverse_kin(place_hover, list(ik_a["jpos"]))
            if ik_h.get("response", {}).get("code") != "0":
                raise RuntimeError(f"PLACE 호버 IK 실패: {ik_h}")

            self._set_stage(4, "LEARN_PLACE", f"학습 센터(PLACE {active_prof.upper()}): 하우징 위 Z={hz:.0f} 안전 접근 중")
            indy.movej(jtarget=list(ik_a["jpos"]), vel_ratio=spd, acc_ratio=ACC_RATIO)
            self._wait_motion(indy)
            indy.movel(ttarget=place_hover, vel_ratio=spd, acc_ratio=ACC_RATIO)
            self._wait_motion(indy)

            res_last: dict[str, Any] | None = None
            vision_pending = False
            last_rs_err: dict[str, Any] | None = None
            for z_lvl, max_it, tol, mv_spd in [(hz, 7, 0.6, s_spd)]:
                pc = list(indy.get_robot_data()["p"])
                if abs(pc[2] - z_lvl) > 2.0:
                    indy.movel(ttarget=[pc[0], pc[1], z_lvl, rx, ry, rz_place], vel_ratio=max(12, s_spd), acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
                for it_idx in range(max_it):
                    p_now = list(indy.get_robot_data()["p"])
                    n_samples = 3 if it_idx >= 1 else 1
                    valids: list[dict[str, Any]] = []
                    last_rs: dict[str, Any] | None = None
                    for _s in range(n_samples):
                        fs, _ = self.grab_fresh()
                        rs = self.assets.measure_place_xy(
                            cv2.cvtColor(fs, cv2.COLOR_BGR2GRAY),
                            p_now[2],
                            wide=True,
                            profile=active_prof,
                            img_bgr=fs,
                            bg_gray=self._place_bg_gray,
                        )
                        last_rs = rs
                        if rs.get("ok"):
                            valids.append(rs)
                    if not valids:
                        if res_last is None:
                            vision_pending = True
                            last_rs_err = last_rs
                            break
                        raise RuntimeError(f"PLACE 서보 인식 실패 (뚜껑을 잡은 상태인지 확인): {last_rs}")
                    res = dict(valids[-1])
                    if len(valids) > 1:
                        res["corr_xy_mm"] = [
                            round(float(np.median([x["corr_xy_mm"][0] for x in valids])), 3),
                            round(float(np.median([x["corr_xy_mm"][1] for x in valids])), 3),
                        ]
                        ox_list = [x["housing_tpl_origin"] for x in valids if x.get("housing_tpl_origin")]
                        lx_list = [x["lid_px"] for x in valids if x.get("lid_px")]
                        if len(ox_list) > 1:
                            res["housing_tpl_origin"] = [
                                round(float(np.median([o[0] for o in ox_list])), 2),
                                round(float(np.median([o[1] for o in ox_list])), 2),
                            ]
                        if len(lx_list) > 1:
                            res["lid_px"] = [
                                round(float(np.median([o[0] for o in lx_list])), 2),
                                round(float(np.median([o[1] for o in lx_list])), 2),
                            ]
                    res_last = res
                    dx_mm, dy_mm = res["corr_xy_mm"]
                    if math.hypot(dx_mm, dy_mm) <= tol:
                        break
                    cdx = max(-30.0, min(30.0, dx_mm))
                    cdy = max(-30.0, min(30.0, dy_mm))
                    next_p = [p_now[0] + cdx, p_now[1] + cdy, p_now[2], rx, ry, rz_place]
                    ik_s = indy.inverse_kin(next_p, indy.get_robot_data()["q"])
                    if ik_s.get("response", {}).get("code") != "0":
                        raise RuntimeError("PLACE 서보 보정 IK 실패")
                    indy.movel(ttarget=next_p, vel_ratio=mv_spd, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)

            if vision_pending or res_last is None:
                sess = {
                    "mode": "place",
                    "profile": active_prof,
                    "vision_pending": True,
                    "hover_z": hz,
                    "curr_z_mm": round(hz, 2),
                    "robot_xy": [round(float(px_h), 2), round(float(py_h), 2)],
                    "pred_xy": [round(float(px_h), 2), round(float(py_h), 2)],
                    "origin_p": [round(float(px_h), 2), round(float(py_h), 2), round(hz, 2), rx, ry, rz_place],
                    "press_ok": False,
                    "started_at": datetime.now().isoformat(timespec="seconds"),
                }
                with self._lock:
                    self.learn_session = sess
                self._set_stage(4, "LEARN_PLACE", f"학습 센터(PLACE {active_prof.upper()}): Z={hz:.0f} 상공 정지 (조그/템플릿 캡처 가능)")
                self.log(f"[학습센터] PLACE Z={hz:.0f} 상공 정지 (비전 기준 미인식: {last_rs_err}) — 조그 또는 '6셀 뚜껑 템플릿 캡처'를 진행해 주세요", "WARN")
                return {"ok": True, "session": sess, "vision_pending": True}

            p_before_so = list(indy.get_robot_data()["p"])
            sox, soy = pb["tuning"].data.get("seat_offset_mm", [0.0, 0.0])
            if abs(float(sox)) > 1e-6 or abs(float(soy)) > 1e-6:
                tgt_so = [p_before_so[0] + float(sox), p_before_so[1] + float(soy), p_before_so[2], rx, ry, rz_place]
                ik_so = indy.inverse_kin(tgt_so, indy.get_robot_data()["q"])
                if ik_so.get("response", {}).get("code") == "0":
                    indy.movel(ttarget=tgt_so, vel_ratio=8, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)

            pred_x = round(float(p_before_so[0]) + float(sox), 2)
            pred_y = round(float(p_before_so[1]) + float(soy), 2)
            sess = {
                "mode": "place",
                "profile": active_prof,
                "vision_pending": False,
                "hover_z": hz,
                "housing_origin_px": list(res_last["housing_tpl_origin"]),
                "lid_px": list(res_last["lid_px"]),
                "curr_z_mm": round(float(p_before_so[2]), 2),
                "robot_xy": [round(float(p_before_so[0]), 2), round(float(p_before_so[1]), 2)],
                "pred_xy": [pred_x, pred_y],
                "origin_p": [pred_x, pred_y, round(float(p_before_so[2]), 2), rx, ry, rz_place],
                "press_ok": False,
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
            with self._lock:
                self.learn_session = sess
            self._set_stage(4, "LEARN_PLACE", f"학습 센터(PLACE {active_prof.upper()}): 하우징 위 Z={hz:.0f} 확인 대기")
        self.log(f"[학습센터] PLACE 서보 정지 완료: XY=({pred_x:.2f}, {pred_y:.2f}) Z={sess['curr_z_mm']:.1f} — 이 XY로 내릴까요?")
        return {"ok": True, "session": sess}

    def learn_jog(self, dx_mm: float = 0.0, dy_mm: float = 0.0, dz_mm: float = 0.0, drz_deg: float = 0.0) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 조그 이동할 수 없습니다.")
            sess = dict(self.learn_session) if self.learn_session else None
        dx = max(-10.0, min(10.0, float(dx_mm)))
        dy = max(-10.0, min(10.0, float(dy_mm)))
        dz = max(-10.0, min(10.0, float(dz_mm)))
        drz = max(-15.0, min(15.0, float(drz_deg)))
        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            if int(d["op_state"]) != 5:
                raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d['op_state']}")
            p = list(d["p"])
            q = list(d["q"])
            target_p = [p[0] + dx, p[1] + dy, p[2] + dz, p[3], p[4], wrap_deg(p[5] + drz)]
            if target_p[2] < 268.0 or target_p[2] > 550.0:
                raise RuntimeError(f"안전 Z 범위(268~550mm)를 벗어납니다: Z={target_p[2]:.1f}mm")
            if sess and isinstance(sess.get("origin_p"), list) and len(sess["origin_p"]) >= 2:
                ox, oy = float(sess["origin_p"][0]), float(sess["origin_p"][1])
                if math.hypot(target_p[0] - ox, target_p[1] - oy) > 45.0:
                    raise RuntimeError("학습 시작 위치에서 XY 누적 이동 한계(45mm)를 초과했습니다.")
            ik = indy.inverse_kin(target_p, q)
            if ik.get("response", {}).get("code") != "0":
                raise RuntimeError(f"조그 IK 실패: {ik}")
            indy.movel(ttarget=target_p, vel_ratio=10, acc_ratio=ACC_RATIO)
            self._wait_motion(indy)
            p_after = [round(float(v), 2) for v in indy.get_robot_data()["p"]]
        self.log(f"[학습조그] d=({dx:+.1f}, {dy:+.1f}, {dz:+.1f}mm, {drz:+.1f}°) → P=({p_after[0]}, {p_after[1]}, {p_after[2]}, rz={p_after[5]})")
        return {"ok": True, "p": p_after}

    def learn_test_action(self, action: str) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 시험 동작을 실행할 수 없습니다.")
            sess = dict(self.learn_session) if self.learn_session else None
        if not sess:
            raise RuntimeError("먼저 1단계(PICK 상공 이동 또는 PLACE 서보 이동)를 시작해 주세요.")
        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            if int(d["op_state"]) != 5:
                raise RuntimeError(f"로봇이 IDLE(5)이 아닙니다: op_state={d['op_state']}")
            p = list(d["p"])
            if action == "pick_descend":
                if sess.get("mode") != "pick":
                    raise RuntimeError("PICK 학습 세션에서만 사용할 수 있습니다.")
                z_tgt = max(272.0, float(sess.get("pick_z_mm", PICK_Z_MM)))
                indy.movel(ttarget=[p[0], p[1], z_tgt, p[3], p[4], p[5]], vel_ratio=8, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                p_after = [round(float(v), 2) for v in indy.get_robot_data()["p"]]
                self.log(f"[학습시험] PICK Z 하강 완료: Z={p_after[2]}mm (그리퍼 열림 유지 — 위치/높이 확인 후 저장)")
                return {"ok": True, "action": action, "p": p_after}
            if action == "pick_grasp":
                if sess.get("mode") != "pick":
                    raise RuntimeError("PICK 학습 세션에서만 사용할 수 있습니다.")
                self._set_gripper(indy, close=True)
                indy.movel(ttarget=[p[0], p[1], Z_SAFE, p[3], p[4], p[5]], vel_ratio=20, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
                p_after = [round(float(v), 2) for v in indy.get_robot_data()["p"]]
                self.log("[학습시험] 뚜껑 파지(DO.1) 및 안전 상승(Z=380) 완료 — 이어서 PLACE 서보 이동 가능")
                return {"ok": True, "action": action, "p": p_after}
            if action == "place_press":
                if sess.get("mode") != "place":
                    raise RuntimeError("PLACE 학습 세션에서만 사용할 수 있습니다.")
                s_prof = str(sess.get("profile") or "4cell")
                pb = self.assets.get_place_bundle(s_prof)
                rx, ry, rz_place = self.assets.place_rx, self.assets.place_ry, self.assets.place_rz
                try:
                    rel_z = float(pb["release_z_mm"])
                    if p[2] > 294.0 and rel_z < 292.0:
                        indy.movel(ttarget=[p[0], p[1], 292.0, rx, ry, rz_place], vel_ratio=10, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    indy.movel(ttarget=[p[0], p[1], rel_z, rx, ry, rz_place], vel_ratio=2, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
                    with self._lock:
                        if self.learn_session:
                            self.learn_session["press_ok"] = True
                    p_after = [round(float(v), 2) for v in indy.get_robot_data()["p"]]
                    self.log(f"[학습시험] 저속 안착(vel=2%) 성공: Z={p_after[2]}mm — 정답 저장 가능")
                    return {"ok": True, "action": action, "seated": True, "p": p_after}
                except Exception as exc:
                    ret_z = max(288.0, min(345.0, float(sess.get("hover_z") or 330.0)))
                    st = self._recover_and_lift_safe(indy, 20)
                    if st == 5:
                        indy.movel(ttarget=[p[0], p[1], ret_z, rx, ry, rz_place], vel_ratio=12, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    raise RuntimeError(f"시험 안착 중 간섭 감지({exc}) → Z={ret_z:.0f} 복귀 완료. XY를 조금 조그한 뒤 다시 시도해 주세요.")
            raise ValueError(f"알 수 없는 시험 동작: {action}")

    def learn_confirm(self, save_z: bool = False, auto_home: bool = True) -> dict[str, Any]:
        with self._lock:
            if self.cycle_running:
                raise RuntimeError("사이클 실행 중에는 정답을 저장할 수 없습니다.")
            sess = dict(self.learn_session) if self.learn_session else None
        if not sess:
            raise RuntimeError("저장할 학습 세션이 없습니다. 먼저 1단계를 실행해 주세요.")

        with self._cmd_lock:
            self._abort_event.clear()
            indy = IndyDCP3(ROBOT_IP)
            d = indy.get_robot_data()
            p = list(d["p"])
            mode = sess.get("mode")
            out: dict[str, Any] = {"ok": True, "mode": mode}

            if mode == "pick":
                true_xy = [round(float(p[0]), 2), round(float(p[1]), 2)]
                true_rz = round(wrap_deg(float(p[5])), 2)
                true_z = round(float(p[2]), 2)
                z_verified = bool(save_z or (270.0 <= true_z <= 306.0))
                res = self.assets.calib.add_pick_sample(
                    station=str(sess["station"]),
                    raw_xy=list(sess["raw_xy"]),
                    base_xy=list(sess["base_xy"]),
                    target_rz=float(sess["target_rz"]),
                    true_xy=true_xy,
                    true_rz=true_rz,
                    true_z=true_z,
                    z_verified=z_verified,
                )
                h_changed = False
                with self._lock:
                    st = str(sess["station"])
                    if st in ("S1_BL", "S2_BR", "S3_FR", "S4_FL"):
                        self.assets.hdata.setdefault("station_fixed_xy_mm", {})[st] = true_xy
                        self.assets.tuning.data.get("station_offsets_mm", {}).pop(st, None)
                        self.assets.tuning._save()
                        h_changed = True
                        if z_verified:
                            self.assets.hdata.setdefault("station_pick_z_mm", {})[st] = round(true_z, 2)
                        if z_verified and res.get("pick_z_station_mm") is not None:
                            self.assets.hdata["pick_z_station_mm"] = float(res["pick_z_station_mm"])
                    elif z_verified and res.get("pick_z_floor_mm") is not None:
                        self.assets.hdata["pick_z_floor_mm"] = float(res["pick_z_floor_mm"])
                        h_changed = True
                    if h_changed:
                        (R2_CFG_DIR / "r2_homography_rs.json").write_text(
                            json.dumps(self.assets.hdata, ensure_ascii=False, indent=2),
                            encoding="utf-8",
                        )
                out["calib"] = res
                self.log(
                    f"[학습완료] PICK {sess['station']} 저장: true=({true_xy[0]}, {true_xy[1]}) Z={true_z} "
                    f"(모델={res['pick_model_mode']}, CENTER={res['pick_center_count']}개, LOO={res['pick_loo_rmse_mm']}mm)"
                )
            elif mode == "place":
                if sess.get("vision_pending") or not sess.get("housing_origin_px") or not sess.get("lid_px"):
                    raise RuntimeError("비전 기준이 아직 잡히지 않았습니다. 먼저 뚜껑 템플릿 캡처 후 '1. PLACE 서보 이동'을 다시 눌러 주세요.")
                s_prof = str(sess.get("profile") or "4cell")
                pb = self.assets.get_place_bundle(s_prof)
                true_xy = [round(float(p[0]), 2), round(float(p[1]), 2)]
                true_z = round(float(p[2]), 2)
                z_verified = bool(save_z or (268.0 <= true_z <= 278.0))
                res = pb["calib"].add_place_sample(
                    housing_origin_px=list(sess["housing_origin_px"]),
                    lid_px=list(sess["lid_px"]),
                    curr_z_mm=float(sess["curr_z_mm"]),
                    robot_xy=list(sess["robot_xy"]),
                    true_xy=true_xy,
                    true_z=true_z,
                    z_verified=z_verified,
                )
                du_dz, dv_dz = pb["tuning"].effective_du_dv()
                fit = pb["calib"].fit_place_params(J_INV_PLACE, du_dz, dv_dz, float(pb["seat_z_mm"]), LID_H_MM)
                if fit.get("ok"):
                    self._apply_fitted_place(fit, profile=s_prof)
                out["profile"] = s_prof
                out["calib"] = res
                out["place_fit"] = fit
                self.log(
                    f"[학습완료] PLACE ({s_prof.upper()}) 저장 ({res['place_count']}개): offset={fit.get('housing_tpl_to_4mag')}, "
                    f"seat_Z={fit.get('seat_z_mm')}, RMSE={fit.get('rmse_mm')}mm"
                )
                if auto_home and int(d.get("op_state", -1)) == 5 and true_z <= max(280.0, float(pb["release_z_mm"]) + 1.0):
                    self._set_gripper(indy, close=False)
            else:
                raise RuntimeError(f"알 수 없는 학습 모드: {mode}")

            with self._lock:
                self.learn_session = None

            if auto_home and int(indy.get_robot_data().get("op_state", -1)) == 5:
                p_cur = list(indy.get_robot_data()["p"])
                if p_cur[2] < Z_SAFE - 5.0:
                    indy.movel(ttarget=[p_cur[0], p_cur[1], Z_SAFE, p_cur[3], p_cur[4], p_cur[5]], vel_ratio=20, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
                home_j = list(indy.get_home_pos()["jpos"])
                indy.movej(jtarget=home_j, vel_ratio=25, acc_ratio=ACC_RATIO)
                self._wait_motion(indy)
            self._set_stage(0, "IDLE", "학습 저장 완료 · 대기")
        return out

    def learn_cancel(self, go_home: bool = True) -> dict[str, Any]:
        with self._lock:
            self.learn_session = None
            running = self.cycle_running
        if go_home and not running:
            with self._cmd_lock:
                self._abort_event.clear()
                indy = IndyDCP3(ROBOT_IP)
                d = indy.get_robot_data()
                if int(d.get("op_state", -1)) == 5:
                    p_cur = list(d["p"])
                    if p_cur[2] < Z_SAFE - 5.0:
                        indy.movel(ttarget=[p_cur[0], p_cur[1], Z_SAFE, p_cur[3], p_cur[4], p_cur[5]], vel_ratio=20, acc_ratio=ACC_RATIO)
                        self._wait_motion(indy)
                    home_j = list(indy.get_home_pos()["jpos"])
                    indy.movej(jtarget=home_j, vel_ratio=25, acc_ratio=ACC_RATIO)
                    self._wait_motion(indy)
                self._set_stage(0, "IDLE", "학습 취소 · 대기")
        self.log("[학습센터] 세션 취소 완료")
        return {"ok": True}

    def learn_delete_sample(self, kind: str, sample_id: str) -> dict[str, Any]:
        active_prof = self.resolve_effective_profile() if kind == "place" else "4cell"
        pb = self.assets.get_place_bundle(active_prof)
        with self._lock:
            res = pb["calib"].delete_sample(kind, sample_id)
        if kind == "place" and res.get("place_count", 0) > 0:
            du_dz, dv_dz = pb["tuning"].effective_du_dv()
            fit = pb["calib"].fit_place_params(J_INV_PLACE, du_dz, dv_dz, float(pb["seat_z_mm"]), LID_H_MM)
            if fit.get("ok"):
                self._apply_fitted_place(fit, profile=active_prof)
        self.log(f"[학습센터] 샘플 삭제 완료: {active_prof}/{kind}/{sample_id}", "WARN")
        return {"ok": True, "profile": active_prof, **res}

    def learn_set_enabled(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            res = self.assets.calib.set_enabled(enabled)
        self.log(f"[학습센터] PICK 잔차 모델 {'ON' if enabled else 'OFF'}")
        return {"ok": True, **res}

    def set_z_heights(
        self,
        station_pick_z_mm: dict[str, float] | None = None,
        pick_z_floor_mm: float | None = None,
        release_z_mm: float | None = None,
    ) -> dict[str, Any]:
        h_changed = False
        p_changed = False
        with self._lock:
            if station_pick_z_mm:
                st_map = self.assets.hdata.setdefault("station_pick_z_mm", {})
                for k, v in station_pick_z_mm.items():
                    if k in ("S1_BL", "S2_BR", "S3_FR", "S4_FL") and v is not None:
                        st_map[k] = round(max(272.0, min(310.0, float(v))), 2)
                        h_changed = True
            if pick_z_floor_mm is not None:
                self.assets.hdata["pick_z_floor_mm"] = round(max(272.0, min(310.0, float(pick_z_floor_mm))), 2)
                h_changed = True
            if h_changed:
                (R2_CFG_DIR / "r2_homography_rs.json").write_text(
                    json.dumps(self.assets.hdata, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            if release_z_mm is not None:
                rel_z = round(max(270.0, min(305.0, float(release_z_mm))), 2)
                active_prof = self.resolve_effective_profile()
                if active_prof == "6cell":
                    self.assets.p6["release_z_mm"] = rel_z
                    self.assets.p6["place_data"]["release_z_mm"] = rel_z
                    self.assets.p6["ready"] = True
                    R2_PROFILE_6CELL_DIR.mkdir(parents=True, exist_ok=True)
                    (R2_PROFILE_6CELL_DIR / "r2_place_pose.json").write_text(
                        json.dumps(self.assets.p6["place_data"], ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                else:
                    self.assets.release_z_mm = rel_z
                    self.assets.place_data["release_z_mm"] = rel_z
                    p_changed = True
            if p_changed:
                (R2_CFG_DIR / "r2_place_pose.json").write_text(
                    json.dumps(self.assets.place_data, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            out_st_z = {
                k: round(float((self.assets.hdata.get("station_pick_z_mm") or {}).get(k, self.assets.hdata.get("pick_z_station_mm", 295.5))), 2)
                for k in ("S1_BL", "S2_BR", "S3_FR", "S4_FL")
            }
            out_fl_z = round(float(self.assets.hdata.get("pick_z_floor_mm", 289.0)), 2)
            act_prof = self.resolve_effective_profile()
            out_rel_z = round(float(self.assets.p6.get("release_z_mm", self.assets.release_z_mm) if act_prof == "6cell" else self.assets.release_z_mm), 2)
        self.log(
            f"[Z높이적용] S1={out_st_z['S1_BL']} S2={out_st_z['S2_BR']} S3={out_st_z['S3_FR']} S4={out_st_z['S4_FL']} "
            f"| 바닥={out_fl_z} | 개방Z={out_rel_z}mm (즉시 적용)"
        )
        return {
            "ok": True,
            "station_pick_z_mm": out_st_z,
            "pick_z_floor_mm": out_fl_z,
            "release_z_mm": out_rel_z,
        }


SUP: R2Supervisor | None = None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, data: Any) -> None:
        self.close_connection = True
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_GET(self) -> None:
        assert SUP is not None
        if self.path == "/status":
            self._send_json(200, SUP.status_payload())
            return
        if self.path == "/incidents":
            self._send_json(200, {"items": SUP.incidents.list_incidents()})
            return
        if self.path.startswith("/incidents/"):
            inc_id = self.path.split("/incidents/", 1)[1].strip("/")
            try:
                self._send_json(200, SUP.incidents.read_incident(inc_id))
            except FileNotFoundError:
                self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Incident not found"})
            return
        if self.path.startswith("/stream"):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last_seq = -1
            try:
                while not SUP._stop_event.is_set():
                    with SUP._frame_cond:
                        while SUP.frame_seq == last_seq:
                            if not SUP._frame_cond.wait(2.0):
                                break
                        jpg = SUP.latest_jpg
                        last_seq = SUP.frame_seq
                    if not jpg:
                        continue
                    hdr = f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                    self.wfile.write(hdr + jpg + b"\r\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"detail": "Not found"})

    def do_POST(self) -> None:
        assert SUP is not None
        try:
            body = self._read_json()
            if self.path == "/cycle/start":
                SUP.start_cycle(
                    dry_run=bool(body.get("dry_run", False)),
                    speed=int(body.get("speed", 35)),
                    servo_speed=int(body.get("servo_speed", 20)),
                    press_speed=int(body.get("press_speed", 3)),
                )
                self._send_json(200, {"started": True, "dry_run": bool(body.get("dry_run", False))})
            elif self.path == "/cycle/resume":
                self._send_json(200, SUP.resume_cycle(
                    speed=int(body.get("speed", 35)),
                    servo_speed=int(body.get("servo_speed", 20)),
                    press_speed=int(body.get("press_speed", 3)),
                ))
            elif self.path == "/plc/pass_current":
                self._send_json(200, SUP.pass_current_pack_plc(result_code=int(body.get("result_code", 2))))
            elif self.path == "/robot/stop":
                self._send_json(200, SUP.stop_robot())
            elif self.path == "/robot/recover":
                self._send_json(200, SUP.recover_robot())
            elif self.path == "/robot/home":
                self._send_json(200, SUP.home_robot(speed=int(body.get("speed", 25))))
            elif self.path == "/camera/reset":
                self._send_json(200, SUP.reset_camera())
            elif self.path == "/plc/mode":
                self._send_json(200, SUP.set_plc_mode(
                    enabled=bool(body.get("enabled", False)),
                    ip=str(body.get("ip", PLC_DEFAULT_IP)),
                    port=int(body.get("port", PLC_DEFAULT_PORT)),
                    speed=int(body.get("speed", 45)),
                    servo_speed=int(body.get("servo_speed", 20)),
                    press_speed=int(body.get("press_speed", 3)),
                    gateway_url=str(body.get("gateway_url", "")),
                ))
            elif self.path == "/plc/skip":
                self._send_json(200, SUP.set_plc_skip_robot(skip=bool(body.get("skip", False))))
            elif self.path == "/plc/clear_error":
                self._send_json(200, SUP.clear_plc_error())
            elif self.path == "/robot/gripper":
                self._send_json(200, SUP.set_gripper_manual(close=bool(body.get("close", False))))
            elif self.path == "/policy":
                self._send_json(200, SUP.set_policy(
                    error_policy=body.get("error_policy"),
                    max_retries=body.get("max_retries"),
                    auto_tune=body.get("auto_tune"),
                ))
            elif self.path == "/dataset/capture":
                self._send_json(200, SUP.capture_dataset_sample())
            elif self.path == "/template/capture":
                self._send_json(200, SUP.capture_lid_template())
            elif self.path == "/tuning/rollback":
                self._send_json(200, SUP.rollback_tuning())
            elif self.path == "/station/teach":
                self._send_json(200, SUP.teach_station(station=str(body.get("station", ""))))
            elif self.path == "/place/teach":
                self._send_json(200, SUP.teach_place())
            elif self.path == "/place/nudge":
                self._send_json(200, SUP.nudge_seat_offset(
                    dx_mm=float(body.get("dx_mm", 0.0)),
                    dy_mm=float(body.get("dy_mm", 0.0)),
                    reset=bool(body.get("reset", False)),
                ))
            elif self.path == "/learn/pick/probe":
                self._send_json(200, SUP.learn_pick_probe(
                    hover_z=float(body.get("hover_z", 315.0)),
                    speed=int(body.get("speed", 25)),
                ))
            elif self.path == "/learn/place/probe":
                self._send_json(200, SUP.learn_place_probe(
                    hover_z=float(body.get("hover_z", 330.0)),
                    speed=int(body.get("speed", 25)),
                    servo_speed=int(body.get("servo_speed", 18)),
                ))
            elif self.path == "/learn/jog":
                self._send_json(200, SUP.learn_jog(
                    dx_mm=float(body.get("dx_mm", 0.0)),
                    dy_mm=float(body.get("dy_mm", 0.0)),
                    dz_mm=float(body.get("dz_mm", 0.0)),
                    drz_deg=float(body.get("drz_deg", 0.0)),
                ))
            elif self.path == "/learn/test":
                self._send_json(200, SUP.learn_test_action(action=str(body.get("action", ""))))
            elif self.path == "/learn/confirm":
                self._send_json(200, SUP.learn_confirm(
                    save_z=bool(body.get("save_z", False)),
                    auto_home=bool(body.get("auto_home", True)),
                ))
            elif self.path == "/learn/cancel":
                self._send_json(200, SUP.learn_cancel(go_home=bool(body.get("go_home", True))))
            elif self.path == "/learn/sample/delete":
                self._send_json(200, SUP.learn_delete_sample(
                    kind=str(body.get("kind", "")),
                    sample_id=str(body.get("sample_id", "")),
                ))
            elif self.path == "/learn/toggle":
                self._send_json(200, SUP.learn_set_enabled(enabled=bool(body.get("enabled", True))))
            elif self.path == "/z_heights":
                self._send_json(200, SUP.set_z_heights(
                    station_pick_z_mm=body.get("station_pick_z_mm"),
                    pick_z_floor_mm=body.get("pick_z_floor_mm"),
                    release_z_mm=body.get("release_z_mm"),
                ))
            elif self.path == "/profile":
                self._send_json(200, SUP.set_pack_profile_mode(mode=str(body.get("mode", "auto"))))
            elif self.path == "/profile/6cell/capture_housing":
                self._send_json(200, SUP.capture_6cell_housing_template())
            elif self.path == "/profile/6cell/capture_lid":
                self._send_json(200, SUP.capture_6cell_lid_template())
            elif self.path == "/model/reload":
                self._send_json(200, SUP.reload_model())
            else:
                self._send_json(404, {"detail": "Not found"})
        except Exception as exc:
            self._send_json(409, {"detail": str(exc)})


class _QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc_type, _, _ = sys.exc_info()
        if exc_type in (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        super().handle_error(request, client_address)


def main() -> None:
    global SUP
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8511)
    args = ap.parse_args()
    SUP = R2Supervisor()
    srv = _QuietThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        SUP._stop_event.set()
        srv.server_close()


if __name__ == "__main__":
    main()
