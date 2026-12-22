"""Hardware-free logic for R2 vision sorting, PLACE self-tuning, blackbox incidents, and recovery."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ORDER_MAP = {"S1_BL": 1, "S2_BR": 2, "S3_FR": 3, "S4_FL": 4, "CENTER": 5}


def wrap_deg(angle: float) -> float:
    return ((float(angle) + 180.0) % 360.0) - 180.0


def order_quad_cw(pts: np.ndarray) -> np.ndarray:
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    c = pts.mean(axis=0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    cw = pts[np.argsort(ang)]
    idx0 = int(np.argmin(cw[:, 0] + cw[:, 1]))
    return np.roll(cw, -idx0, axis=0)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(val)))


def subpixel_peak(res: np.ndarray, mx: int, my: int) -> tuple[float, float]:
    """Refine a cv2.matchTemplate integer maximum using 1D parabolic interpolation."""
    h, w = res.shape[:2]
    dx = 0.0
    dy = 0.0
    if 0 < mx < w - 1:
        left, mid, right = float(res[my, mx - 1]), float(res[my, mx]), float(res[my, mx + 1])
        denom = left - 2.0 * mid + right
        if abs(denom) > 1e-9:
            dx = _clamp(0.5 * (left - right) / denom, -0.5, 0.5)
    if 0 < my < h - 1:
        up, mid, down = float(res[my - 1, mx]), float(res[my, mx]), float(res[my + 1, mx])
        denom = up - 2.0 * mid + down
        if abs(denom) > 1e-9:
            dy = _clamp(0.5 * (up - down) / denom, -0.5, 0.5)
    return float(mx) + dx, float(my) + dy


def _circular_mean_deg(angles: list[float]) -> float:
    if not angles:
        return 0.0
    rads = [math.radians(a) for a in angles]
    sx = sum(math.cos(r) for r in rads)
    sy = sum(math.sin(r) for r in rads)
    if abs(sx) < 1e-9 and abs(sy) < 1e-9:
        return wrap_deg(angles[0])
    return wrap_deg(math.degrees(math.atan2(sy, sx)))


def score_four_sides_dark(patch_bgr: np.ndarray) -> tuple[str, dict[str, float]]:
    """Fallback 4-side orientation scorer using dark ring centroid weighting."""
    gray = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2GRAY) if patch_bgr.ndim == 3 else patch_bgr
    h, w = gray.shape[:2]
    blur_bg = cv2.GaussianBlur(gray, (0, 0), sigmaX=max(5, w // 6))
    diff = np.clip(blur_bg.astype(np.float32) - gray.astype(np.float32), 0, 255)
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx + 0.5) / w - 0.5
    ny = (yy + 0.5) / h - 0.5
    in_ring = (np.maximum(np.abs(nx), np.abs(ny)) >= 0.13) & (np.maximum(np.abs(nx), np.abs(ny)) <= 0.32)
    not_corner = (np.abs(nx) < 0.26) | (np.abs(ny) < 0.26)
    mask = in_ring & not_corner
    vals = diff[mask]
    thresh = max(6.0, float(np.percentile(vals, 80))) if vals.size else 6.0
    weights = np.where(mask & (diff >= thresh), (diff - thresh + 1.0) ** 2, 0.0)
    w_sum = float(weights.sum())
    if w_sum <= 1e-6:
        return "TOP", {"TOP": 0.0, "RIGHT": 0.0, "BOTTOM": 0.0, "LEFT": 0.0}
    cx = float((weights * nx).sum() / w_sum)
    cy = float((weights * ny).sum() / w_sum)
    scores = {
        "TOP": round(-cy * 100.0, 2),
        "RIGHT": round(cx * 100.0, 2),
        "BOTTOM": round(cy * 100.0, 2),
        "LEFT": round(-cx * 100.0, 2),
    }
    return max(scores, key=lambda k: scores[k]), scores


def score_four_sides_ncc(
    patch_bgr: np.ndarray,
    tpl_ref_gray: np.ndarray | None = None,
) -> tuple[str, dict[str, float]]:
    """4-way rotation-normalized template matching; falls back to dark centroid if no template."""
    if tpl_ref_gray is None or tpl_ref_gray.size == 0:
        return score_four_sides_dark(patch_bgr)

    gray = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2GRAY) if patch_bgr.ndim == 3 else patch_bgr
    patch_120 = cv2.resize(gray, (120, 120), interpolation=cv2.INTER_AREA)
    tpl_120 = cv2.resize(tpl_ref_gray, (120, 120), interpolation=cv2.INTER_AREA)

    rotations = [
        ("TOP", None),
        ("RIGHT", cv2.ROTATE_90_CLOCKWISE),
        ("BOTTOM", cv2.ROTATE_180),
        ("LEFT", cv2.ROTATE_90_COUNTERCLOCKWISE),
    ]
    scores: dict[str, float] = {}
    for side, rot_code in rotations:
        t_rot = tpl_120 if rot_code is None else cv2.rotate(tpl_120, rot_code)
        # Inner 80x80 core ignores outer sidewall shadows & aluminum rail edges while matching center holes.
        t_crop = t_rot[20:100, 20:100]
        p_win = patch_120[12:108, 12:108]
        if float(np.std(t_crop)) < 1e-3 or float(np.std(p_win)) < 1e-3:
            scores[side] = 0.0
            continue
        res = cv2.matchTemplate(p_win, t_crop, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, _ = cv2.minMaxLoc(res)
        if not math.isfinite(float(max_val)):
            max_val = 0.0
        scores[side] = round(float(max_val) * 100.0, 2)

    best = max(scores, key=lambda k: scores[k])
    if max(scores.values()) <= 5.0:
        return score_four_sides_dark(patch_bgr)
    return best, scores


def resolve_pick_offset(
    station: str,
    robot_xy: tuple[float, float],
    hdata: dict[str, Any],
    tuning_snap: dict[str, Any] | None = None,
) -> tuple[float, float, float]:
    """Compute effective XY pick offset (parallax + per-station + online tuning) and pick Z."""
    base_off = hdata.get("lid_top_xy_offset_mm", [0.0, 0.0])
    ox = float(base_off[0])
    oy = float(base_off[1])

    st_offs = hdata.get("station_offsets_mm") or {}
    if station in st_offs and len(st_offs[station]) >= 2:
        ox += float(st_offs[station][0])
        oy += float(st_offs[station][1])

    center_xy = hdata.get("center_robot_xy", [float(robot_xy[0]), float(robot_xy[1])])
    dx_c = float(robot_xy[0]) - float(center_xy[0])
    dy_c = float(robot_xy[1]) - float(center_xy[1])
    sx = hdata.get("parallax_slope_x", [0.0, 0.0])
    sy = hdata.get("parallax_slope_y", [0.0, 0.0])
    if len(sx) >= 2:
        ox += dx_c * float(sx[0]) + dy_c * float(sx[1])
    if len(sy) >= 2:
        oy += dx_c * float(sy[0]) + dy_c * float(sy[1])

    if tuning_snap and station != "CENTER":
        tun_offs = tuning_snap.get("station_offsets_mm") or {}
        if station in tun_offs and len(tun_offs[station]) >= 2:
            ox += float(tun_offs[station][0])
            oy += float(tun_offs[station][1])

    pick_z = resolve_pick_z(station, robot_xy, hdata)
    return round(ox, 3), round(oy, 3), round(pick_z, 3)


def resolve_pick_z(
    station: str,
    robot_xy: tuple[float, float],
    hdata: dict[str, Any],
) -> float:
    """Resolve pick Z per station (S1..S4) or tilted floor plane for CENTER."""
    st_z_map = hdata.get("station_pick_z_mm") or {}
    if station != "CENTER":
        if station in st_z_map and st_z_map[station] is not None:
            return round(float(st_z_map[station]), 3)
        return round(float(hdata.get("pick_z_station_mm", 295.5)), 3)

    base_floor_z = float(hdata.get("pick_z_floor_mm", 289.0))
    fixed_map = hdata.get("station_fixed_xy_mm") or {}
    pts_xy: list[tuple[float, float]] = []
    pts_z: list[float] = []
    for k, z_val in st_z_map.items():
        if z_val is None or k not in fixed_map:
            continue
        fxy = fixed_map[k]
        if isinstance(fxy, (list, tuple)) and len(fxy) >= 2:
            pts_xy.append((float(fxy[0]), float(fxy[1])))
            pts_z.append(float(z_val))

    if len(pts_xy) >= 3:
        c_xy = hdata.get("center_robot_xy")
        if isinstance(c_xy, (list, tuple)) and len(c_xy) >= 2:
            cx, cy = float(c_xy[0]), float(c_xy[1])
        else:
            cx = sum(p[0] for p in pts_xy) / len(pts_xy)
            cy = sum(p[1] for p in pts_xy) / len(pts_xy)
        A = np.array([[1.0, p[0] - cx, p[1] - cy] for p in pts_xy], dtype=np.float64)
        b_vec = np.array(pts_z, dtype=np.float64)
        try:
            coef, _, _, _ = np.linalg.lstsq(A, b_vec, rcond=None)
            dz = float(coef[1]) * (float(robot_xy[0]) - cx) + float(coef[2]) * (float(robot_xy[1]) - cy)
            dz = _clamp(dz, -6.0, 6.0)
            return round(base_floor_z + dz, 3)
        except Exception:
            pass
    return round(base_floor_z, 3)


def classify_lid_station(
    center_px: tuple[float, float],
    raw_robot_xy: tuple[float, float],
    stations: dict[str, tuple[float, float]],
    hdata: dict[str, Any],
    max_dist_mm: float = 38.0,
    max_dist_px: float = 40.0,
) -> str:
    """Classify a detected lid into S1..S4 (metric parallax-aware) or CENTER."""
    fixed_map = hdata.get("station_fixed_xy_mm") or {}
    if fixed_map:
        ox, oy, _ = resolve_pick_offset("CENTER", raw_robot_xy, hdata, tuning_snap=None)
        est_x = float(raw_robot_xy[0]) + ox
        est_y = float(raw_robot_xy[1]) + oy
        best_st, best_d = "CENTER", 1e9
        for st_name, fxy in fixed_map.items():
            if not isinstance(fxy, (list, tuple)) or len(fxy) < 2:
                continue
            d_mm = math.hypot(est_x - float(fxy[0]), est_y - float(fxy[1]))
            if d_mm < best_d:
                best_d = d_mm
                best_st = str(st_name) if d_mm <= max_dist_mm else "CENTER"
        return best_st

    cx, cy = float(center_px[0]), float(center_px[1])
    best_st, best_d = "CENTER", 1e9
    for st_name, (sx, sy) in stations.items():
        dist = math.hypot(cx - float(sx), cy - (float(sy) - 26.0))
        if dist < best_d:
            best_d = dist
            best_st = str(st_name) if dist < max_dist_px else "CENTER"
    return best_st


def compute_base_pick_xy(
    station: str,
    raw_robot_xy: tuple[float, float],
    hdata: dict[str, Any],
    tuning_snap: dict[str, Any] | None = None,
) -> tuple[float, float]:
    """Compute pre-residual base pick XY (parallax/fixed station + station offsets)."""
    fixed_map = hdata.get("station_fixed_xy_mm") or {}
    if station != "CENTER" and station in fixed_map and len(fixed_map[station]) >= 2:
        px = float(fixed_map[station][0])
        py = float(fixed_map[station][1])
        st_offs = hdata.get("station_offsets_mm") or {}
        if station in st_offs and len(st_offs[station]) >= 2:
            px += float(st_offs[station][0])
            py += float(st_offs[station][1])
        if tuning_snap:
            tun_offs = tuning_snap.get("station_offsets_mm") or {}
            if station in tun_offs and len(tun_offs[station]) >= 2:
                px += float(tun_offs[station][0])
                py += float(tun_offs[station][1])
        return round(px, 2), round(py, 2)
    ox, oy, _ = resolve_pick_offset(station, raw_robot_xy, hdata, tuning_snap)
    return round(float(raw_robot_xy[0]) + ox, 2), round(float(raw_robot_xy[1]) + oy, 2)


def resolve_pick_target(
    station: str,
    raw_robot_xy: tuple[float, float],
    target_rz: float,
    place_rz: float,
    hdata: dict[str, Any],
    tuning_snap: dict[str, Any] | None = None,
    station_rz_snap_deg: float = 25.0,
    pick_residual_fn: Any | None = None,
) -> tuple[float, float, float, float]:
    """Resolve final pick (x, y, z, rz). Uses taught fixed XY for fixed stations when configured."""
    fixed_map = hdata.get("station_fixed_xy_mm") or {}
    if station != "CENTER" and station in fixed_map and len(fixed_map[station]) >= 2:
        px, py = compute_base_pick_xy(station, raw_robot_xy, hdata, tuning_snap)
        pick_z = resolve_pick_z(station, (px, py), hdata)
        eff_rz = wrap_deg(place_rz) if abs(wrap_deg(target_rz - place_rz)) <= station_rz_snap_deg else wrap_deg(target_rz)
        return round(px, 2), round(py, 2), round(pick_z, 3), round(eff_rz, 2)

    ox, oy, _ = resolve_pick_offset(station, raw_robot_xy, hdata, tuning_snap)
    base_x = float(raw_robot_xy[0]) + ox
    base_y = float(raw_robot_xy[1]) + oy
    eff_rz = wrap_deg(target_rz)
    if station == "CENTER" and callable(pick_residual_fn):
        res_dx, res_dy = pick_residual_fn((base_x, base_y), eff_rz)
        base_x += float(res_dx)
        base_y += float(res_dy)
    pick_z = resolve_pick_z(station, (base_x, base_y), hdata)
    return round(base_x, 2), round(base_y, 2), pick_z, round(eff_rz, 2)


def classify_housing_pack_type(
    img_bgr: np.ndarray,
    housing_origin_px: tuple[float, float],
) -> dict[str, Any]:
    """Classify conveyor housing as '4cell' or '6cell' using yellow/blue cell layout above anchor."""
    ou = int(round(float(housing_origin_px[0])))
    ov = int(round(float(housing_origin_px[1])))
    ih, iw = img_bgr.shape[:2]
    y0, y1 = max(0, ov - 70), min(ih, ov + 30)
    x0, x1 = max(0, ou + 35), min(iw, ou + 150)
    if y1 <= y0 or x1 <= x0:
        return {"pack_type": "4cell", "votes": 0, "cell_px": 0, "v_p94": 0.0, "front": 0.0}

    roi_hsv = cv2.cvtColor(img_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    m_yel = (roi_hsv[:, :, 0] >= 14) & (roi_hsv[:, :, 0] <= 38) & (roi_hsv[:, :, 1] >= 65) & (roi_hsv[:, :, 2] >= 70)
    m_blu = (roi_hsv[:, :, 0] >= 88) & (roi_hsv[:, :, 0] <= 132) & (roi_hsv[:, :, 1] >= 65) & (roi_hsv[:, :, 2] >= 55)
    m_cell = (m_yel | m_blu).astype(np.uint8)
    ys, _ = np.where(m_cell > 0)
    cell_px = int(m_cell.sum())
    v_p94 = float(np.percentile(ys, 97) - np.percentile(ys, 3)) if ys.size > 50 else 0.0
    fy0, fy1 = 72 - (y0 - (ov - 70)), 96 - (y0 - (ov - 70))
    fx0, fx1 = 50 - (x0 - (ou + 35)), 95 - (x0 - (ou + 35))
    if 0 <= fy0 < fy1 <= m_cell.shape[0] and 0 <= fx0 < fx1 <= m_cell.shape[1]:
        front = float(m_cell[fy0:fy1, fx0:fx1].mean())
    else:
        front = 0.0
    votes = int(v_p94 >= 64.5) + int(front >= 0.33) + int(cell_px >= 2350)
    pack_type = "6cell" if votes >= 2 else "4cell"
    return {
        "pack_type": pack_type,
        "votes": votes,
        "cell_px": cell_px,
        "v_p94": round(v_p94, 1),
        "front": round(front, 3),
    }


def classify_lid_pack_type(
    img_bgr: np.ndarray,
    H: np.ndarray,
    raw_robot_xy: tuple[float, float] | list[float],
    bearing_deg: float,
    span_mm: float = 144.0,
) -> dict[str, Any]:
    """Classify a detected lid as '4cell' or '6cell' via H-rectified top-face ray-cast spans."""
    empty = {
        "lid_type": "4cell",
        "sx_mm": 0.0,
        "sy_mm": 0.0,
        "yx_ratio": 1.0,
        "center_shift_robot_mm": [0.0, 0.0],
        "center_shift_valid": False,
    }
    if img_bgr is None or getattr(img_bgr, "ndim", 0) < 3 or H is None:
        return dict(empty)
    H_f = np.asarray(H, dtype=np.float64)
    if H_f.shape != (3, 3) or abs(float(np.linalg.det(H_f))) <= 1e-9:
        return dict(empty)
    try:
        H_inv = np.linalg.inv(H_f)
    except np.linalg.LinAlgError:
        return dict(empty)

    rx, ry = float(raw_robot_xy[0]), float(raw_robot_xy[1])
    sz = max(96, int(round(float(span_mm))))
    s = float(sz) / float(span_mm)
    M_p2r = np.array([
        [1.0 / s, 0.0, rx - (sz / 2.0) / s],
        [0.0, -1.0 / s, ry + (sz / 2.0) / s],
        [0.0, 0.0, 1.0],
    ], dtype=np.float64)
    patch = cv2.warpPerspective(
        img_bgr,
        H_inv @ M_p2r,
        (sz, sz),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    rot = cv2.getRotationMatrix2D((sz / 2.0, sz / 2.0), float(bearing_deg), 1.0)
    aligned = cv2.warpAffine(patch, rot, (sz, sz), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    hsv = cv2.cvtColor(aligned, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2].astype(np.float32)
    sat = hsv[:, :, 1].astype(np.float32)
    b = aligned[:, :, 0].astype(np.float32)
    c = sz // 2
    core_v = v[c - 16:c + 16, c - 16:c + 16]
    core_s = sat[c - 16:c + 16, c - 16:c + 16]
    core_b = b[c - 16:c + 16, c - 16:c + 16]
    wc = (core_s < 40.0) & (core_v > 140.0)
    if int(wc.sum()) >= 30:
        top_v = float(np.percentile(core_v[wc], 50))
        top_b = float(np.percentile(core_b[wc], 50))
    else:
        top_v = float(np.percentile(core_v, 80))
        top_b = float(np.percentile(core_b, 80))

    # Strict top-face mask without morphological closing so adjacent white lids do not bridge.
    raw_w = ((v >= top_v - 20.0) & (b >= top_b - 20.0) & (sat <= 40.0)).astype(np.uint8)
    band_h = raw_w[c - 18:c + 18, :].mean(axis=0)
    band_v = raw_w[:, c - 18:c + 18].mean(axis=1)

    def _ray_edge(profile: np.ndarray, start: int, step: int, thr: float = 0.35, min_gap: int = 4) -> int:
        bad = 0
        last_good = start
        idx = start
        n = len(profile)
        while 0 <= idx < n:
            if float(profile[idx]) >= thr:
                last_good = idx
                bad = 0
            else:
                bad += 1
                if bad >= min_gap:
                    break
            idx += step
        return last_good

    x_lo = _ray_edge(band_h, c, -1)
    x_hi = _ray_edge(band_h, c, +1)
    y_lo = _ray_edge(band_v, c, -1)
    y_hi = _ray_edge(band_v, c, +1)
    sx = float(x_hi - x_lo) / s
    sy = float(y_hi - y_lo) / s
    if sx < 25.0 or sy < 25.0:
        return {
            "lid_type": "4cell",
            "sx_mm": round(sx, 1),
            "sy_mm": round(sy, 1),
            "yx_ratio": 1.0,
            "center_shift_robot_mm": [0.0, 0.0],
            "center_shift_valid": False,
        }
    yx = sy / max(sx, 1.0)
    is_6cell = (sy >= 86.0 and yx >= 1.18) or (sy >= 96.0 and yx >= 1.05)
    edges_inside = (x_lo > 4) and (x_hi < sz - 5) and (y_lo > 4) and (y_hi < sz - 5)
    spans_ok = (50.0 <= sx <= 82.0) and (82.0 <= sy <= 118.0)
    center_shift_valid = bool(is_6cell and edges_inside and spans_ok)
    dx_rb = 0.0
    dy_rb = 0.0
    if center_shift_valid:
        cx_al = (x_lo + x_hi) / 2.0
        cy_al = (y_lo + y_hi) / 2.0
        rot_inv = cv2.invertAffineTransform(rot)
        pt_patch = rot_inv @ np.array([cx_al, cy_al, 1.0], dtype=np.float64)
        pt_robot = M_p2r @ np.array([pt_patch[0], pt_patch[1], 1.0], dtype=np.float64)
        dx_rb = float(pt_robot[0]) - rx
        dy_rb = float(pt_robot[1]) - ry
        norm = math.hypot(dx_rb, dy_rb)
        if norm > 18.0:
            scale_c = 18.0 / norm
            dx_rb *= scale_c
            dy_rb *= scale_c
    return {
        "lid_type": "6cell" if is_6cell else "4cell",
        "sx_mm": round(sx, 1),
        "sy_mm": round(sy, 1),
        "yx_ratio": round(yx, 3),
        "center_shift_robot_mm": [round(dx_rb, 2), round(dy_rb, 2)],
        "center_shift_valid": center_shift_valid,
    }


def match_lid_template_robust(
    roi_gray: np.ndarray,
    tpl_gray: np.ndarray,
    angles_deg: tuple[int, ...] = (-4, 4, -8, 8, -12, 12, -16, 16),
    fast_accept_corr: float = 0.62,
    min_patch_mean: float = 120.0,
) -> tuple[float, float, float, int]:
    """Match lid template with bright-white patch gating, 0-deg fast path, and multi-angle fallback."""
    h, w = tpl_gray.shape[:2]
    dark_mask: np.ndarray | None = None
    if float(min_patch_mean) > 0.0:
        ii = cv2.integral(roi_gray.astype(np.float64))
        sums = ii[h:, w:] - ii[:-h, w:] - ii[h:, :-w] + ii[:-h, :-w]
        dark_mask = (sums / float(h * w)) < float(min_patch_mean)
        if bool(dark_mask.all()):
            return -1.0, w / 2.0, h / 2.0, 0

    r0 = cv2.matchTemplate(roi_gray, tpl_gray, cv2.TM_CCOEFF_NORMED)
    if dark_mask is not None:
        r0[dark_mask] = -1.0
    _, c0, _, ml0 = cv2.minMaxLoc(r0)
    mx0, my0 = subpixel_peak(r0, ml0[0], ml0[1])
    best_corr = float(c0)
    best_cx = float(mx0) + w / 2.0
    best_cy = float(my0) + h / 2.0
    best_deg = 0
    if best_corr >= float(fast_accept_corr):
        return best_corr, best_cx, best_cy, best_deg

    center = (w / 2.0, h / 2.0)
    for deg in angles_deg:
        if int(deg) == 0:
            continue
        M = cv2.getRotationMatrix2D(center, float(deg), 1.0)
        rot_tpl = cv2.warpAffine(tpl_gray, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
        rr = cv2.matchTemplate(roi_gray, rot_tpl, cv2.TM_CCOEFF_NORMED)
        if dark_mask is not None:
            rr[dark_mask] = -1.0
        _, cr, _, mlr = cv2.minMaxLoc(rr)
        if float(cr) > best_corr:
            mxr, myr = subpixel_peak(rr, mlr[0], mlr[1])
            best_corr = float(cr)
            best_cx = float(mxr) + w / 2.0
            best_cy = float(myr) + h / 2.0
            best_deg = int(deg)
    return best_corr, best_cx, best_cy, best_deg


def locate_held_lid_foreground(
    img_bgr_or_gray: np.ndarray,
    bg_gray: np.ndarray | None,
    roi_box: tuple[int, int, int, int],
    skirt_v_offset_px: float = 6.5,
) -> dict[str, Any] | None:
    """Locate a held white plastic lid via same-cycle background subtraction when hole templates are occluded."""
    if img_bgr_or_gray is None or bg_gray is None:
        return None
    if img_bgr_or_gray.shape[:2] != bg_gray.shape[:2]:
        return None
    ih, iw = bg_gray.shape[:2]
    x1 = max(0, min(iw, int(roi_box[0])))
    y1 = max(0, min(ih, int(roi_box[1])))
    x2 = max(0, min(iw, int(roi_box[2])))
    y2 = max(0, min(ih, int(roi_box[3])))
    if (x2 - x1) < 60 or (y2 - y1) < 60:
        return None

    is_bgr = img_bgr_or_gray.ndim == 3 and img_bgr_or_gray.shape[2] >= 3
    fg_roi_src = img_bgr_or_gray[y1:y2, x1:x2]
    fg_gray = cv2.cvtColor(fg_roi_src, cv2.COLOR_BGR2GRAY) if is_bgr else fg_roi_src
    diff = cv2.absdiff(fg_gray, bg_gray[y1:y2, x1:x2])

    if is_bgr:
        hsv = cv2.cvtColor(fg_roi_src, cv2.COLOR_BGR2HSV)
        mask = ((diff >= 28) & (hsv[:, :, 1] <= 45) & (hsv[:, :, 2] >= 145)).astype(np.uint8) * 255
    else:
        mask = ((diff >= 28) & (fg_gray >= 145)).astype(np.uint8) * 255

    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    best: tuple[float, float, float, float, float] | None = None
    for c in cnts:
        area = float(cv2.contourArea(c))
        if area < 2200.0 or area > 16000.0:
            continue
        (rcx, rcy), (rw, rh), _ang = cv2.minAreaRect(c)
        if min(float(rw), float(rh)) < 40.0 or max(float(rw), float(rh)) > 160.0:
            continue
        if best is None or area > best[0]:
            best = (area, float(rcx), float(rcy), float(rw), float(rh))

    if best is None:
        return None
    area, rcx, rcy, rw, rh = best
    lid_u = float(x1) + rcx
    lid_v = float(y1) + rcy - float(skirt_v_offset_px)
    return {
        "lid_u": round(lid_u, 2),
        "lid_v": round(lid_v, 2),
        "raw_center": [round(float(x1) + rcx, 2), round(float(y1) + rcy, 2)],
        "area": round(area, 1),
        "wh": [round(rw, 1), round(rh, 1)],
    }


def select_matching_lids(dets: list[dict[str, Any]], target_pack_type: str) -> list[dict[str, Any]]:
    """Filter lid detections to those matching the target pack type ('4cell' or '6cell')."""
    tgt = "6cell" if str(target_pack_type or "").strip().lower() == "6cell" else "4cell"
    return [d for d in dets if str(d.get("lid_type", "4cell")).strip().lower() == tgt]


def is_lid_inside_pick_zone(
    det: dict[str, Any],
    station_corners_xy: np.ndarray | list[list[float]],
    margin_mm: float = 55.0,
) -> bool:
    """Return True if a detected lid belongs to a station or sits inside the red-box metric bounds."""
    if str(det.get("station", "CENTER")) != "CENTER":
        return True
    pts = np.asarray(station_corners_xy, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[0] == 0 or pts.shape[1] < 2:
        return True
    xy = det.get("robot_xy") or det.get("raw_robot_xy")
    if not isinstance(xy, (list, tuple)) or len(xy) < 2:
        return False
    x, y = float(xy[0]), float(xy[1])
    return (
        (float(pts[:, 0].min()) - margin_mm) <= x <= (float(pts[:, 0].max()) + margin_mm)
        and (float(pts[:, 1].min()) - margin_mm) <= y <= (float(pts[:, 1].max()) + margin_mm)
    )


def build_lid_return_candidates(
    station: str | None,
    pick_at: list[float] | None,
    hdata: dict[str, Any],
    rx: float,
    ry: float,
    place_rz: float,
    release_clearance_mm: float = 2.0,
) -> list[tuple[str, list[float]]]:
    """Return ordered (label, [x,y,z,rx,ry,rz]) drop-off poses for a still-held lid."""
    cands: list[tuple[str, list[float]]] = []
    if pick_at is not None and len(pick_at) >= 6:
        lbl = f"원래 위치 {station}" if station else "원래 위치"
        cands.append((
            lbl,
            [
                round(float(pick_at[0]), 2),
                round(float(pick_at[1]), 2),
                round(float(pick_at[2]) + float(release_clearance_mm), 2),
                float(pick_at[3]),
                float(pick_at[4]),
                float(pick_at[5]),
            ],
        ))
    c_xy = hdata.get("center_robot_xy")
    if isinstance(c_xy, list) and len(c_xy) >= 2:
        cx, cy = round(float(c_xy[0]), 2), round(float(c_xy[1]), 2)
        too_close = any(math.hypot(cx - p[0], cy - p[1]) < 15.0 for _, p in cands)
        if not too_close:
            floor_z = float(hdata.get("pick_z_floor_mm", 289.0)) + float(release_clearance_mm)
            cands.append(("박스 중앙", [cx, cy, round(floor_z, 2), float(rx), float(ry), round(wrap_deg(place_rz), 2)]))
    return cands


def split_and_filter_contours(
    mask: np.ndarray,
    H: np.ndarray,
    min_area_px: int = 900,
    min_mm: float = 42.0,
    max_mm: float = 108.0,
) -> list[np.ndarray]:
    """Split touching lid blobs with distance transform and filter by metric dimensions."""
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out: list[np.ndarray] = []

    def _valid_metric(cnt: np.ndarray) -> bool:
        if cv2.contourArea(cnt) < min_area_px:
            return False
        pts_rb = cv2.perspectiveTransform(cnt.reshape(-1, 1, 2).astype(np.float32), H).reshape(-1, 2)
        rect_rb = cv2.minAreaRect(pts_rb.astype(np.float32))
        rw, rh = float(rect_rb[1][0]), float(rect_rb[1][1])
        lo, hi = min(rw, rh), max(rw, rh)
        if lo < 1.0 or hi / lo > 1.85:
            return False
        return (lo >= min_mm * 0.72) and (hi >= min_mm) and (hi <= max_mm)

    for cnt in cnts:
        area = cv2.contourArea(cnt)
        if area < min_area_px:
            continue
        pts_rb = cv2.perspectiveTransform(cnt.reshape(-1, 1, 2).astype(np.float32), H).reshape(-1, 2)
        rect_rb = cv2.minAreaRect(pts_rb.astype(np.float32))
        rw, rh = float(rect_rb[1][0]), float(rect_rb[1][1])
        max_dim = max(rw, rh)

        # Oversized or elongated merged blob: attempt distance-transform peak watershed splitting
        if area > 10000 or max_dim > max_mm * 1.15:
            bx, by, bw, bh = cv2.boundingRect(cnt)
            sub = np.zeros((bh, bw), dtype=np.uint8)
            shifted = cnt.copy()
            shifted[:, 0, 0] -= bx
            shifted[:, 0, 1] -= by
            cv2.drawContours(sub, [shifted], -1, 255, thickness=-1)
            dist = cv2.distanceTransform(sub, cv2.DIST_L2, 5)
            dmax = float(dist.max())
            if dmax > 4.0:
                peaks = (dist >= 0.52 * dmax).astype(np.uint8) * 255
                n_lbl, markers = cv2.connectedComponents(peaks)
                if n_lbl > 2:
                    # Assign each foreground pixel to nearest component seed via dilation/Voronoi in watershed
                    img3 = cv2.cvtColor(sub, cv2.COLOR_GRAY2BGR)
                    ws_markers = markers.astype(np.int32).copy()
                    ws_markers[sub == 0] = 0
                    # Mark outer border pixels outside foreground as background class (n_lbl)
                    bg = (sub == 0).astype(np.uint8)
                    kernel_b = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
                    sure_bg = cv2.erode(bg, kernel_b, iterations=1)
                    ws_markers[sure_bg > 0] = n_lbl
                    cv2.watershed(img3, ws_markers)
                    split_added = 0
                    for lbl in range(1, n_lbl):
                        comp = (ws_markers == lbl).astype(np.uint8) * 255
                        sub_cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                        for sc in sub_cnts:
                            sc_full = sc.copy()
                            sc_full[:, 0, 0] += bx
                            sc_full[:, 0, 1] += by
                            if _valid_metric(sc_full):
                                out.append(sc_full)
                                split_added += 1
                    if split_added > 0:
                        continue
        if _valid_metric(cnt):
            out.append(cnt)
    return out


def vote_stable_lids(frame_lists: list[list[dict[str, Any]]], dist_mm: float = 28.0) -> list[dict[str, Any]]:
    """Aggregate detections over multiple frames via spatial clustering, median XY, and majority voting."""
    if not frame_lists:
        return []
    n_frames = len(frame_lists)
    min_votes = max(1, (n_frames + 1) // 2)

    clusters: list[dict[str, Any]] = []
    for f_idx, dets in enumerate(frame_lists):
        used_clusters: set[int] = set()
        for det in dets:
            rx, ry = float(det["robot_xy"][0]), float(det["robot_xy"][1])
            best_ci = -1
            best_d = dist_mm
            for ci, cl in enumerate(clusters):
                if ci in used_clusters:
                    continue
                d = math.hypot(rx - cl["mean_x"], ry - cl["mean_y"])
                if d <= best_d:
                    best_d = d
                    best_ci = ci
            if best_ci >= 0:
                cl = clusters[best_ci]
                cl["items"].append(det)
                cl["frames"].add(f_idx)
                n_it = len(cl["items"])
                cl["mean_x"] = sum(float(x["robot_xy"][0]) for x in cl["items"]) / n_it
                cl["mean_y"] = sum(float(x["robot_xy"][1]) for x in cl["items"]) / n_it
                used_clusters.add(best_ci)
            else:
                clusters.append({
                    "mean_x": rx,
                    "mean_y": ry,
                    "frames": {f_idx},
                    "items": [det],
                })

    voted: list[dict[str, Any]] = []
    for cl in clusters:
        if len(cl["frames"]) < min_votes:
            continue
        items = cl["items"]
        xs = sorted(float(x["robot_xy"][0]) for x in items)
        ys = sorted(float(x["robot_xy"][1]) for x in items)
        mid_x = xs[len(xs) // 2] if len(xs) % 2 == 1 else 0.5 * (xs[len(xs) // 2 - 1] + xs[len(xs) // 2])
        mid_y = ys[len(ys) // 2] if len(ys) % 2 == 1 else 0.5 * (ys[len(ys) // 2 - 1] + ys[len(ys) // 2])

        rep = min(items, key=lambda x: math.hypot(float(x["robot_xy"][0]) - mid_x, float(x["robot_xy"][1]) - mid_y))
        station = Counter(str(x.get("station", "CENTER")) for x in items).most_common(1)[0][0]
        edge = Counter(str(x.get("edge", "TOP")) for x in items).most_common(1)[0][0]
        lid_type = Counter(str(x.get("lid_type", "4cell")) for x in items).most_common(1)[0][0]
        merged = dict(rep)
        merged["station"] = station
        merged["edge"] = edge
        merged["lid_type"] = lid_type
        size_vals = [x["lid_size_mm"] for x in items if isinstance(x.get("lid_size_mm"), (list, tuple)) and len(x["lid_size_mm"]) >= 2]
        if size_vals:
            sxs = sorted(float(v[0]) for v in size_vals)
            sys_ = sorted(float(v[1]) for v in size_vals)
            msx = sxs[len(sxs) // 2] if len(sxs) % 2 == 1 else 0.5 * (sxs[len(sxs) // 2 - 1] + sxs[len(sxs) // 2])
            msy = sys_[len(sys_) // 2] if len(sys_) % 2 == 1 else 0.5 * (sys_[len(sys_) // 2 - 1] + sys_[len(sys_) // 2])
            merged["lid_size_mm"] = [round(msx, 1), round(msy, 1)]
        merged["robot_xy"] = [round(mid_x, 2), round(mid_y, 2)]
        for xy_key in ("base_robot_xy", "raw_robot_xy"):
            vals = [x[xy_key] for x in items if isinstance(x.get(xy_key), (list, tuple)) and len(x[xy_key]) >= 2]
            if vals:
                vxs = sorted(float(v[0]) for v in vals)
                vys = sorted(float(v[1]) for v in vals)
                mx = vxs[len(vxs) // 2] if len(vxs) % 2 == 1 else 0.5 * (vxs[len(vxs) // 2 - 1] + vxs[len(vxs) // 2])
                my = vys[len(vys) // 2] if len(vys) % 2 == 1 else 0.5 * (vys[len(vys) // 2 - 1] + vys[len(vys) // 2])
                merged[xy_key] = [round(mx, 2), round(my, 2)]
        merged["bearing_deg"] = round(_circular_mean_deg([float(x["bearing_deg"]) for x in items]), 2)
        merged["target_rz"] = round(_circular_mean_deg([float(x["target_rz"]) for x in items]), 2)
        merged["margin"] = round(sum(float(x.get("margin", 0.0)) for x in items) / len(items), 2)
        merged["votes"] = len(cl["frames"])
        voted.append(merged)

    voted.sort(key=lambda d: (ORDER_MAP.get(str(d.get("station", "CENTER")), 9), -float(d.get("margin", 0.0))))
    return voted


def decide_plc_error_outcome(
    error_policy: str,
    emg_active: bool,
    recovered_home: bool,
    err_code: int,
) -> dict[str, int]:
    """Decide final .130 PLC registers on an unrecoverable R2 cycle error."""
    if error_policy == "pass_through" and (not emg_active) and recovered_home:
        return {
            "M422": 0,
            "M423": 1,
            "M424": 0,
            "D420": 0,
            "D421": 2,
        }
    return {
        "M422": 0,
        "M423": 0,
        "M424": 1,
        "D420": int(err_code),
        "D421": 2,
    }


def evaluate_place_recovery_action(
    attempt: int,
    max_retries: int,
    op_state: int,
    holding_lid: bool,
    lid_visible_at_hover: bool,
    emg_active: bool,
) -> str:
    """Decide whether a faulted PLACE step can be retried cleanly or must abort."""
    if emg_active:
        return "abort_halt"
    if (not holding_lid) or (not lid_visible_at_hover):
        return "abort_drop"
    if attempt < max_retries and op_state in (2, 5, 6, 8, 14):
        return "retry"
    return "abort_exhausted"


class R2TuningStore:
    """Bounded online EMA self-tuning store with full audit history and 1-click rollback."""

    MAX_STATION_OFFSET_MM = 12.0
    MAX_PLACE_DELTA_MM = 6.0
    MAX_SEAT_OFFSET_MM = 5.0
    MIN_SCALE = 0.80
    MAX_SCALE = 1.20

    def __init__(
        self,
        cfg_dir: Path,
        base_place_xy: list[float],
        base_du_dz: float,
        base_dv_dz: float,
    ) -> None:
        self.cfg_dir = Path(cfg_dir)
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.tuning_path = self.cfg_dir / "r2_tuning.json"
        self.history_path = self.cfg_dir / "r2_tuning_history.jsonl"
        self.base_place_xy = [float(base_place_xy[0]), float(base_place_xy[1])]
        self.base_du_dz = float(base_du_dz)
        self.base_dv_dz = float(base_dv_dz)
        self.data: dict[str, Any] = self._default_data()
        self._load()

    def _default_data(self) -> dict[str, Any]:
        return {
            "station_offsets_mm": {},
            "place_xy_delta_mm": [0.0, 0.0],
            "seat_offset_mm": [0.0, 0.0],
            "du_dz_scale": 1.0,
            "dv_dz_scale": 1.0,
            "station_samples": {},
            "z_drift_samples": [],
            "updates": 0,
            "updated_at": None,
        }

    def _load(self) -> None:
        if not self.tuning_path.is_file():
            return
        try:
            raw = json.loads(self.tuning_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged = self._default_data()
                merged.update(raw)
                self.data = merged
        except Exception:
            self.data = self._default_data()

    def _save(self) -> None:
        self.tuning_path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _append_history(self, event: str, payload: dict[str, Any]) -> None:
        rec = {"ts": datetime.now().isoformat(timespec="seconds"), "event": event, **payload}
        with self.history_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def effective_du_dv(self) -> tuple[float, float]:
        du = self.base_du_dz * float(self.data.get("du_dz_scale", 1.0))
        dv = self.base_dv_dz * float(self.data.get("dv_dz_scale", 1.0))
        return round(du, 4), round(dv, 4)

    def effective_place_xy(self) -> list[float]:
        dx, dy = self.data.get("place_xy_delta_mm", [0.0, 0.0])
        return [round(self.base_place_xy[0] + float(dx), 2), round(self.base_place_xy[1] + float(dy), 2)]

    def nudge_seat_offset(self, dx_mm: float = 0.0, dy_mm: float = 0.0, reset: bool = False) -> dict[str, Any]:
        """Adjust persistent final-seating XY offset in mm (clamped to +-MAX_SEAT_OFFSET_MM)."""
        if reset:
            new_so = [0.0, 0.0]
        else:
            cur = self.data.get("seat_offset_mm", [0.0, 0.0])
            nx = _clamp(float(cur[0]) + float(dx_mm), -self.MAX_SEAT_OFFSET_MM, self.MAX_SEAT_OFFSET_MM)
            ny = _clamp(float(cur[1]) + float(dy_mm), -self.MAX_SEAT_OFFSET_MM, self.MAX_SEAT_OFFSET_MM)
            new_so = [round(nx, 2), round(ny, 2)]
        self.data["seat_offset_mm"] = new_so
        self.data["updates"] = int(self.data.get("updates", 0)) + 1
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._append_history("seat_offset_manual", {
            "delta_mm": [round(float(dx_mm), 2), round(float(dy_mm), 2)],
            "reset": bool(reset),
            "seat_offset_mm": new_so,
        })
        self._save()
        return self.snapshot()

    def sync_place_base(self, base_sig: str) -> bool:
        """Reset relative place deltas once when r2_place_pose.json base changes, preventing double-counting."""
        if self.data.get("place_base_sig") == base_sig:
            return False
        self.data["place_xy_delta_mm"] = [0.0, 0.0]
        self.data["seat_offset_mm"] = [0.0, 0.0]
        self.data["place_base_sig"] = str(base_sig)
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        return True

    def snapshot(self) -> dict[str, Any]:
        du, dv = self.effective_du_dv()
        return {
            "station_offsets_mm": {k: list(v) for k, v in (self.data.get("station_offsets_mm") or {}).items()},
            "place_xy_delta_mm": list(self.data.get("place_xy_delta_mm", [0.0, 0.0])),
            "seat_offset_mm": list(self.data.get("seat_offset_mm", [0.0, 0.0])),
            "effective_place_xy": self.effective_place_xy(),
            "du_dz_scale": float(self.data.get("du_dz_scale", 1.0)),
            "dv_dz_scale": float(self.data.get("dv_dz_scale", 1.0)),
            "effective_du_dv": [du, dv],
            "updates": int(self.data.get("updates", 0)),
            "updated_at": self.data.get("updated_at"),
        }

    def record_station_error(
        self,
        station: str,
        dx_mm: float,
        dy_mm: float,
        auto_apply: bool = True,
    ) -> dict[str, Any]:
        if station == "CENTER":
            return {"applied": False, "samples": 0, **self.snapshot()}
        samples_map = self.data.setdefault("station_samples", {})
        buf = list(samples_map.get(station, []))
        buf.append([round(float(dx_mm), 3), round(float(dy_mm), 3)])
        buf = buf[-20:]
        samples_map[station] = buf

        applied = False
        if auto_apply and len(buf) >= 3:
            mean_dx = sum(p[0] for p in buf[-3:]) / 3.0
            mean_dy = sum(p[1] for p in buf[-3:]) / 3.0
            cur = self.data.setdefault("station_offsets_mm", {}).get(station, [0.0, 0.0])
            alpha = 0.25
            nx = _clamp(float(cur[0]) + alpha * mean_dx, -self.MAX_STATION_OFFSET_MM, self.MAX_STATION_OFFSET_MM)
            ny = _clamp(float(cur[1]) + alpha * mean_dy, -self.MAX_STATION_OFFSET_MM, self.MAX_STATION_OFFSET_MM)
            self.data["station_offsets_mm"][station] = [round(nx, 3), round(ny, 3)]
            self.data["updates"] = int(self.data.get("updates", 0)) + 1
            self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
            self._append_history("station_offset_ema", {
                "station": station,
                "mean_err_mm": [round(mean_dx, 3), round(mean_dy, 3)],
                "new_offset_mm": self.data["station_offsets_mm"][station],
            })
            applied = True
        self._save()
        return {"applied": applied, "samples": len(buf), **self.snapshot()}

    def record_place_success(
        self,
        station: str,
        init_err_xy: tuple[float, float] | None = None,
        z_drift_px: tuple[float, float] | None = None,
        dz_mm: float = -22.0,
        final_place_xy: tuple[float, float] | None = None,
        seat_nudge_mm: tuple[float, float] | None = None,
        auto_apply: bool = True,
    ) -> dict[str, Any]:
        prev_updates = int(self.data.get("updates", 0))
        did_update = False

        if init_err_xy is not None:
            self.record_station_error(station, init_err_xy[0], init_err_xy[1], auto_apply=auto_apply)

        if z_drift_px is not None and abs(float(dz_mm)) > 1.0:
            zbuf = list(self.data.get("z_drift_samples", []))
            zbuf.append([round(float(z_drift_px[0]), 3), round(float(z_drift_px[1]), 3), round(float(dz_mm), 2)])
            zbuf = zbuf[-20:]
            self.data["z_drift_samples"] = zbuf
            if auto_apply and len(zbuf) >= 5:
                avg_du_corr = sum(it[0] / it[2] for it in zbuf[-5:]) / 5.0
                avg_dv_corr = sum(it[1] / it[2] for it in zbuf[-5:]) / 5.0
                prev_du = float(self.data.get("du_dz_scale", 1.0))
                prev_dv = float(self.data.get("dv_dz_scale", 1.0))
                du_scale = prev_du
                dv_scale = prev_dv
                if abs(self.base_du_dz) > 1e-6:
                    du_scale = _clamp(du_scale - 0.25 * (avg_du_corr / self.base_du_dz), self.MIN_SCALE, self.MAX_SCALE)
                if abs(self.base_dv_dz) > 1e-6:
                    dv_scale = _clamp(dv_scale - 0.25 * (avg_dv_corr / self.base_dv_dz), self.MIN_SCALE, self.MAX_SCALE)
                new_du = round(du_scale, 4)
                new_dv = round(dv_scale, 4)
                if (new_du, new_dv) != (round(prev_du, 4), round(prev_dv, 4)):
                    did_update = True
                self.data["du_dz_scale"] = new_du
                self.data["dv_dz_scale"] = new_dv
                self._append_history("parallax_scale_ema", {
                    "du_dz_scale": self.data["du_dz_scale"],
                    "dv_dz_scale": self.data["dv_dz_scale"],
                })

        if auto_apply and final_place_xy is not None:
            cur_d = self.data.get("place_xy_delta_mm", [0.0, 0.0])
            obs_dx = float(final_place_xy[0]) - self.base_place_xy[0]
            obs_dy = float(final_place_xy[1]) - self.base_place_xy[1]
            alpha_p = 0.15
            ndx = _clamp((1.0 - alpha_p) * float(cur_d[0]) + alpha_p * obs_dx, -self.MAX_PLACE_DELTA_MM, self.MAX_PLACE_DELTA_MM)
            ndy = _clamp((1.0 - alpha_p) * float(cur_d[1]) + alpha_p * obs_dy, -self.MAX_PLACE_DELTA_MM, self.MAX_PLACE_DELTA_MM)
            new_delta = [round(ndx, 3), round(ndy, 3)]
            if new_delta != [round(float(cur_d[0]), 3), round(float(cur_d[1]), 3)]:
                did_update = True
            self.data["place_xy_delta_mm"] = new_delta
            self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
            self._append_history("place_xy_ema", {"place_xy_delta_mm": self.data["place_xy_delta_mm"]})

        if auto_apply and seat_nudge_mm is not None and (abs(float(seat_nudge_mm[0])) > 1e-6 or abs(float(seat_nudge_mm[1])) > 1e-6):
            cur_s = self.data.get("seat_offset_mm", [0.0, 0.0])
            alpha_s = 0.5
            nsx = _clamp(float(cur_s[0]) + alpha_s * float(seat_nudge_mm[0]), -self.MAX_SEAT_OFFSET_MM, self.MAX_SEAT_OFFSET_MM)
            nsy = _clamp(float(cur_s[1]) + alpha_s * float(seat_nudge_mm[1]), -self.MAX_SEAT_OFFSET_MM, self.MAX_SEAT_OFFSET_MM)
            new_so = [round(nsx, 2), round(nsy, 2)]
            if new_so != [round(float(cur_s[0]), 2), round(float(cur_s[1]), 2)]:
                did_update = True
            self.data["seat_offset_mm"] = new_so
            self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
            self._append_history("seat_offset_ema", {
                "nudge_mm": [round(float(seat_nudge_mm[0]), 2), round(float(seat_nudge_mm[1]), 2)],
                "seat_offset_mm": new_so,
            })

        if did_update and int(self.data.get("updates", 0)) == prev_updates:
            self.data["updates"] = prev_updates + 1

        self._save()
        return self.snapshot()

    def rollback(self) -> dict[str, Any]:
        prev = self.snapshot()
        self.data = self._default_data()
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        self._append_history("rollback", {"previous": prev})
        return {"rolled_back": True, **self.snapshot()}


class R2CalibLearner:
    """Bounded Ridge-Affine + RBF residual learner for PICK (with TCP rz eccentricity) and PLACE fitting."""

    MAX_RESIDUAL_MM = 20.0
    RIDGE_LAMBDA = 0.25
    RBF_LENGTH_MM = 65.0
    RBF_LAMBDA = 1.5
    SCALE_XY_MM = 60.0

    def __init__(self, cfg_dir: Path) -> None:
        self.cfg_dir = Path(cfg_dir)
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.cfg_dir / "r2_calib_samples.json"
        self.data: dict[str, Any] = self._default_data()
        self._pick_model: dict[str, Any] | None = None
        self._loo_rmse_mm: float | None = None
        self._load()

    def _default_data(self) -> dict[str, Any]:
        return {
            "enabled": True,
            "pick_samples": [],
            "place_samples": [],
            "pick_z_station_mm": None,
            "pick_z_floor_mm": None,
            "station_pick_z_mm": {},
            "updated_at": None,
        }

    def _load(self) -> None:
        if self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged = self._default_data()
                    merged.update(raw)
                    self.data = merged
            except Exception:
                self.data = self._default_data()
        self._refit_pick()

    def _save(self) -> None:
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _center_samples(samples: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            s for s in samples
            if s.get("station") == "CENTER"
            and isinstance(s.get("base_xy"), (list, tuple)) and len(s["base_xy"]) >= 2
            and isinstance(s.get("true_xy"), (list, tuple)) and len(s["true_xy"]) >= 2
        ]

    @classmethod
    def _fit_pick_model(cls, center_samples: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(center_samples)
        if n == 0:
            return {"mode": "NONE"}
        bx = np.array([float(s["base_xy"][0]) for s in center_samples], dtype=np.float64)
        by = np.array([float(s["base_xy"][1]) for s in center_samples], dtype=np.float64)
        rz_rad = np.radians(np.array([float(s.get("target_rz", 0.0)) for s in center_samples], dtype=np.float64))
        rx = np.array([float(s["true_xy"][0]) for s in center_samples], dtype=np.float64) - bx
        ry = np.array([float(s["true_xy"][1]) for s in center_samples], dtype=np.float64) - by
        Y = np.column_stack([rx, ry])

        if n <= 3:
            return {
                "mode": "OFFSET",
                "offset": [float(np.mean(rx)), float(np.mean(ry))],
            }

        mx = float(np.mean(bx))
        my = float(np.mean(by))
        c_rz = np.cos(rz_rad)
        s_rz = np.sin(rz_rad)
        use_rz = bool(n >= 6 and (float(np.std(c_rz)) > 0.15 or float(np.std(s_rz)) > 0.15))

        cols = [
            np.ones(n, dtype=np.float64),
            (bx - mx) / cls.SCALE_XY_MM,
            (by - my) / cls.SCALE_XY_MM,
        ]
        if use_rz:
            cols.extend([c_rz, s_rz])
        Phi = np.column_stack(cols)
        d = Phi.shape[1]
        reg = np.diag([0.0] + [cls.RIDGE_LAMBDA] * (d - 1))
        try:
            W = np.linalg.solve(Phi.T @ Phi + reg, Phi.T @ Y)
        except np.linalg.LinAlgError:
            W, _, _, _ = np.linalg.lstsq(Phi.T @ Phi + reg + 1e-6 * np.eye(d), Phi.T @ Y, rcond=None)

        model: dict[str, Any] = {
            "mode": "RIDGE_AFFINE_RZ" if use_rz else "RIDGE_AFFINE",
            "mx": mx,
            "my": my,
            "use_rz": use_rz,
            "W": W,
        }

        if n >= 10:
            E = Y - Phi @ W
            pts = np.column_stack([bx, by])
            diff = pts[:, None, :] - pts[None, :, :]
            d2 = np.sum(diff * diff, axis=2)
            K = np.exp(-d2 / (2.0 * cls.RBF_LENGTH_MM * cls.RBF_LENGTH_MM))
            A_rbf = K + cls.RBF_LAMBDA * np.eye(n, dtype=np.float64)
            try:
                Alpha = np.linalg.solve(A_rbf, E)
            except np.linalg.LinAlgError:
                Alpha, _, _, _ = np.linalg.lstsq(A_rbf, E, rcond=None)
            model["mode"] = "AFFINE_RBF"
            model["pts"] = pts
            model["Alpha"] = Alpha

        return model

    @classmethod
    def _eval_pick_model(
        cls,
        model: dict[str, Any] | None,
        query_xy: tuple[float, float],
        query_rz: float,
    ) -> tuple[float, float]:
        if not model or model.get("mode") == "NONE":
            return 0.0, 0.0
        mode = model["mode"]
        if mode == "OFFSET":
            off = model["offset"]
            return (
                _clamp(float(off[0]), -cls.MAX_RESIDUAL_MM, cls.MAX_RESIDUAL_MM),
                _clamp(float(off[1]), -cls.MAX_RESIDUAL_MM, cls.MAX_RESIDUAL_MM),
            )
        qx, qy = float(query_xy[0]), float(query_xy[1])
        feats = [1.0, (qx - model["mx"]) / cls.SCALE_XY_MM, (qy - model["my"]) / cls.SCALE_XY_MM]
        if model.get("use_rz"):
            rad = math.radians(float(query_rz))
            feats.extend([math.cos(rad), math.sin(rad)])
        phi_q = np.array(feats, dtype=np.float64)
        pred = phi_q @ model["W"]
        if mode == "AFFINE_RBF":
            pts = model["pts"]
            dx = pts[:, 0] - qx
            dy = pts[:, 1] - qy
            k_q = np.exp(-(dx * dx + dy * dy) / (2.0 * cls.RBF_LENGTH_MM * cls.RBF_LENGTH_MM))
            pred = pred + k_q @ model["Alpha"]
        return (
            _clamp(float(pred[0]), -cls.MAX_RESIDUAL_MM, cls.MAX_RESIDUAL_MM),
            _clamp(float(pred[1]), -cls.MAX_RESIDUAL_MM, cls.MAX_RESIDUAL_MM),
        )

    @classmethod
    def _fit_and_predict_pick(
        cls,
        samples: list[dict[str, Any]],
        query_xy: tuple[float, float],
        query_rz: float,
    ) -> tuple[tuple[float, float], str]:
        center = cls._center_samples(samples)
        model = cls._fit_pick_model(center)
        return cls._eval_pick_model(model, query_xy, query_rz), str(model.get("mode", "NONE"))

    def _refit_pick(self) -> None:
        center = self._center_samples(list(self.data.get("pick_samples") or []))
        self._pick_model = self._fit_pick_model(center)
        if len(center) >= 2:
            eval_set = center[-80:]
            sq_errs: list[float] = []
            for i, s in enumerate(eval_set):
                train = eval_set[:i] + eval_set[i + 1:]
                m = self._fit_pick_model(train)
                pdx, pdy = self._eval_pick_model(m, (float(s["base_xy"][0]), float(s["base_xy"][1])), float(s.get("target_rz", 0.0)))
                trx = float(s["true_xy"][0]) - float(s["base_xy"][0])
                try_ = float(s["true_xy"][1]) - float(s["base_xy"][1])
                err = math.hypot(pdx - trx, pdy - try_)
                sq_errs.append(err * err)
            self._loo_rmse_mm = round(math.sqrt(sum(sq_errs) / len(sq_errs)), 2)
        else:
            self._loo_rmse_mm = None

    def _recompute_pick_z(self) -> None:
        st_z: list[float] = []
        per_st: dict[str, list[float]] = {}
        fl_z: list[float] = []
        for s in (self.data.get("pick_samples") or []):
            if not s.get("z_verified"):
                continue
            tz = float(s.get("true_z", 0.0))
            st = str(s.get("station", ""))
            if st == "CENTER":
                if 268.0 <= tz <= 300.0:
                    fl_z.append(tz)
            elif 275.0 <= tz <= 310.0:
                st_z.append(tz)
                per_st.setdefault(st, []).append(tz)
        self.data["pick_z_station_mm"] = round(float(np.median(st_z)), 2) if st_z else None
        self.data["pick_z_floor_mm"] = round(float(np.median(fl_z)), 2) if fl_z else None
        self.data["station_pick_z_mm"] = {k: round(float(np.median(vs)), 2) for k, vs in per_st.items() if vs}

    def predict_pick_residual(self, base_xy: tuple[float, float], target_rz: float) -> tuple[float, float]:
        if not self.data.get("enabled", True) or not self._pick_model:
            return 0.0, 0.0
        dx, dy = self._eval_pick_model(self._pick_model, base_xy, target_rz)
        return round(dx, 3), round(dy, 3)

    def add_pick_sample(
        self,
        station: str,
        raw_xy: list[float],
        base_xy: list[float],
        target_rz: float,
        true_xy: list[float],
        true_rz: float,
        true_z: float,
        z_verified: bool = False,
    ) -> dict[str, Any]:
        ts_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        sample = {
            "id": f"pk_{ts_id}",
            "ts": datetime.now().isoformat(timespec="seconds"),
            "station": str(station),
            "raw_xy": [round(float(raw_xy[0]), 2), round(float(raw_xy[1]), 2)],
            "base_xy": [round(float(base_xy[0]), 2), round(float(base_xy[1]), 2)],
            "target_rz": round(float(target_rz), 2),
            "true_xy": [round(float(true_xy[0]), 2), round(float(true_xy[1]), 2)],
            "true_rz": round(float(true_rz), 2),
            "true_z": round(float(true_z), 2),
            "z_verified": bool(z_verified),
            "err_mm": [
                round(float(true_xy[0]) - float(base_xy[0]), 2),
                round(float(true_xy[1]) - float(base_xy[1]), 2),
            ],
        }
        buf = list(self.data.get("pick_samples") or [])
        buf.append(sample)
        self.data["pick_samples"] = buf[-100:]
        self._recompute_pick_z()
        self._refit_pick()
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        return {"sample": sample, **self.summary()}

    def add_place_sample(
        self,
        housing_origin_px: list[float],
        lid_px: list[float],
        curr_z_mm: float,
        robot_xy: list[float],
        true_xy: list[float],
        true_z: float | None = None,
        z_verified: bool = False,
    ) -> dict[str, Any]:
        ts_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        sample = {
            "id": f"pl_{ts_id}",
            "ts": datetime.now().isoformat(timespec="seconds"),
            "housing_origin_px": [round(float(housing_origin_px[0]), 2), round(float(housing_origin_px[1]), 2)],
            "lid_px": [round(float(lid_px[0]), 2), round(float(lid_px[1]), 2)],
            "curr_z_mm": round(float(curr_z_mm), 2),
            "robot_xy": [round(float(robot_xy[0]), 2), round(float(robot_xy[1]), 2)],
            "true_xy": [round(float(true_xy[0]), 2), round(float(true_xy[1]), 2)],
            "true_z": round(float(true_z), 2) if true_z is not None else None,
            "z_verified": bool(z_verified),
            "corr_mm": [
                round(float(true_xy[0]) - float(robot_xy[0]), 2),
                round(float(true_xy[1]) - float(robot_xy[1]), 2),
            ],
        }
        buf = list(self.data.get("place_samples") or [])
        buf.append(sample)
        self.data["place_samples"] = buf[-80:]
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        return {"sample": sample, **self.summary()}

    def fit_place_params(
        self,
        base_j_inv: np.ndarray,
        du_dz: float,
        dv_dz: float,
        base_seat_z: float,
        lid_h_mm: float = 24.8,
    ) -> dict[str, Any]:
        samples = list(self.data.get("place_samples") or [])
        n = len(samples)
        if n == 0:
            return {"ok": False, "n_samples": 0}
        base_j = np.asarray(base_j_inv, dtype=np.float64)
        J_base = np.linalg.inv(base_j)

        z_vals = [
            float(s["true_z"])
            for s in samples
            if s.get("z_verified") and s.get("true_z") is not None and 268.0 <= float(s["true_z"]) <= 278.0
        ]
        seat_z = round(float(np.median(z_vals)), 2) if z_vals else float(base_seat_z)

        off_us: list[float] = []
        off_vs: list[float] = []
        txs: list[float] = []
        tys: list[float] = []
        dzs: list[float] = []
        dxys: list[list[float]] = []

        for s in samples:
            ou, ov = float(s["housing_origin_px"][0]), float(s["housing_origin_px"][1])
            lu, lv = float(s["lid_px"][0]), float(s["lid_px"][1])
            curr_z = float(s["curr_z_mm"])
            dz_i = (curr_z - seat_z) + float(lid_h_mm)
            dxy_i = [float(s["true_xy"][0]) - float(s["robot_xy"][0]), float(s["true_xy"][1]) - float(s["robot_xy"][1])]
            du_i, dv_i = J_base @ np.array(dxy_i, dtype=np.float64)
            off_us.append(lu - ou - float(du_dz) * dz_i + float(du_i))
            off_vs.append(lv - ov - float(dv_dz) * dz_i + float(dv_i))
            txs.append(float(s["true_xy"][0]))
            tys.append(float(s["true_xy"][1]))
            dzs.append(dz_i)
            dxys.append(dxy_i)

        off_u = round(float(np.median(off_us)), 2)
        off_v = round(float(np.median(off_vs)), 2)
        place_xy = [round(float(np.median(txs)), 2), round(float(np.median(tys)), 2)]

        eus = np.array(
            [(float(s["housing_origin_px"][0]) + off_u + float(du_dz) * dzs[i]) - float(s["lid_px"][0]) for i, s in enumerate(samples)],
            dtype=np.float64,
        )
        evs = np.array(
            [(float(s["housing_origin_px"][1]) + off_v + float(dv_dz) * dzs[i]) - float(s["lid_px"][1]) for i, s in enumerate(samples)],
            dtype=np.float64,
        )
        dxy_arr = np.array(dxys, dtype=np.float64)

        J_new = base_j.copy()
        if n >= 4 and float(np.std(eus)) > 1.5 and float(np.std(evs)) > 1.5:
            lam = 4.0
            A = np.column_stack([eus, evs])
            delta_dxy = dxy_arr - (A @ base_j.T)
            try:
                dJ_T = np.linalg.solve(A.T @ A + lam * np.eye(2, dtype=np.float64), A.T @ delta_dxy)
            except np.linalg.LinAlgError:
                dJ_T, _, _, _ = np.linalg.lstsq(A.T @ A + lam * np.eye(2, dtype=np.float64), A.T @ delta_dxy, rcond=None)
            J_cand = base_j + dJ_T.T
            for r in range(2):
                for c in range(2):
                    bv = float(base_j[r, c])
                    margin = 0.25 * abs(bv) + 0.05
                    J_new[r, c] = _clamp(float(J_cand[r, c]), bv - margin, bv + margin)

        pred_dxy = np.column_stack([eus, evs]) @ J_new.T
        errs = np.linalg.norm(pred_dxy - dxy_arr, axis=1)
        rmse_mm = float(np.sqrt(np.mean(errs * errs))) if errs.size else 0.0

        return {
            "ok": True,
            "n_samples": n,
            "housing_tpl_to_4mag": [off_u, off_v],
            "place_xy": place_xy,
            "j_inv_place": [
                [round(float(J_new[0, 0]), 4), round(float(J_new[0, 1]), 4)],
                [round(float(J_new[1, 0]), 4), round(float(J_new[1, 1]), 4)],
            ],
            "seat_z_mm": seat_z,
            "rmse_mm": round(rmse_mm, 2),
        }

    def delete_sample(self, kind: str, sample_id: str) -> dict[str, Any]:
        if kind == "pick":
            key = "pick_samples"
        elif kind == "place":
            key = "place_samples"
        else:
            raise ValueError(f"허용되지 않는 샘플 종류: {kind}")
        before = list(self.data.get(key) or [])
        after = [s for s in before if str(s.get("id")) != str(sample_id)]
        if len(after) == len(before):
            raise FileNotFoundError(f"샘플을 찾을 수 없습니다: {sample_id}")
        self.data[key] = after
        if kind == "pick":
            self._recompute_pick_z()
            self._refit_pick()
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        return {"deleted": sample_id, **self.summary()}

    def set_enabled(self, enabled: bool) -> dict[str, Any]:
        self.data["enabled"] = bool(enabled)
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save()
        return self.summary()

    def reset_all(self) -> dict[str, Any]:
        self.data = self._default_data()
        self.data["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._pick_model = {"mode": "NONE"}
        self._loo_rmse_mm = None
        self._save()
        return self.summary()

    def summary(self) -> dict[str, Any]:
        pick_list = list(self.data.get("pick_samples") or [])
        place_list = list(self.data.get("place_samples") or [])
        center_cnt = len(self._center_samples(pick_list))
        return {
            "enabled": bool(self.data.get("enabled", True)),
            "pick_count": len(pick_list),
            "pick_center_count": center_cnt,
            "pick_model_mode": str((self._pick_model or {}).get("mode", "NONE")),
            "pick_loo_rmse_mm": self._loo_rmse_mm,
            "place_count": len(place_list),
            "pick_z_station_mm": self.data.get("pick_z_station_mm"),
            "pick_z_floor_mm": self.data.get("pick_z_floor_mm"),
            "station_pick_z_mm": dict(self.data.get("station_pick_z_mm") or {}),
            "recent_pick": list(reversed(pick_list[-8:])),
            "recent_place": list(reversed(place_list[-8:])),
            "updated_at": self.data.get("updated_at"),
        }


class IncidentRecorder:
    """Captures full trajectory, camera frames, and human/AI-readable diagnosis reports on PLACE faults."""

    MAX_FRAMES = 16

    def __init__(self, incidents_dir: Path) -> None:
        self.incidents_dir = Path(incidents_dir)
        self.incidents_dir.mkdir(parents=True, exist_ok=True)
        self._t0 = 0.0
        self._meta: dict[str, Any] = {}
        self._events: list[dict[str, Any]] = []
        self._frames: list[tuple[str, bytes]] = []

    def begin_cycle(self, meta: dict[str, Any] | None = None) -> None:
        self._t0 = datetime.now().timestamp()
        self._meta = dict(meta or {})
        self._events = []
        self._frames = []

    def add_event(self, stage: str, data: dict[str, Any] | None = None) -> None:
        now = datetime.now()
        self._events.append({
            "ts": now.isoformat(timespec="milliseconds"),
            "t_rel_s": round(now.timestamp() - self._t0, 3),
            "stage": stage,
            **(data or {}),
        })

    def add_frame(self, name: str, bgr: np.ndarray | None) -> None:
        if bgr is None or not isinstance(bgr, np.ndarray) or bgr.size == 0:
            return
        safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        if not safe_name.lower().endswith(".jpg"):
            safe_name += ".jpg"
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not ok:
            return
        if len(self._frames) >= self.MAX_FRAMES:
            self._frames.pop(0)
        self._frames.append((safe_name, buf.tobytes()))

    @staticmethod
    def diagnose(reason: str, events: list[dict[str, Any]]) -> tuple[str, list[str], str]:
        findings: list[str] = []
        cats: list[str] = []

        low_corr = [
            e for e in events
            if (e.get("housing_corr") is not None and float(e["housing_corr"]) < 0.60)
            or (e.get("lid_corr") is not None and float(e["lid_corr"]) < 0.65)
        ]
        if low_corr:
            cats.append("TEMPLATE_MISMATCH")
            last = low_corr[-1]
            findings.append(
                f"매칭 상관계수 저하 감지 (housing_corr={last.get('housing_corr')}, lid_corr={last.get('lid_corr')}) → 조명/초점 변화 또는 큰 편심 가능성"
            )

        z310 = [e for e in events if e.get("stage") == "PLACE_SERVO" and abs(float(e.get("z_lvl", 0.0)) - 310.0) < 5.0 and e.get("err_px")]
        z288 = [e for e in events if e.get("stage") == "PLACE_SERVO" and abs(float(e.get("z_lvl", 0.0)) - 288.0) < 5.0 and e.get("err_px")]
        if z310 and z288:
            epx = z288[0]["err_px"]
            drift_px = math.hypot(float(epx[0]), float(epx[1]))
            if drift_px > 5.0:
                cats.append("PARALLAX_DRIFT")
                findings.append(f"Z=310 수렴 후 Z=288 하강 직후 잔여 오차 {drift_px:.1f}px ({epx}) 발생 → DU_DZ/DV_DZ 시차 계수 드리프트 의심")

        init_servo = [e for e in events if e.get("stage") == "PLACE_SERVO" and e.get("corr_xy_mm")]
        if init_servo:
            c0 = init_servo[0]["corr_xy_mm"]
            mag0 = math.hypot(float(c0[0]), float(c0[1]))
            if mag0 > 22.0 or any(e.get("clamp_hit") for e in init_servo):
                cats.append("EXCESSIVE_PICK_ECCENTRICITY")
                findings.append(f"초기 PLACE 서보 오차 {mag0:.2f}mm ({c0}) 과다 → 픽업 편심 또는 원근 시차 오프셋 보정 필요")

        fault_ev = [e for e in events if e.get("stage") in ("SEAT_PRESS", "FAULT") and e.get("op_state") in (2, 8, 14)]
        if fault_ev or "TORQUE" in reason.upper() or "VIOLATE" in reason.upper() or "SEAT" in reason.upper():
            last_f = fault_ev[-1] if fault_ev else (events[-1] if events else {})
            z_at = float((last_f.get("p") or [0, 0, 0])[2]) if last_f.get("p") else None
            if z_at is None or (270.0 <= z_at <= 286.0):
                cats.append("SEAT_COLLISION_OR_TORQUE")
                findings.append(f"안착 하강 구간(Z={z_at})에서 로봇 안전장치 가동(op_state={last_f.get('op_state')}) → 셀 모서리 간섭 또는 잔여 XY 오차 의심")

        if not findings:
            cats.append("GENERAL_PLACE_FAULT")
            findings.append(f"PLACE/안착 단계 오류 발생: {reason}")

        category = "+".join(dict.fromkeys(cats))
        rec_parts = []
        if "TEMPLATE_MISMATCH" in cats:
            rec_parts.append("조명 반사 및 tpl_housing_4mag / tpl_lid_4hole 상관계수 확인")
        if "PARALLAX_DRIFT" in cats:
            rec_parts.append("DU_DZ/DV_DZ 시차 스케일 보정 또는 Z=288 서보 반복 상한 활용")
        if "EXCESSIVE_PICK_ECCENTRICITY" in cats:
            rec_parts.append("해당 픽업 스테이션 오프셋(station_offsets_mm) EMA 자동 반영 또는 호모그래피 재확인")
        if "SEAT_COLLISION_OR_TORQUE" in cats:
            rec_parts.append("안착 직전 잔여 XY 오차 허용치(<=1.2mm) 축소 및 press_speed 2% 감속 재시도")
        recommendation = " / ".join(rec_parts) if rec_parts else "블랙박스 프레임 및 궤적 JSON 확인"
        return category, findings, recommendation

    def save_incident(self, reason: str, summary: dict[str, Any] | None = None) -> dict[str, Any]:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_reason = re.sub(r"[^A-Za-z0-9_-]", "_", reason)[:40] or "PLACE_FAULT"
        inc_id = f"{ts}_{safe_reason}"
        folder = self.incidents_dir / inc_id
        frames_dir = folder / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        frame_names: list[str] = []
        for idx, (fname, jpg_bytes) in enumerate(self._frames, start=1):
            out_name = f"{idx:02d}_{fname}"
            (frames_dir / out_name).write_bytes(jpg_bytes)
            frame_names.append(out_name)

        category, findings, recommendation = self.diagnose(reason, self._events)
        traj_payload = {
            "id": inc_id,
            "ts": datetime.now().isoformat(timespec="seconds"),
            "reason": reason,
            "category": category,
            "findings": findings,
            "recommendation": recommendation,
            "cycle_meta": self._meta,
            "summary": summary or {},
            "frames": frame_names,
            "events": self._events,
        }
        (folder / "trajectory.json").write_text(json.dumps(traj_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        md_lines = [
            f"# R2 PLACE 장애 자동 진단 리포트 ({inc_id})",
            "",
            f"- **발생 시각**: {traj_payload['ts']}",
            f"- **오류 사유**: `{reason}`",
            f"- **자동 원인 분류**: `{category}`",
            f"- **권장 조치**: {recommendation}",
            "",
            "## 원인 분석 요약",
            *[f"- {f}" for f in findings],
            "",
            "## 사이클 메타 정보",
            "```json",
            json.dumps(self._meta, ensure_ascii=False, indent=2),
            "```",
            "",
            f"## 궤적 이벤트 로그 ({len(self._events)}건)",
            "| t(s) | Stage | 요약 |",
            "| ---: | --- | --- |",
        ]
        for ev in self._events:
            brief = {k: v for k, v in ev.items() if k not in ("ts", "t_rel_s", "stage")}
            md_lines.append(f"| {ev.get('t_rel_s', 0):.2f} | {ev.get('stage')} | `{json.dumps(brief, ensure_ascii=False)[:140]}` |")
        if frame_names:
            md_lines.extend(["", "## 저장된 프레임", *[f"- `frames/{fn}`" for fn in frame_names]])

        report_md = "\n".join(md_lines) + "\n"
        (folder / "diagnosis_report.md").write_text(report_md, encoding="utf-8")
        return {
            "id": inc_id,
            "ts": traj_payload["ts"],
            "reason": reason,
            "category": category,
            "recommendation": recommendation,
            "path": str(folder),
        }

    def list_incidents(self, limit: int = 15) -> list[dict[str, Any]]:
        if not self.incidents_dir.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for p in sorted(self.incidents_dir.iterdir(), key=lambda x: x.name, reverse=True):
            if not p.is_dir():
                continue
            tj = p / "trajectory.json"
            if not tj.is_file():
                continue
            try:
                meta = json.loads(tj.read_text(encoding="utf-8"))
                items.append({
                    "id": meta.get("id", p.name),
                    "ts": meta.get("ts"),
                    "reason": meta.get("reason"),
                    "category": meta.get("category"),
                    "recommendation": meta.get("recommendation"),
                    "frames_count": len(meta.get("frames") or []),
                })
            except Exception:
                continue
            if len(items) >= limit:
                break
        return items

    def read_incident(self, inc_id: str) -> dict[str, Any]:
        target = (self.incidents_dir / inc_id).resolve()
        if not target.is_relative_to(self.incidents_dir.resolve()) or not target.is_dir():
            raise FileNotFoundError(f"Incident not found: {inc_id}")
        tj = target / "trajectory.json"
        md = target / "diagnosis_report.md"
        traj = json.loads(tj.read_text(encoding="utf-8")) if tj.is_file() else {}
        report_md = md.read_text(encoding="utf-8") if md.is_file() else ""
        return {"id": target.name, "trajectory": traj, "report_md": report_md}


def _load_onnx_backend(path: Path) -> tuple[Any, str, Any, str]:
    """Load an ONNX model preferring onnxruntime with cv2.dnn fallback."""
    if not path.is_file():
        return None, "", None, "none"
    try:
        import onnxruntime as ort  # type: ignore

        sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        return sess, sess.get_inputs()[0].name, None, "onnxruntime"
    except Exception:
        pass
    try:
        net = cv2.dnn.readNetFromONNX(str(path))
        return None, "", net, "cv2.dnn"
    except Exception:
        return None, "", None, "none"


def _run_onnx_blob(ort_sess: Any, ort_in: str, dnn_net: Any, blob: np.ndarray) -> np.ndarray:
    """Execute one forward pass on whichever ONNX backend is loaded."""
    if ort_sess is not None:
        return ort_sess.run(None, {ort_in: blob.astype(np.float32)})[0]
    dnn_net.setInput(blob)
    return dnn_net.forward()


class OnnxLidPoseDetector:
    """2-stage ONNX detector: YOLO11n-pose box proposal + H-rectified Stage-2 orientation CNN."""

    ORIENT_SZ = 96
    ORIENT_SPAN_MM = 96.0

    def __init__(self, model_path: Path, conf_thresh: float = 0.45, input_size: int = 640) -> None:
        self.model_path = Path(model_path)
        self.orient_path = self.model_path.with_name("lid_orient.onnx")
        self.conf_thresh = conf_thresh
        self.input_size = input_size
        self._ort: Any = None
        self._ort_in: str = ""
        self._net: Any = None
        self._orient_ort: Any = None
        self._orient_in: str = ""
        self._orient_net: Any = None
        self.backend: str = "none"
        self.orient_backend: str = "none"
        self.reload()

    def reload(self) -> bool:
        self._ort, self._ort_in, self._net, self.backend = _load_onnx_backend(self.model_path)
        if self.available:
            self._orient_ort, self._orient_in, self._orient_net, self.orient_backend = _load_onnx_backend(self.orient_path)
        else:
            self._orient_ort, self._orient_in, self._orient_net, self.orient_backend = None, "", None, "none"
        return self.available

    @property
    def available(self) -> bool:
        return (self._ort is not None) or (self._net is not None)

    @property
    def orient_available(self) -> bool:
        return (self._orient_ort is not None) or (self._orient_net is not None)

    def _refine_with_orient(
        self,
        img_bgr: np.ndarray,
        H: np.ndarray,
        H_inv: np.ndarray,
        rx0: float,
        ry0: float,
    ) -> tuple[float, float, float, float, float, float, float, float] | None:
        """Warp lid to 96x96 top-down robot-XY square and infer fine XY offset + pogo vector."""
        if not self.orient_available:
            return None
        sz = self.ORIENT_SZ
        s = float(sz) / self.ORIENT_SPAN_MM
        M_p2r = np.array([
            [1.0 / s, 0.0, rx0 - (sz / 2.0) / s],
            [0.0, -1.0 / s, ry0 + (sz / 2.0) / s],
            [0.0, 0.0, 1.0],
        ], dtype=np.float64)
        patch = cv2.warpPerspective(
            img_bgr,
            H_inv @ M_p2r,
            (sz, sz),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )
        s_sum = 0.0
        c_sum = 0.0
        dx_sum = 0.0
        dy_sum = 0.0
        n_ok = 0
        for k_rot in range(4):
            p_rot = patch if k_rot == 0 else np.rot90(patch, k_rot)
            blob = cv2.dnn.blobFromImage(p_rot, 1.0 / 255.0, (sz, sz), swapRB=True, crop=False)
            out = np.asarray(_run_onnx_blob(self._orient_ort, self._orient_in, self._orient_net, blob)).reshape(-1)
            if out.size < 4:
                continue
            sa, ca = float(out[0]), float(out[1])
            nm = math.hypot(sa, ca)
            if nm < 1e-6:
                continue
            sa /= nm
            ca /= nm
            dx_k = _clamp(float(out[2]) * 10.0, -12.0, 12.0)
            dy_k = _clamp(float(out[3]) * 10.0, -12.0, 12.0)
            if k_rot == 1:
                sa, ca = ca, -sa
                dx_k, dy_k = dy_k, -dx_k
            elif k_rot == 2:
                sa, ca = -sa, -ca
                dx_k, dy_k = -dx_k, -dy_k
            elif k_rot == 3:
                sa, ca = -ca, sa
                dx_k, dy_k = -dy_k, dx_k
            s_sum += sa
            c_sum += ca
            dx_sum += dx_k
            dy_sum += dy_k
            n_ok += 1
        if n_ok == 0:
            return None
        norm = math.hypot(s_sum, c_sum)
        if norm < 1e-6:
            return None
        sin_a = s_sum / norm
        cos_a = c_sum / norm
        dx_mm = _clamp(dx_sum / n_ok, -12.0, 12.0)
        dy_mm = _clamp(dy_sum / n_ok, -12.0, 12.0)
        rx = rx0 + dx_mm
        ry = ry0 + dy_mm
        pts_rb = np.array([[[rx, ry]], [[rx + 26.0 * sin_a, ry + 26.0 * cos_a]]], dtype=np.float32)
        px = cv2.perspectiveTransform(pts_rb, H_inv).reshape(2, 2)
        return rx, ry, sin_a, cos_a, float(px[0][0]), float(px[0][1]), float(px[1][0]), float(px[1][1])

    def detect(
        self,
        img_bgr: np.ndarray,
        H: np.ndarray,
        stations: dict[str, tuple[float, float]],
        place_rz: float,
        hdata: dict[str, Any],
        tuning_snap: dict[str, Any] | None = None,
        pick_residual_fn: Any | None = None,
    ) -> list[dict[str, Any]]:
        if not self.available:
            return []
        try:
            ih, iw = img_bgr.shape[:2]
            sz = self.input_size
            scale = min(sz / iw, sz / ih)
            nw, nh = int(round(iw * scale)), int(round(ih * scale))
            resized = cv2.resize(img_bgr, (nw, nh))
            canvas = np.full((sz, sz, 3), 114, dtype=np.uint8)
            pad_x, pad_y = (sz - nw) // 2, (sz - nh) // 2
            canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = resized

            blob = cv2.dnn.blobFromImage(canvas, 1.0 / 255.0, (sz, sz), swapRB=True, crop=False)
            out = _run_onnx_blob(self._ort, self._ort_in, self._net, blob)
            preds = np.squeeze(out)
            if preds.ndim != 2:
                return []
            if preds.shape[0] < preds.shape[1] and preds.shape[0] <= 32:
                preds = preds.T
            if preds.shape[1] < 9:
                return []

            preds = preds[preds[:, 4] >= self.conf_thresh]
            if preds.shape[0] == 0:
                return []

            has_vis = preds.shape[1] >= 11
            boxes, confs, kpts, bcenters = [], [], [], []
            for row in preds:
                conf = float(row[4])
                cx_s, cy_s, bw_s, bh_s = float(row[0]), float(row[1]), float(row[2]), float(row[3])
                x0 = (cx_s - bw_s / 2.0 - pad_x) / scale
                y0 = (cy_s - bh_s / 2.0 - pad_y) / scale
                boxes.append([x0, y0, bw_s / scale, bh_s / scale])
                bcenters.append(((cx_s - pad_x) / scale, (cy_s - pad_y) / scale))
                confs.append(conf)
                kx0 = (float(row[5]) - pad_x) / scale
                ky0 = (float(row[6]) - pad_y) / scale
                kx1 = (float(row[8 if has_vis else 7]) - pad_x) / scale
                ky1 = (float(row[9 if has_vis else 8]) - pad_y) / scale
                kpts.append(((kx0, ky0), (kx1, ky1)))

            H_inv: np.ndarray | None = None
            if self.orient_available and ih >= 64 and iw >= 64 and abs(float(np.linalg.det(H))) > 1e-9:
                try:
                    H_inv = np.linalg.inv(H.astype(np.float64))
                except Exception:
                    H_inv = None

            idxs = cv2.dnn.NMSBoxes(boxes, confs, self.conf_thresh, 0.45)
            dets: list[dict[str, Any]] = []
            for raw_i in np.array(idxs).reshape(-1):
                i = int(raw_i)
                x0, y0, bw, bh = boxes[i]
                bcx, bcy = bcenters[i]
                (cx, cy), (ex, ey) = kpts[i]
                edge_tag = "POSE"

                refined = None
                if H_inv is not None:
                    box_rb = cv2.perspectiveTransform(np.array([[[bcx, bcy]]], dtype=np.float32), H).reshape(2)
                    try:
                        refined = self._refine_with_orient(img_bgr, H, H_inv, float(box_rb[0]), float(box_rb[1]))
                    except Exception:
                        refined = None

                if refined is not None:
                    rx, ry, sin_a, cos_a, cx, cy, ex, ey = refined
                    bearing = math.degrees(math.atan2(sin_a, cos_a))
                    edge_tag = "POSE2"
                else:
                    pts = np.array([[[cx, cy]], [[ex, ey]]], dtype=np.float32)
                    rb = cv2.perspectiveTransform(pts, H).reshape(2, 2)
                    rx, ry = float(rb[0][0]), float(rb[0][1])
                    vec = rb[1] - rb[0]
                    bearing = math.degrees(math.atan2(float(vec[0]), float(vec[1])))

                target_rz = wrap_deg(place_rz - bearing)

                best_st = classify_lid_station((float(cx), float(cy)), (rx, ry), stations, hdata)
                base_x, base_y = compute_base_pick_xy(best_st, (rx, ry), hdata, tuning_snap)
                pick_x, pick_y, pick_z, eff_rz = resolve_pick_target(
                    best_st, (rx, ry), target_rz, place_rz, hdata, tuning_snap, pick_residual_fn=pick_residual_fn
                )
                box = np.array([[x0, y0], [x0 + bw, y0], [x0 + bw, y0 + bh], [x0, y0 + bh]], dtype=np.float32)
                dets.append({
                    "station": best_st,
                    "center_px": [round(float(cx), 1), round(float(cy), 1)],
                    "robot_xy": [pick_x, pick_y],
                    "base_robot_xy": [base_x, base_y],
                    "raw_robot_xy": [round(rx, 2), round(ry, 2)],
                    "pick_z_mm": pick_z,
                    "bearing_deg": round(bearing, 2),
                    "target_rz": eff_rz,
                    "edge": edge_tag,
                    "margin": round(confs[i] * 100.0, 2),
                    "box": box,
                    "edge_mid": np.array([ex, ey], dtype=np.float32),
                })
            dets.sort(key=lambda d: (ORDER_MAP.get(d["station"], 9), -d["margin"]))
            return dets
        except Exception:
            self._ort = None
            self._net = None
            return []
