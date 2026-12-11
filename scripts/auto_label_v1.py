"""scripts/auto_label_v1.py — Draft YOLO labels for the V1 cell-polarity dataset.

Finds the 2x2 cell slots of the fixture (Hough circles fitted to a square), then sorts
each slot by what the top face looks like, not by sleeve colour:
  pos   (0): coloured sleeve + white insulating ring around a small terminal button
  neg   (1): coloured sleeve + wide flat grey metal disc
  empty (2): no coloured sleeve (bare fixture hole)

Labels it is unsure about are listed, and --preview writes contact sheets with the boxes
drawn so a person can check every image before training.

  python scripts/auto_label_v1.py                 # write labels for train + val (skips existing)
  python scripts/auto_label_v1.py --overwrite --preview out_dir
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET = ROOT_DIR / "datasets" / "v1_cell_polarity"
CLS = {"pos": 0, "neg": 1, "empty": 2}
COLORS = {"pos": (52, 211, 153), "neg": (36, 191, 251), "empty": (94, 63, 244)}


def hough_candidates(gray: np.ndarray) -> list[tuple[float, float, float]]:
    g = cv2.medianBlur(gray, 5)
    found: list[tuple[float, float, float]] = []
    for p2 in (30, 24):
        c = cv2.HoughCircles(g, cv2.HOUGH_GRADIENT, dp=1.2, minDist=45, param1=100, param2=p2,
                             minRadius=38, maxRadius=75)
        if c is None:
            continue
        for x, y, r in c[0]:
            if all((x - a) ** 2 + (y - b) ** 2 > 40 ** 2 for a, b, _ in found):
                found.append((float(x), float(y), float(r)))
    return found


def order_square(pts: np.ndarray) -> np.ndarray:
    """Order 4 points TL, TR, BR, BL (clockwise from top-left)."""
    c = pts.mean(axis=0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    p = pts[np.argsort(ang)]  # counter-clockwise in math terms = clockwise on screen (y down)
    start = int(np.argmin(p[:, 0] + p[:, 1]))
    return np.roll(p, -start, axis=0)


def square_error(p: np.ndarray) -> float | None:
    sides = [np.linalg.norm(p[i] - p[(i + 1) % 4]) for i in range(4)]
    diags = [np.linalg.norm(p[0] - p[2]), np.linalg.norm(p[1] - p[3])]
    s = float(np.mean(sides))
    if not 140 <= s <= 230:
        return None
    e = (max(sides) - min(sides)) / s + abs(diags[0] - diags[1]) / s + abs(np.mean(diags) / s - 2 ** 0.5)
    return e if e < 0.35 else None


def fit_square(pts: np.ndarray, must: int) -> tuple[np.ndarray, float] | None:
    """Best 4 points forming a square that keep the first `must` points (the cells found)."""
    best: tuple[float, np.ndarray] | None = None
    idx = range(len(pts))
    for combo in itertools.combinations(idx, 4):
        if must and not set(range(min(must, 4))) <= set(combo):
            continue
        p = order_square(pts[list(combo)])
        e = square_error(p)
        if e is not None and (best is None or e < best[0]):
            best = (e, p)
    if best is None:
        for combo in itertools.combinations(idx, 3):
            if must and not set(range(min(must, 3))) <= set(combo):
                continue
            tri = pts[list(combo)]
            for k in range(3):  # tri[k] is the corner between the other two
                a, o, b = tri[(k + 1) % 3], tri[k], tri[(k + 2) % 3]
                p = order_square(np.array([o, a, a + b - o, b]))
                e = square_error(p)
                if e is not None and (best is None or e + 0.1 < best[0]):
                    best = (e + 0.1, p)
    return None if best is None else (best[1], best[0])


def complete_from_pair(two: np.ndarray, holes: np.ndarray) -> tuple[np.ndarray, float] | None:
    """Two cells only: try them as a diagonal or a side, keep the square whose other corners hit holes."""
    a, b = two
    d = b - a
    rot = np.array([-d[1], d[0]])
    options = [np.array([a, (a + b) / 2 + rot / 2, b, (a + b) / 2 - rot / 2])]  # a-b diagonal
    options += [np.array([a, b, b + sgn * rot, a + sgn * rot]) for sgn in (1, -1)]  # a-b side
    best = None
    for p in options:
        p = order_square(p)
        e = square_error(p)
        if e is None:
            continue
        miss = 0.0
        for q in p:
            if np.allclose(q, a) or np.allclose(q, b):
                continue
            dist = min((np.hypot(*(q - h)) for h in holes), default=999.0)
            miss += min(dist, 120.0) / 120.0
        if best is None or e + miss < best[0]:
            best = (e + miss, p)
    return None if best is None or best[0] > 1.2 else (best[1], 0.2 + best[0] / 4)


def sleeve_mask(hsv: np.ndarray) -> np.ndarray:
    s, v, h = hsv[..., 1], hsv[..., 2], hsv[..., 0]
    yellow = (h >= 15) & (h <= 38) & (s > 110) & (v > 90)
    blue = (h >= 90) & (h <= 125) & (s > 110) & (v > 60)
    m = (yellow | blue).astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))


def find_cells(hsv: np.ndarray) -> list[dict]:
    """Each cell shows as a ring of coloured sleeve; its filled outline is the cell's top."""
    sl = sleeve_mask(hsv)
    H, W = sl.shape
    cnts, _ = cv2.findContours(sl, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cells = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        if not (108 <= w <= 200 and 108 <= h <= 200 and 0.6 <= w / h <= 1.6):
            continue
        if x <= 2 or y <= 2 or x + w >= W - 2 or y + h >= H - 2:
            continue  # cut off by the frame edge: a cell in someone's hand, not in the fixture
        filled = np.zeros(sl.shape, np.uint8)
        cv2.drawContours(filled, [cv2.convexHull(c)], -1, 255, -1)
        if cv2.contourArea(cv2.convexHull(c)) < 4500:
            continue
        face = (filled > 0) & (sl == 0)
        face = cv2.erode(face.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        fs, fv = hsv[..., 1][face], hsv[..., 2][face]
        white = float(((fs < 80) & (fv > 160)).mean()) if fs.size > 80 else 0.0
        cls = "pos" if white >= POS_WHITE else "neg"
        cells.append({"cls": cls, "box": (x - 2, y - 2, x + w + 2, y + h + 2), "white": white,
                      "face_px": int(fs.size), "conf": min(1.0, abs(white - POS_WHITE) / 0.2),
                      "center": (x + w / 2, y + h / 2)})
    return cells


POS_WHITE = 0.35


def label_image(path: Path) -> dict:
    img = cv2.imread(str(path))
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    cells = find_cells(hsv)
    holes = hough_candidates(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    all_holes = list(holes)
    # holes that are not a cell; keep the ones near the cells when there are any
    def inside(x, y):
        return any(c["box"][0] - 10 <= x <= c["box"][2] + 10 and c["box"][1] - 10 <= y <= c["box"][3] + 10
                   for c in cells)
    holes = [(x, y) for x, y, _ in holes if not inside(x, y)]
    if cells:
        cx = np.mean([c["center"][0] for c in cells]); cy = np.mean([c["center"][1] for c in cells])
        holes = [h for h in holes if (h[0] - cx) ** 2 + (h[1] - cy) ** 2 < 330 ** 2]
    holes = holes[:14]
    pts = np.array([c["center"] for c in cells] + holes, dtype=float).reshape(-1, 2)
    res = {"file": path.name, "shape": img.shape[:2], "n_cells": len(cells)}
    if len(cells) > 4:
        res.update(ok=False, why="more than 4 cells", slots=cells)
        return res
    fit = fit_square(pts, len(cells)) if len(pts) >= 3 else None
    if fit is None and len(cells) == 2:
        fit = complete_from_pair(np.array([c["center"] for c in cells]), np.array(holes).reshape(-1, 2))
    if fit is None:
        res.update(ok=len(cells) == 4, why="no square fit", fit_err=0.0, slots=cells)
        return res
    sq, err = fit
    pitch = float(np.mean([np.linalg.norm(sq[i] - sq[(i + 1) % 4]) for i in range(4)]))
    slots = []
    for x, y in sq:
        d = [np.hypot(x - c["center"][0], y - c["center"][1]) for c in cells]
        if d and min(d) < pitch * 0.3:
            slots.append(cells[int(np.argmin(d))])
        else:
            near = [h for h in all_holes if np.hypot(h[0] - x, h[1] - y) < pitch * 0.25]
            if near:  # snap to the hole Hough actually saw
                x, y = min(near, key=lambda h: np.hypot(h[0] - x, h[1] - y))[:2]
            r = pitch * 0.36
            slots.append({"cls": "empty", "box": (x - r, y - r, x + r, y + r), "conf": 1.0, "white": 0.0})
    res.update(ok=True, fit_err=err, pitch=pitch, slots=slots)
    return res


def to_yolo(res: dict) -> str:
    H, W = res["shape"]
    lines = []
    for s in res["slots"]:
        x0, y0, x1, y1 = s["box"]
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W - 1, x1), min(H - 1, y1)
        lines.append(f"{CLS[s['cls']]} {(x0 + x1) / 2 / W:.6f} {(y0 + y1) / 2 / H:.6f} "
                     f"{(x1 - x0) / W:.6f} {(y1 - y0) / H:.6f}")
    return "\n".join(lines) + "\n"


def draw(path: Path, res: dict, tag: str) -> np.ndarray:
    img = cv2.imread(str(path))
    for s in res["slots"]:
        x0, y0, x1, y1 = (int(v) for v in s["box"])
        cv2.rectangle(img, (x0, y0), (x1, y1), COLORS[s["cls"]], 4)
        cv2.putText(img, s["cls"], (x0, y0 - 6), 0, 1.1, COLORS[s["cls"]], 3)
    cv2.putText(img, tag, (10, 50), 0, 1.6, (0, 0, 255), 4)
    return img


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--preview", default="", help="folder for contact sheets with boxes drawn")
    ap.add_argument("--report", default="", help="write per-image results as JSON here")
    args = ap.parse_args()

    results, unsure, failed, written = [], [], [], 0
    for split in ("train", "val"):
        img_dir, lbl_dir = DATASET / split / "images", DATASET / split / "labels"
        lbl_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(img_dir.glob("*.jpg")) + sorted(img_dir.glob("*.png")):
            out = lbl_dir / (p.stem + ".txt")
            if out.exists() and not args.overwrite:
                continue
            res = label_image(p)
            res["split"] = split
            res["path"] = str(p)
            results.append(res)
            if not res["ok"]:
                failed.append(f"{split}/{p.name}")
                continue
            if min(s["conf"] for s in res["slots"]) < 0.35 or res["fit_err"] > 0.25 or len(res["slots"]) != 4:
                unsure.append(f"{split}/{p.name}")
            if not args.dry_run:
                out.write_text(to_yolo(res), encoding="utf-8")
                written += 1

    counts: dict[str, int] = {}
    for r in results:
        for s in r["slots"]:
            counts[s["cls"]] = counts.get(s["cls"], 0) + 1
    print(json.dumps({"images": len(results), "written": written, "failed": failed,
                      "unsure": unsure, "box_counts": counts}, indent=2, ensure_ascii=False))

    if args.report:
        Path(args.report).write_text(json.dumps(
            [{k: v for k, v in r.items() if k != "shape"} for r in results], indent=1, default=float),
            encoding="utf-8")
    if args.preview:
        outd = Path(args.preview)
        outd.mkdir(parents=True, exist_ok=True)
        tw, th, cols, per = 480, 270, 4, 16
        for s0 in range(0, len(results), per):
            chunk = results[s0:s0 + per]
            rows = (len(chunk) + cols - 1) // cols
            sheet = np.zeros((rows * th, cols * tw, 3), np.uint8)
            for k, r in enumerate(chunk):
                t = cv2.resize(draw(Path(r["path"]), r, str(s0 + k)), (tw, th))
                sheet[(k // cols) * th:(k // cols + 1) * th, (k % cols) * tw:(k % cols + 1) * tw] = t
            cv2.imwrite(str(outd / f"check_{s0 // per:02d}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 82])


if __name__ == "__main__":
    sys.exit(main())
