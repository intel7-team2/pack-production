"""Vision1Judge (YOLOv8n clockwise [A,B,C,D]) and Vision2Judge (OpenCV 3-ROI)."""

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
NG_V1_CELL_COUNT, NG_V1_POLARITY_MISMATCH, NG_V1_LOW_CONF = 101, 102, 103
NG_V2_LID_MISSING, NG_V2_LID_LIFTED, NG_V2_WRONG_DIR_NOT_0DEG = 201, 202, 203
NG_SYSTEM_ERR = 999

NG_LABELS: dict[int, str] = {
    NG_OK: "OK (PASS)",
    NG_V1_CELL_COUNT: "CELL_COUNT (!= 4)",
    NG_V1_POLARITY_MISMATCH: "POLARITY_MISMATCH (CW [A+,B-,C+,D-])",
    NG_V1_LOW_CONF: "LOW_CONFIDENCE (< thresh)",
    NG_V2_LID_MISSING: "LID_MISSING (mid_roi)",
    NG_V2_LID_LIFTED: "LID_LIFTED (top_roi)",
    NG_V2_WRONG_DIR_NOT_0DEG: "WRONG_DIR_NOT_0DEG (dir_roi)",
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


class Vision1Judge:
    """Vision 1 judge: 4-cell count + confidence + clockwise [A, B, C, D] check."""

    def __init__(self, model: Any, conf_thresh: float = 0.85, expected_cw=("pos", "neg", "pos", "neg")):
        self.model = model
        self.conf_thresh = float(conf_thresh)
        self.expected_cw = tuple(expected_cw)

    def evaluate(self, dets: list[dict[str, Any]]) -> tuple[int, int, dict[str, Any]]:
        """Evaluate detection dicts [{cx, cy, cls, conf, ...}] deterministically."""
        if len(dets) != 4:
            return RES_NG, NG_V1_CELL_COUNT, {"count": len(dets), "dets": dets}
        min_conf = min(float(d["conf"]) for d in dets)
        if min_conf < self.conf_thresh:
            return RES_NG, NG_V1_LOW_CONF, {"min_conf": round(min_conf, 4), "dets": dets}
        by_y = sorted(dets, key=lambda d: float(d["cy"]))
        top_row = sorted(by_y[:2], key=lambda d: float(d["cx"]))
        bot_row = sorted(by_y[2:], key=lambda d: float(d["cx"]))
        # Clockwise order: A (top-left) -> B (top-right) -> C (bottom-right) -> D (bottom-left)
        slot_a, slot_b, slot_c, slot_d = top_row[0], top_row[1], bot_row[1], bot_row[0]
        cw = (slot_a["cls"], slot_b["cls"], slot_c["cls"], slot_d["cls"])
        slots = {"A": slot_a, "B": slot_b, "C": slot_c, "D": slot_d}
        dbg = {
            "cw": list(cw),
            "min_conf": round(min_conf, 4),
            "slots": slots,
            "dets": dets,
        }
        if cw != self.expected_cw:
            return RES_NG, NG_V1_POLARITY_MISMATCH, dbg
        return RES_PASS, NG_OK, dbg

    def judge(self, frame: np.ndarray) -> tuple[int, int, dict[str, Any]]:
        """Run YOLOv8n inference on a single BGR frame and judge clockwise polarity."""
        try:
            res = self.model.predict(source=frame, conf=0.35, verbose=False)[0]
            dets: list[dict[str, Any]] = []
            if res.boxes is not None:
                for b in res.boxes:
                    cx, cy, w, h = b.xywh[0].tolist()
                    dets.append(
                        {
                            "cx": float(cx),
                            "cy": float(cy),
                            "w": float(w),
                            "h": float(h),
                            "cls": str(res.names[int(b.cls[0])]),
                            "conf": float(b.conf[0]),
                        }
                    )
            return self.evaluate(dets)
        except Exception as exc:
            return RES_NG, NG_SYSTEM_ERR, {"error": str(exc)}


class Vision2Judge:
    """Non-AI deterministic OpenCV 3-ROI judge (mid_roi / top_roi / dir_roi)."""

    REQUIRED_ROIS = ("mid_roi", "top_roi", "dir_roi")

    def __init__(self, calib: dict[str, Any]):
        self.calib = self.validate_calib(calib)

    @classmethod
    def validate_calib(cls, calib: dict[str, Any]) -> dict[str, Any]:
        """Validate 3-ROI coordinates and enforce >=10px vertical gap between top_roi and dir_roi."""
        for key in cls.REQUIRED_ROIS:
            roi = calib.get(key)
            if not isinstance(roi, (list, tuple)) or len(roi) != 4:
                raise ValueError(f"{key}는 [x1, y1, x2, y2] 4개 정수여야 합니다.")
            x1, y1, x2, y2 = [int(v) for v in roi]
            if x2 <= x1 or y2 <= y1:
                raise ValueError(f"{key} 좌표가 올바르지 않습니다 (x2>x1, y2>y1 필요): {roi}")
        top_roi = [int(v) for v in calib["top_roi"]]
        dir_roi = [int(v) for v in calib["dir_roi"]]
        if (dir_roi[1] - top_roi[3]) < 10:
            raise ValueError(
                f"top_roi 하단(y2={top_roi[3]})과 dir_roi 상단(y1={dir_roi[1]})의 수직 간격이 10px 미만입니다."
            )
        return calib

    def judge(self, frame: np.ndarray) -> tuple[int, int, dict[str, Any]]:
        """Evaluate side 0-deg lid presence, lift intrusion, and front matte marker."""
        try:
            gray = _bgr_to_blur_gray(frame)
            h_img, w_img = gray.shape[:2]
            bg = int(self.calib["backdrop_luma"])
            dth = int(self.calib["diff_thresh"])

            def fill_pct(roi: list[int]) -> float:
                x1, y1, x2, y2 = roi
                x1c, x2c = max(0, min(w_img, int(x1))), max(0, min(w_img, int(x2)))
                y1c, y2c = max(0, min(h_img, int(y1))), max(0, min(h_img, int(y2)))
                patch = gray[y1c:y2c, x1c:x2c].astype(np.int16)
                if patch.size == 0:
                    raise ValueError(f"ROI가 프레임 범위를 벗어났습니다: {roi}")
                return float(np.count_nonzero(np.abs(patch - bg) > dth)) / float(patch.size) * 100.0

            dx1, dy1, dx2, dy2 = [int(v) for v in self.calib["dir_roi"]]
            dir_patch = gray[max(0, dy1) : min(h_img, dy2), max(0, dx1) : min(w_img, dx2)]
            if dir_patch.size == 0:
                raise ValueError(f"dir_roi가 프레임 범위를 벗어났습니다: {self.calib['dir_roi']}")

            metrics = {
                "mid_fill_pct": round(fill_pct(self.calib["mid_roi"]), 2),
                "top_intrusion_pct": round(fill_pct(self.calib["top_roi"]), 2),
                "dir_mean_luma": round(float(np.mean(dir_patch)), 2),
            }
            if metrics["mid_fill_pct"] < float(self.calib["mid_min_fill_pct"]):
                return RES_NG, NG_V2_LID_MISSING, metrics
            if metrics["top_intrusion_pct"] > float(self.calib["top_max_intrusion_pct"]):
                return RES_NG, NG_V2_LID_LIFTED, metrics
            if metrics["dir_mean_luma"] > float(self.calib["dir_max_luma"]):
                return RES_NG, NG_V2_WRONG_DIR_NOT_0DEG, metrics
            return RES_PASS, NG_OK, metrics
        except Exception as exc:
            return RES_NG, NG_SYSTEM_ERR, {"error": str(exc)}


def _to_png_bytes(pil_img: Image.Image) -> bytes:
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    return buf.getvalue()


def render_v1_overlay(
    frame: np.ndarray,
    dets: list[dict[str, Any]],
    res: int,
    ng: int,
    dbg: dict[str, Any],
) -> bytes:
    """Render annotated V1 detection overlay as PNG bytes (works without cv2)."""
    rgb = frame[:, :, ::-1]
    img = Image.fromarray(rgb).convert("RGB")
    draw = ImageDraw.Draw(img)

    slot_by_id: dict[int, str] = {}
    slots = dbg.get("slots") or {}
    for sname, sdet in slots.items():
        slot_by_id[id(sdet)] = sname

    color_map = {"pos": (52, 211, 153), "neg": (251, 191, 36), "empty": (244, 63, 94)}
    for det in dets:
        cx, cy = float(det["cx"]), float(det["cy"])
        w = float(det.get("w", 48.0))
        h = float(det.get("h", 48.0))
        x1, y1, x2, y2 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        cls_name = str(det["cls"])
        col = color_map.get(cls_name, (255, 77, 0))
        draw.rectangle([x1, y1, x2, y2], outline=col, width=3)
        slot_prefix = f"{slot_by_id[id(det)]}:" if id(det) in slot_by_id else ""
        label = f"{slot_prefix}{cls_name} {float(det['conf']):.2f}"
        draw.rectangle([x1, max(0, y1 - 16), x1 + len(label) * 7 + 8, max(16, y1)], fill=(14, 16, 18))
        draw.text((x1 + 4, max(2, y1 - 14)), label, fill=col)

    banner_col = (52, 211, 153) if res == RES_PASS else (244, 63, 94)
    status_txt = f"V1 {'PASS' if res == RES_PASS else 'NG'} | D100={res} D101={ng} ({NG_LABELS.get(ng, ng)})"
    draw.rectangle([0, 0, img.width, 24], fill=(14, 16, 18))
    draw.text((8, 6), status_txt, fill=banner_col)
    return _to_png_bytes(img)


def render_v2_overlay(
    frame: np.ndarray,
    calib: dict[str, Any],
    res: int,
    ng: int,
    dbg: dict[str, Any],
) -> bytes:
    """Render annotated V2 3-ROI overlay as PNG bytes (works without cv2)."""
    rgb = frame[:, :, ::-1]
    img = Image.fromarray(rgb).convert("RGB")
    draw = ImageDraw.Draw(img)

    roi_specs = [
        ("mid_roi", f"mid {dbg.get('mid_fill_pct', '-')}%", (251, 191, 36), NG_V2_LID_MISSING),
        ("top_roi", f"top {dbg.get('top_intrusion_pct', '-')}%", (52, 211, 153), NG_V2_LID_LIFTED),
        ("dir_roi", f"dir luma={dbg.get('dir_mean_luma', '-')}", (255, 136, 0), NG_V2_WRONG_DIR_NOT_0DEG),
    ]
    for key, lbl, base_col, fail_code in roi_specs:
        x1, y1, x2, y2 = [int(v) for v in calib[key]]
        col = (244, 63, 94) if ng == fail_code else base_col
        draw.rectangle([x1, y1, x2, y2], outline=col, width=3)
        draw.rectangle([x1, max(0, y1 - 16), x1 + len(lbl) * 7 + 8, max(16, y1)], fill=(14, 16, 18))
        draw.text((x1 + 4, max(2, y1 - 14)), lbl, fill=col)

    banner_col = (52, 211, 153) if res == RES_PASS else (244, 63, 94)
    status_txt = f"V2 {'PASS' if res == RES_PASS else 'NG'} | D105={res} D106={ng} ({NG_LABELS.get(ng, ng)})"
    draw.rectangle([0, 0, img.width, 24], fill=(14, 16, 18))
    draw.text((8, 6), status_txt, fill=banner_col)
    return _to_png_bytes(img)
