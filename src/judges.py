"""Vision1Judge (YOLOv8n clockwise 4/6-cell layouts) and shared image helpers.

V2 (side lid) lives in the separate pack-production-vision-v2 project on the V2 PC.
"""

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
NG_SYSTEM_ERR = 999

NG_LABELS: dict[int, str] = {
    NG_OK: "OK (PASS)",
    NG_V1_CELL_COUNT: "CELL_COUNT_OR_LAYOUT",
    NG_V1_POLARITY_MISMATCH: "POLARITY_REVERSED",
    NG_V1_LOW_CONF: "LOW_CONFIDENCE (< thresh)",
    NG_SYSTEM_ERR: "SYSTEM_ERROR",
}


SLOT_NAMES = {"A": "A(왼쪽 위)", "B": "B(오른쪽 위)", "C": "C(오른쪽 아래)", "D": "D(왼쪽 아래)"}  # as seen on screen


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


SLOT_NAMES_6 = {
    "A": "A(왼쪽 위)", "B": "B(가운데 위)", "C": "C(오른쪽 위)",
    "D": "D(오른쪽 아래)", "E": "E(가운데 아래)", "F": "F(왼쪽 아래)",
}


def _housing(frame: np.ndarray) -> tuple[int, float]:
    """Estimate capacity and horizontal centre from the white housing on the fixed V1 camera."""
    height = frame.shape[0]
    # Between the rails, the outer white edges run vertically past both rows.
    strip = frame[int(height * .16):int(height * .56)]
    gray = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY) if cv2 is not None else strip.mean(axis=2)
    bright = gray > np.percentile(gray, 90) * .68
    edges = np.flatnonzero(bright.mean(axis=0) > .62)
    if not edges.size:
        return 0, 0.0
    width = (edges[-1] - edges[0] + 1) / height
    centre = float(edges[0] + edges[-1]) / 2
    # At 720p: roughly 440 px for four cells, 575 px for six. Reject ambiguous widths.
    if .50 <= width <= .67:
        return 4, centre
    if .73 <= width <= .88:
        return 6, centre
    return 0, centre


def _valid_grid(top, bottom, frame: np.ndarray | None) -> bool:
    """Require distinct, aligned slots. A missing outer column can still look like a 2x2 grid."""
    xs = np.array([[d["cx"] for d in row] for row in (top, bottom)], dtype=float)
    ys = np.array([[d["cy"] for d in row] for row in (top, bottom)], dtype=float)
    pitch = ys[1].mean() - ys[0].mean()
    if not pitch > 0 or np.ptp(ys, axis=1).max() > .35 * pitch:
        return False
    if np.abs(xs[1] - xs[0]).max() > .35 * pitch:
        return False
    if not np.all(np.abs(np.diff(xs, axis=1) / pitch - 1) <= .40):
        return False
    if frame is None:
        return True
    capacity, centre = _housing(frame)
    return capacity == xs.size and abs(xs.mean() - centre) <= .35 * pitch


class Vision1Judge:
    """Check two rows clockwise from the upper left, including explicit empty slots."""

    def __init__(self, model: Any, conf_thresh: float = 0.85, expected_cw=("pos", "neg", "pos", "neg"),
                 expected_cw_6=("neg", "pos", "neg", "pos", "neg", "pos")):
        self.model = model
        self.conf_thresh = float(conf_thresh)
        self.expected_cw = tuple(expected_cw)
        self.expected_cw_6 = tuple(expected_cw_6)

    @classmethod
    def from_config(cls, model: Any, v1: dict[str, Any], conf_thresh: float | None = None):
        return cls(model, v1["conf_thresh"] if conf_thresh is None else conf_thresh,
                   v1["expected_cw"], v1.get("expected_cw_6", ("neg", "pos") * 3))

    def evaluate(self, dets: list[dict[str, Any]], frame: np.ndarray | None = None) -> tuple[int, int, dict[str, Any]]:
        """Evaluate detections. Live inference also verifies the physical housing in the frame."""
        count = len(dets)
        cols = count // 2
        by_y = sorted(dets, key=lambda d: float(d["cy"]))
        top = sorted(by_y[:cols], key=lambda d: float(d["cx"]))
        bottom = sorted(by_y[cols:], key=lambda d: float(d["cx"]))
        if count not in (4, 6) or not _valid_grid(top, bottom, frame):
            reason = f"셀 빠짐 또는 4셀/6셀 팩 배열 불일치 ({count}곳 검출) · 팩 위치 확인"
            return RES_NG, NG_V1_CELL_COUNT, {"count": count, "dets": dets, "reason": reason}
        names = SLOT_NAMES if count == 4 else SLOT_NAMES_6
        expected = self.expected_cw if count == 4 else self.expected_cw_6
        min_conf = min(float(d["conf"]) for d in dets)
        slots = dict(zip(names, top + bottom[::-1]))
        cw = tuple(d["cls"] for d in slots.values())
        dbg = {
            "count": count,
            "cw": list(cw),
            "min_conf": round(min_conf, 4),
            "slots": slots,
            "dets": dets,
        }
        missing = [s for s, d in slots.items() if d["cls"] == "empty"]
        unsure = [s for s, d in slots.items() if s not in missing and float(d["conf"]) < self.conf_thresh]
        flipped = [s for s, want in zip(names, expected)
                   if slots[s]["cls"] != want and s not in missing and s not in unsure]
        parts = [f"{what}: {', '.join(names[s] for s in found)}"
                 for what, found in (("셀 빠짐", missing), ("극성 반대", flipped), ("인식 불확실", unsure)) if found]
        if count == 4 and len(flipped) == 4:
            parts = ["극성 4곳 모두 반대 · 팩 방향(90° 회전) 확인"]
        if parts:
            dbg["reason"] = " / ".join(parts)
        # Only empty slots, every other cell seen clearly and the right way round: R3 may put it in the RETRY-NG box
        dbg["retry"] = bool(missing) and not flipped and not unsure
        # For the hub: what each slot holds and, for a retry, which cell each empty slot still needs.
        # Slot names are this camera's A-D (A-F for six cells); the hub maps them to R1's slot numbers.
        dbg["cells"] = {s: str(d["cls"]) for s, d in slots.items()}
        if dbg["retry"]:
            dbg["fill"] = [{"slot": s, "want": want} for s, want in zip(names, expected) if s in missing]
        if missing:
            return RES_NG, NG_V1_CELL_COUNT, dbg
        if min_conf < self.conf_thresh:
            return RES_NG, NG_V1_LOW_CONF, dbg
        if cw != expected:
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
            return self.evaluate(dets, frame)
        except Exception as exc:
            return RES_NG, NG_SYSTEM_ERR, {"error": str(exc)}



def _to_bytes(pil_img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    pil_img.save(buf, format=fmt)
    return buf.getvalue()


def render_v1_overlay(
    frame: np.ndarray,
    dets: list[dict[str, Any]],
    res: int,
    ng: int,
    dbg: dict[str, Any],
    fmt: str = "PNG",
) -> bytes:
    """Render annotated V1 detection overlay as image bytes (works without cv2)."""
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
    status_txt = f"V1 {'PASS' if res == RES_PASS else 'NG'} | M121={1 if res == RES_PASS else 0} ({NG_LABELS.get(ng, ng)})"
    draw.rectangle([0, 0, img.width, 24], fill=(14, 16, 18))
    draw.text((8, 6), status_txt, fill=banner_col)
    return _to_bytes(img, fmt)
