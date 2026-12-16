"""Vision2Judge (OpenCV side lid presence + lid edge height) and shared image helpers."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

try:
    import cv2
except ImportError:  # pragma: no cover - optional before setup.ps1
    cv2 = None  # type: ignore[assignment]

RES_IDLE, RES_PASS, RES_NG = 0, 1, 2
NG_OK = 0
NG_V2_LID_MISSING, NG_V2_LID_LIFTED = 201, 202
# 203 (WRONG_DIR) is retired: the keyed pack cannot seat in a wrong orientation, so it shows up as 202.
NG_SYSTEM_ERR = 999

NG_LABELS: dict[int, str] = {
    NG_OK: "OK (PASS)",
    NG_V2_LID_MISSING: "LID_MISSING",
    NG_V2_LID_LIFTED: "LID_LIFTED / WRONG_DIR (edge height)",
    NG_SYSTEM_ERR: "SYSTEM_ERROR",
}


def imdecode_bytes(data: bytes) -> np.ndarray:
    """Decode raw image bytes into a BGR uint8 numpy array."""
    if cv2 is not None:
        arr = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is not None:
            return img
    with Image.open(io.BytesIO(data)) as pil_img:
        rgb = pil_img.convert("RGB")
        return np.array(rgb)[:, :, ::-1].copy()


def imread_unicode(path: str | Path) -> np.ndarray | None:
    """Read an image file (supports non-ASCII paths on Windows) as BGR uint8."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        return imdecode_bytes(p.read_bytes())
    except Exception:
        return None


def imwrite_unicode(path: str | Path, img: np.ndarray, quality: int = 92) -> bool:
    """Write a BGR uint8 image to disk safely (supports non-ASCII paths)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ext = p.suffix.lower() or ".jpg"
    if cv2 is not None:
        params = [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in {".jpg", ".jpeg"} else []
        ok, buf = cv2.imencode(ext, img, params)
        if not ok:
            return False
        buf.tofile(str(p))
        return True
    rgb = img[:, :, ::-1]
    pil_img = Image.fromarray(rgb)
    save_kwargs = {"quality": quality} if ext in {".jpg", ".jpeg"} else {}
    pil_img.save(str(p), **save_kwargs)
    return True


def _bgr_to_blur_gray(frame: np.ndarray) -> np.ndarray:
    """Convert BGR frame to 3x3 Gaussian-blurred grayscale uint8 image."""
    if cv2 is not None:
        return cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    b = frame[:, :, 0].astype(np.float32)
    g = frame[:, :, 1].astype(np.float32)
    r = frame[:, :, 2].astype(np.float32)
    gray = np.rint(0.114 * b + 0.587 * g + 0.299 * r).clip(0, 255).astype(np.float32)
    padded = np.pad(gray, ((1, 1), (1, 1)), mode="edge")
    # Separable [1, 2, 1] / 4 kernel equivalent to OpenCV 3x3 GaussianBlur(sigma=0)
    horiz = (padded[:, :-2] + 2.0 * padded[:, 1:-1] + padded[:, 2:]) * 0.25
    vert = (horiz[:-2, :] + 2.0 * horiz[1:-1, :] + horiz[2:, :]) * 0.25
    return np.rint(vert).clip(0, 255).astype(np.uint8)


def flush_and_capture(cap: Any, flush_count: int = 5) -> np.ndarray:
    """Discard stale OS camera buffer frames via grab() before retrieve()."""
    for _ in range(flush_count):
        if not cap.grab():
            raise RuntimeError("CAMERA_GRAB_FAILED")
    ok, frame = cap.retrieve()
    if not ok or frame is None:
        raise RuntimeError("CAMERA_RETRIEVE_FAILED")
    return frame

class Vision2Judge:
    """Non-AI side-view lid judge: lid presence (mid_roi) + lid top-edge height (edge_roi).

    The pack is keyed (grooves / bumps) so a lid in the wrong orientation cannot seat and
    always sits higher somewhere. Orientation is therefore judged as "lifted": the top edge of
    the lid silhouette is found in every column of edge_roi and compared with ref_edge_y, the
    edge height measured on a correctly seated lid. Any column higher than lift_max_px -> NG 202.
    """

    REQUIRED_ROIS = ("mid_roi", "edge_roi")
    RUN = 3  # rows in a row that must differ from the backdrop to count as the lid edge

    def __init__(self, calib: dict[str, Any]):
        self.calib = self.validate_calib(calib)

    @classmethod
    def validate_calib(cls, calib: dict[str, Any]) -> dict[str, Any]:
        """Validate ROI boxes and that the seated reference edge lies inside edge_roi."""
        if "edge_roi" not in calib and "top_roi" in calib:
            raise ValueError("예전 형식(top_roi/dir_roi) 캘리브레이션입니다. 02탭에서 edge_roi와 기준 높이를 다시 잡아 저장하세요.")
        for key in cls.REQUIRED_ROIS:
            roi = calib.get(key)
            if not isinstance(roi, (list, tuple)) or len(roi) != 4:
                raise ValueError(f"{key}는 [x1, y1, x2, y2] 4개 정수여야 합니다.")
            x1, y1, x2, y2 = [int(v) for v in roi]
            if x2 <= x1 or y2 <= y1:
                raise ValueError(f"{key} 좌표가 올바르지 않습니다 (x2>x1, y2>y1 필요): {roi}")
        for key in ("ref_edge_y", "lift_max_px", "backdrop_luma", "diff_thresh", "mid_min_fill_pct"):
            if not isinstance(calib.get(key), (int, float)):
                raise ValueError(f"{key} 값이 없습니다.")
        ex1, ey1, ex2, ey2 = [int(v) for v in calib["edge_roi"]]
        ref = float(calib["ref_edge_y"])
        if not (ey1 + 5 <= ref <= ey2 - 3):
            raise ValueError(
                f"기준 윗선(ref_edge_y={ref:g})이 edge_roi 안쪽(y {ey1 + 5}~{ey2 - 3})에 있어야 합니다. "
                "edge_roi를 기준선 위아래로 여유 있게 잡으세요."
            )
        if float(calib["lift_max_px"]) <= 0:
            raise ValueError("lift_max_px는 0보다 커야 합니다.")
        return calib

    def measure_edge(self, gray: np.ndarray) -> tuple[int, np.ndarray]:
        """Return (x1 of edge_roi clipped, per-column top-edge y; NaN where no edge was found)."""
        h_img, w_img = gray.shape[:2]
        x1, y1, x2, y2 = [int(v) for v in self.calib["edge_roi"]]
        x1, x2 = max(0, min(w_img, x1)), max(0, min(w_img, x2))
        y1, y2 = max(0, min(h_img, y1)), max(0, min(h_img, y2))
        patch = gray[y1:y2, x1:x2].astype(np.int16)
        if patch.shape[0] < self.RUN + 1 or patch.shape[1] < 1:
            raise ValueError(f"edge_roi가 프레임 범위를 벗어났습니다: {self.calib['edge_roi']}")
        m = np.abs(patch - int(self.calib["backdrop_luma"])) > int(self.calib["diff_thresh"])
        run = m[: -self.RUN + 1].copy()
        for k in range(1, self.RUN):
            run &= m[k : m.shape[0] - self.RUN + 1 + k]
        found = run.any(axis=0)
        ys = np.where(found, run.argmax(axis=0) + y1, np.nan).astype(np.float64)
        return x1, ys

    @classmethod
    def measure_reference(cls, calib: dict[str, Any], frame: np.ndarray) -> dict[str, Any]:
        """Measure the lid top edge on a correctly seated lid photo (to set ref_edge_y).

        Only edge_roi / backdrop_luma / diff_thresh are needed, so it works before ref_edge_y exists.
        """
        tmp = cls.__new__(cls)
        tmp.calib = calib
        ex0, ys = tmp.measure_edge(_bgr_to_blur_gray(frame))
        valid = ~np.isnan(ys)
        if valid.mean() < 0.5:
            raise ValueError("edge_roi 안에서 뚜껑 윗선을 찾지 못했습니다. edge_roi가 뚜껑 윗선을 가로지르게 잡았는지, 배경 밝기(backdrop_luma)가 맞는지 확인하세요.")
        edge = cls._median5(ys[valid])
        return {
            "ref_edge_y": round(float(np.median(edge)), 1),
            "spread_px": round(float(edge.max() - edge.min()), 1),
            "edge_found_pct": round(float(valid.mean()) * 100.0, 1),
        }

    @staticmethod
    def _median5(v: np.ndarray) -> np.ndarray:
        """5-wide running median over valid values (suppresses single-column noise)."""
        if v.size < 5:
            return v
        pad = np.pad(v, 2, mode="edge")
        win = np.stack([pad[k : k + v.size] for k in range(5)])
        return np.median(win, axis=0)

    def judge(self, frame: np.ndarray) -> tuple[int, int, dict[str, Any]]:
        """Lid present? (201) -> lid top edge no higher than reference + lift_max_px? (202)."""
        try:
            gray = _bgr_to_blur_gray(frame)
            h_img, w_img = gray.shape[:2]
            bg = int(self.calib["backdrop_luma"])
            dth = int(self.calib["diff_thresh"])

            x1, y1, x2, y2 = [int(v) for v in self.calib["mid_roi"]]
            patch = gray[max(0, y1) : min(h_img, y2), max(0, x1) : min(w_img, x2)].astype(np.int16)
            if patch.size == 0:
                raise ValueError(f"mid_roi가 프레임 범위를 벗어났습니다: {self.calib['mid_roi']}")
            mid_fill = float(np.count_nonzero(np.abs(patch - bg) > dth)) / float(patch.size) * 100.0

            ex0, ys = self.measure_edge(gray)
            valid = ~np.isnan(ys)
            ref = float(self.calib["ref_edge_y"])
            metrics: dict[str, Any] = {
                "mid_fill_pct": round(mid_fill, 2),
                "edge_found_pct": round(float(valid.mean()) * 100.0, 1),
                "ref_edge_y": ref,
            }
            if mid_fill < float(self.calib["mid_min_fill_pct"]):
                return RES_NG, NG_V2_LID_MISSING, metrics
            if valid.mean() < 0.5:
                metrics["error_hint"] = "edge_roi에서 뚜껑 윗선을 찾지 못했습니다 (뚜껑 없음 또는 edge_roi 위치 확인)"
                return RES_NG, NG_V2_LID_MISSING, metrics

            cols = np.flatnonzero(valid)
            edge = self._median5(ys[valid])
            lift = ref - edge  # + = higher than a seated lid
            k = int(np.argmax(lift))
            n10 = max(1, edge.size // 10)
            metrics.update(
                {
                    "edge_y_med": round(float(np.median(edge)), 1),
                    "edge_y_min": round(float(edge.min()), 1),
                    "lift_px": round(float(lift[k]), 1),
                    "lift_x": int(ex0 + cols[k]),
                    "tilt_px": round(float(np.median(edge[-n10:]) - np.median(edge[:n10])), 1),
                    "lift_max_px": float(self.calib["lift_max_px"]),
                    "profile": [[int(ex0 + c), round(float(y), 1)] for c, y in zip(cols[::4], edge[::4])],
                }
            )
            ppm = float(self.calib.get("px_per_mm") or 0)
            if ppm > 0:
                metrics["lift_mm"] = round(metrics["lift_px"] / ppm, 2)
            if metrics["lift_px"] > float(self.calib["lift_max_px"]):
                return RES_NG, NG_V2_LID_LIFTED, metrics
            return RES_PASS, NG_OK, metrics
        except Exception as exc:
            return RES_NG, NG_SYSTEM_ERR, {"error": str(exc)}


def _to_png_bytes(pil_img: Image.Image) -> bytes:
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return buf.getvalue()


def render_v2_overlay(
    frame: np.ndarray,
    calib: dict[str, Any],
    res: int,
    ng: int,
    dbg: dict[str, Any],
) -> bytes:
    """Render V2 overlay: mid_roi, edge_roi, seated reference line, measured edge profile."""
    rgb = frame[:, :, ::-1]
    img = Image.fromarray(rgb).convert("RGB")
    draw = ImageDraw.Draw(img)
    red, ok_col = (244, 63, 94), (52, 211, 153)

    x1, y1, x2, y2 = [int(v) for v in calib["mid_roi"]]
    col = red if ng == NG_V2_LID_MISSING else (251, 191, 36)
    draw.rectangle([x1, y1, x2, y2], outline=col, width=2)
    draw.text((x1 + 4, y2 + 3), f"mid {dbg.get('mid_fill_pct', '-')}%", fill=col)

    ex1, ey1, ex2, ey2 = [int(v) for v in calib["edge_roi"]]
    draw.rectangle([ex1, ey1, ex2, ey2], outline=(120, 160, 255), width=1)
    ref = float(calib["ref_edge_y"])
    lim = ref - float(calib["lift_max_px"])
    for xx in range(ex1, ex2, 8):  # dashed lines: seated reference (green) and NG limit (red)
        draw.line([xx, ref, min(ex2, xx + 4), ref], fill=ok_col, width=1)
        draw.line([xx, lim, min(ex2, xx + 4), lim], fill=red, width=1)
    prof = dbg.get("profile") or []
    for px, py in prof:
        c = red if (ref - py) > float(calib["lift_max_px"]) else (255, 255, 255)
        draw.rectangle([px - 1, py - 1, px + 1, py + 1], fill=c)
    if "lift_px" in dbg:
        mm = f" ({dbg['lift_mm']}mm)" if "lift_mm" in dbg else ""
        lbl = f"lift max {dbg['lift_px']:+}px{mm} / limit {calib['lift_max_px']}px"
        col = red if ng == NG_V2_LID_LIFTED else ok_col
        draw.rectangle([ex1, max(0, ey1 - 16), ex1 + len(lbl) * 6 + 8, max(16, ey1)], fill=(14, 16, 18))
        draw.text((ex1 + 4, max(2, ey1 - 14)), lbl, fill=col)

    banner_col = ok_col if res == RES_PASS else red
    pass_bit = 1 if res == RES_PASS else 0
    status_txt = f"V2 {'PASS' if res == RES_PASS else 'NG'} | D256={res} D257={ng} M122={pass_bit} ({NG_LABELS.get(ng, ng)})"
    draw.rectangle([0, 0, img.width, 24], fill=(14, 16, 18))
    draw.text((8, 6), status_txt, fill=banner_col)
    return _to_png_bytes(img)
