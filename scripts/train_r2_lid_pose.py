"""Train YOLO11n-pose on R2 lid dataset (bbox + [center, pogo_direction] keypoints) and export ONNX."""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "r2_dataset" / "raw"
LABELS_DIR = ROOT_DIR / "data" / "r2_dataset" / "labels"
WORK_DIR = ROOT_DIR / "data" / "r2_dataset" / "yolo_pose"
OUT_ONNX = ROOT_DIR / "configs" / "r2" / "lid_pose.onnx"
OUT_ORIENT_ONNX = ROOT_DIR / "configs" / "r2" / "lid_orient.onnx"
HOMOGRAPHY_JSON = ROOT_DIR / "configs" / "r2" / "r2_homography_rs.json"
OUT_META = ROOT_DIR / "configs" / "r2" / "lid_pose_meta.json"
ORIENT_SZ = 96
ORIENT_SPAN_MM = 96.0


def _clamp_onnx_ir(path: Path, max_ir: int = 9) -> None:
    import onnx  # type: ignore

    om = onnx.load(str(path))
    if getattr(om, "ir_version", max_ir) > max_ir:
        om.ir_version = max_ir
        onnx.save(om, str(path))


def _train_stage2_orient(
    work_dir: Path,
    homography_path: Path,
    out_onnx: Path,
    dev_arg: Any,
    epochs: int = 180,
) -> dict[str, Any]:
    """Train H-rectified 96x96 Stage-2 orientation/center-refinement CNN and export ONNX."""
    import math
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    import torch  # type: ignore
    import torch.nn as nn  # type: ignore
    import torch.nn.functional as F  # type: ignore

    if not homography_path.is_file():
        print(f"[STAGE2] homography missing ({homography_path}), skipping Stage 2.", flush=True)
        return {}

    hdata = json.loads(homography_path.read_text(encoding="utf-8"))
    H_base = np.array(hdata["H_px_to_robot_xy"], dtype=np.float64)
    sz = ORIENT_SZ
    px_per_mm = float(sz) / ORIENT_SPAN_MM

    # Build SIFT drifted homography matching R2Assets.drifted_homography()
    ref_bg_path = homography_path.with_name(str(hdata.get("reference_image", "rs_color.jpg")))
    ref_bg = cv2.imread(str(ref_bg_path), cv2.IMREAD_GRAYSCALE)
    sift = cv2.SIFT_create(1200)
    sift_mask = None
    ref_kp, ref_des = None, None
    if ref_bg is not None:
        m = np.zeros(ref_bg.shape[:2], np.uint8)
        m[120:420, 500:950] = 255
        sift_mask = m
        ref_kp, ref_des = sift.detectAndCompute(ref_bg, m)

    def get_drifted_H(img_bgr: np.ndarray) -> np.ndarray:
        if ref_des is None or sift_mask is None:
            return H_base
        gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
        kp2, des2 = sift.detectAndCompute(gray, sift_mask)
        if des2 is None or len(kp2) < 20:
            return H_base
        matches = [
            x for x, y in cv2.BFMatcher().knnMatch(ref_des, des2, k=2)
            if x.distance < 0.72 * y.distance
        ]
        if len(matches) < 25:
            return H_base
        pts1 = np.float32([ref_kp[x.queryIdx].pt for x in matches]).reshape(-1, 1, 2)
        pts2 = np.float32([kp2[x.trainIdx].pt for x in matches]).reshape(-1, 1, 2)
        Hc, mask = cv2.findHomography(pts1, pts2, cv2.RANSAC, 2.5)
        if Hc is None or mask is None or int(mask.sum()) < 25:
            return H_base
        return H_base @ np.linalg.inv(Hc)

    yy_grid, xx_grid = np.mgrid[0:sz, 0:sz]
    dist_grid = np.hypot(xx_grid - (sz - 1) / 2.0, yy_grid - (sz - 1) / 2.0)

    def warp_patch(img_bgr: np.ndarray, H_inv: np.ndarray, rx: float, ry: float) -> np.ndarray:
        M_p2r = np.array([
            [1.0 / px_per_mm, 0.0, rx - (sz / 2.0) / px_per_mm],
            [0.0, -1.0 / px_per_mm, ry + (sz / 2.0) / px_per_mm],
            [0.0, 0.0, 1.0],
        ], dtype=np.float64)
        return cv2.warpPerspective(
            img_bgr, H_inv @ M_p2r, (sz, sz),
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
            borderMode=cv2.BORDER_REPLICATE,
        )

    def load_split(split_name: str) -> list[tuple[np.ndarray, np.ndarray, np.ndarray, float, float, float]]:
        samples: list[tuple[np.ndarray, np.ndarray, np.ndarray, float, float, float]] = []
        imgs_dir = work_dir / "images" / split_name
        lbls_dir = work_dir / "labels" / split_name
        for ip in sorted(imgs_dir.glob("*.jpg")):
            im = cv2.imread(str(ip))
            if im is None:
                continue
            ih, iw = im.shape[:2]
            lp = lbls_dir / f"{ip.stem}.txt"
            if not lp.is_file():
                continue
            H_img = get_drifted_H(im)
            H_inv = np.linalg.inv(H_img)
            for line in lp.read_text(encoding="utf-8").strip().splitlines():
                p = [float(x) for x in line.split()]
                if len(p) < 10:
                    continue
                cx, cy = p[5] * iw, p[6] * ih
                ex, ey = p[8] * iw, p[9] * ih
                rb = cv2.perspectiveTransform(np.array([[[cx, cy]], [[ex, ey]]], dtype=np.float32), H_img).reshape(2, 2)
                ang_rb = math.atan2(float(rb[1][0] - rb[0][0]), float(rb[1][1] - rb[0][1]))
                samples.append((im, H_img, H_inv, float(rb[0][0]), float(rb[0][1]), ang_rb))
        return samples

    train_s = load_split("train")
    val_s = load_split("val")
    if len(train_s) < 5:
        print(f"[STAGE2] insufficient train lids ({len(train_s)}), skipping Stage 2.", flush=True)
        return {}

    train_rot = [s for s in train_s if abs(math.degrees(s[5])) > 20.0]
    train_flat = [s for s in train_s if abs(math.degrees(s[5])) <= 20.0]
    print(f"[STAGE2] split balance: train_rot={len(train_rot)}, train_flat={len(train_flat)}, val={len(val_s)}", flush=True)

    class LidOrientNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            yy, xx = np.meshgrid(
                np.linspace(-1.0, 1.0, sz, dtype=np.float32),
                np.linspace(-1.0, 1.0, sz, dtype=np.float32),
                indexing="ij",
            )
            self.register_buffer("coords", torch.from_numpy(np.stack([xx, yy], axis=0)[None]))
            self.backbone = nn.Sequential(
                nn.Conv2d(5, 24, 3, stride=2, padding=1), nn.BatchNorm2d(24), nn.SiLU(),
                nn.Conv2d(24, 48, 3, stride=2, padding=1), nn.BatchNorm2d(48), nn.SiLU(),
                nn.Conv2d(48, 64, 3, stride=2, padding=1), nn.BatchNorm2d(64), nn.SiLU(),
                nn.Conv2d(64, 96, 3, stride=2, padding=1), nn.BatchNorm2d(96), nn.SiLU(),
                nn.Conv2d(96, 96, 3, stride=2, padding=1), nn.BatchNorm2d(96), nn.SiLU(),
                nn.Flatten(),
            )
            self.head = nn.Sequential(
                nn.Linear(96 * 3 * 3, 128), nn.SiLU(),
                nn.Dropout(0.1),
                nn.Linear(128, 4),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            c = self.coords.expand(x.shape[0], -1, -1, -1)
            return self.head(self.backbone(torch.cat([x, c], dim=1)))

    dev = torch.device(f"cuda:{dev_arg}" if isinstance(dev_arg, int) else ("cuda" if torch.cuda.is_available() and dev_arg != "cpu" else "cpu"))
    print(f"[STAGE2] training LidOrientNet train_lids={len(train_s)} val_lids={len(val_s)} epochs={epochs} on {dev}", flush=True)
    model = LidOrientNet().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=2e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    rng = random.Random(42)

    def make_batch(samples: list[Any], bs: int, augment: bool) -> tuple[torch.Tensor, torch.Tensor]:
        xs, ys = [], []
        for k in range(bs):
            if augment:
                if train_rot and train_flat:
                    pool = train_rot if rng.random() < 0.55 else train_flat
                    im, _, H_inv, rx, ry, ang_rb = rng.choice(pool)
                else:
                    im, _, H_inv, rx, ry, ang_rb = rng.choice(samples)
            else:
                im, _, H_inv, rx, ry, ang_rb = samples[k]
            jx = rng.uniform(-8.0, 8.0) if augment else 0.0
            jy = rng.uniform(-8.0, 8.0) if augment else 0.0
            patch = warp_patch(im, H_inv, rx + jx, ry + jy)
            dx_mm, dy_mm = -jx, -jy
            if augment:
                rot_deg = rng.uniform(-180.0, 180.0)
                sc = rng.uniform(0.88, 1.12)
                shx = rng.uniform(-0.07, 0.07)
                shy = rng.uniform(-0.07, 0.07)
                M_rot = cv2.getRotationMatrix2D((sz / 2.0, sz / 2.0), rot_deg, sc)
                M_sh = np.array([[1.0, shx, -shx * (sz / 2.0)], [shy, 1.0, -shy * (sz / 2.0)], [0.0, 0.0, 1.0]], dtype=np.float64)
                M_rot3 = np.vstack([M_rot, [0.0, 0.0, 1.0]])
                M_comb = (M_sh @ M_rot3)[:2, :]
                patch = cv2.warpAffine(patch, M_comb, (sz, sz), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                ang_eff = ang_rb - math.radians(rot_deg)
                cr, sr = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
                rx_m = cr * dx_mm + sr * (-dy_mm)
                ry_m = -(-sr * dx_mm + cr * (-dy_mm))
                dx_mm, dy_mm = rx_m * sc, ry_m * sc
                # Random outer-ring masking to suppress side-wall / pedestal shortcuts
                if rng.random() < 0.50:
                    rad_cut = rng.uniform(34.0, 42.0)
                    fill_bgr = np.array([rng.uniform(40, 140), rng.uniform(40, 140), rng.uniform(80, 190)], dtype=np.uint8)
                    patch[dist_grid > rad_cut] = fill_bgr
                alpha = rng.uniform(0.72, 1.28)
                beta = rng.uniform(-24.0, 24.0)
                patch = np.clip(patch.astype(np.float32) * alpha + beta, 0, 255).astype(np.uint8)
                if rng.random() < 0.25:
                    patch = cv2.GaussianBlur(patch, (3, 3), 0)
            else:
                ang_eff = ang_rb
            rgb = cv2.cvtColor(patch, cv2.COLOR_BGR2RGB).transpose(2, 0, 1).astype(np.float32) / 255.0
            xs.append(rgb)
            ys.append([math.sin(ang_eff), math.cos(ang_eff), dx_mm / 10.0, dy_mm / 10.0])
        return torch.tensor(np.array(xs), device=dev), torch.tensor(np.array(ys, dtype=np.float32), device=dev)

    def eval_val_tta4(samples: list[Any], run_dev: Any) -> tuple[list[float], list[float]]:
        errs: list[float] = []
        cerrs: list[float] = []
        with torch.no_grad():
            for im, _, H_inv, rx, ry, ang_rb in samples:
                patch = warp_patch(im, H_inv, rx, ry)
                s_sum, c_sum, dx_sum, dy_sum = 0.0, 0.0, 0.0, 0.0
                for k_rot in range(4):
                    p_rot = np.rot90(patch, k_rot)
                    rgb = cv2.cvtColor(p_rot, cv2.COLOR_BGR2RGB).transpose(2, 0, 1).astype(np.float32) / 255.0
                    xt = torch.from_numpy(rgb[None]).to(run_dev)
                    out_k = model(xt)[0].detach().cpu().numpy()
                    sa, ca = float(out_k[0]), float(out_k[1])
                    nm = math.hypot(sa, ca)
                    if nm < 1e-6:
                        continue
                    sa /= nm
                    ca /= nm
                    dx_k = max(-12.0, min(12.0, float(out_k[2]) * 10.0))
                    dy_k = max(-12.0, min(12.0, float(out_k[3]) * 10.0))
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
                pred_ang = math.degrees(math.atan2(s_sum, c_sum))
                gt_ang = math.degrees(ang_rb)
                errs.append(abs((pred_ang - gt_ang + 180.0) % 360.0 - 180.0))
                cerrs.append(math.hypot(dx_sum / 4.0, dy_sum / 4.0))
        return errs, cerrs

    best_state = None
    best_val_err = 999.0
    for ep in range(1, epochs + 1):
        model.train()
        for _ in range(12):
            xb, yb = make_batch(train_s, bs=64, augment=True)
            out = model(xb)
            dir_p = F.normalize(out[:, :2], dim=1)
            cos_sim = (dir_p * yb[:, :2]).sum(dim=1)
            ang_loss = (1.0 - cos_sim).mean() + 0.5 * F.mse_loss(dir_p, yb[:, :2])
            loss = ang_loss + 1.0 * F.smooth_l1_loss(out[:, 2:], yb[:, 2:])
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        if val_s and (ep % 20 == 0 or ep == epochs):
            model.eval()
            errs, _ = eval_val_tta4(val_s, dev)
            m_err = float(np.mean(errs))
            if m_err <= best_val_err:
                best_val_err = m_err
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            if ep % 60 == 0 or ep == epochs:
                print(f"[STAGE2] ep={ep:3d} loss={loss.item():.4f} val_tta4_mean={m_err:.2f}deg max={float(np.max(errs)):.2f}deg", flush=True)

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval().cpu()

    out_onnx.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros(1, 3, sz, sz, dtype=torch.float32)
    torch.onnx.export(
        model,
        dummy,
        str(out_onnx),
        input_names=["input"],
        output_names=["output"],
        opset_version=12,
        do_constant_folding=True,
    )
    _clamp_onnx_ir(out_onnx, 9)

    val_metrics: dict[str, Any] = {"orient_onnx_path": str(out_onnx)}
    if val_s:
        errs, cerrs = eval_val_tta4(val_s, torch.device("cpu"))
        val_metrics.update({
            "orient_val_mean_ang_deg": round(float(np.mean(errs)), 2),
            "orient_val_median_ang_deg": round(float(np.median(errs)), 2),
            "orient_val_max_ang_deg": round(float(np.max(errs)), 2),
            "orient_val_mean_ctr_mm": round(float(np.mean(cerrs)), 2),
        })
    print(f"[STAGE2 EXPORT OK] {out_onnx} metrics={val_metrics}", flush=True)
    return val_metrics


def build_split(raw_dir: Path, labels_dir: Path, work_dir: Path, val_ratio: float = 0.15) -> tuple[int, int]:
    pairs: list[tuple[Path, Path]] = []
    for lbl in sorted(labels_dir.glob("*.txt")):
        img = raw_dir / f"{lbl.stem}.jpg"
        if img.is_file():
            pairs.append((img, lbl))

    if len(pairs) < 5:
        raise RuntimeError(f"라벨링된 이미지가 부족합니다 ({len(pairs)}장). 최소 5장 이상 라벨링해 주세요.")

    if work_dir.exists():
        shutil.rmtree(work_dir)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (work_dir / sub).mkdir(parents=True, exist_ok=True)

    rng = random.Random(42)
    shuffled = list(pairs)
    rng.shuffle(shuffled)
    n_val = max(1, int(round(len(shuffled) * val_ratio)))
    val_set = shuffled[:n_val]
    train_set = shuffled[n_val:]

    for split_name, subset in (("train", train_set), ("val", val_set)):
        for img_p, lbl_p in subset:
            shutil.copy2(img_p, work_dir / "images" / split_name / img_p.name)
            shutil.copy2(lbl_p, work_dir / "labels" / split_name / lbl_p.name)

    yaml_text = "\n".join([
        f"path: {work_dir.as_posix()}",
        "train: images/train",
        "val: images/val",
        "kpt_shape: [2, 3]",
        "flip_idx: [0, 1]",
        "names:",
        "  0: lid",
        "",
    ])
    (work_dir / "data.yaml").write_text(yaml_text, encoding="utf-8")
    return len(train_set), len(val_set)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--stage2-only", action="store_true")
    ap.add_argument("--stage2-epochs", type=int, default=240)
    args = ap.parse_args()

    n_train, n_val = build_split(RAW_DIR, LABELS_DIR, WORK_DIR)
    print(f"[DATASET] train={n_train}, val={n_val}", flush=True)

    import onnxruntime as ort  # type: ignore
    import torch  # type: ignore

    dev = (0 if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device

    if args.stage2_only:
        stage2_meta = _train_stage2_orient(WORK_DIR, HOMOGRAPHY_JSON, OUT_ORIENT_ONNX, dev, epochs=int(args.stage2_epochs))
        existing_meta: dict[str, Any] = {}
        if OUT_META.is_file():
            try:
                existing_meta = json.loads(OUT_META.read_text(encoding="utf-8"))
            except Exception:
                existing_meta = {}
        metrics = dict(existing_meta.get("metrics") or {})
        metrics.update(stage2_meta)
        existing_meta.update({
            "orient_trained_at": datetime.now().isoformat(timespec="seconds"),
            "orient_onnx_path": stage2_meta.get("orient_onnx_path", str(OUT_ORIENT_ONNX)),
            "metrics": metrics,
        })
        OUT_META.write_text(json.dumps(existing_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    from ultralytics import YOLO  # type: ignore

    print(f"[TRAIN] starting YOLO11n-pose epochs={args.epochs} imgsz={args.imgsz} device={dev}", flush=True)

    runs_dir = ROOT_DIR / "data" / "r2_dataset" / "runs"
    base_pt = ROOT_DIR / "yolo11n-pose.pt"
    model = YOLO(str(base_pt) if base_pt.is_file() else "yolo11n-pose.pt")
    results = model.train(
        data=str(WORK_DIR / "data.yaml"),
        epochs=int(args.epochs),
        imgsz=int(args.imgsz),
        batch=int(args.batch),
        device=dev,
        degrees=10.0,
        fliplr=0.0,
        flipud=0.0,
        mosaic=0.4,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        scale=0.35,
        workers=2,
        project=str(runs_dir),
        name="lid_pose",
        exist_ok=True,
    )

    best_pt = runs_dir / "lid_pose" / "weights" / "best.pt"
    if not best_pt.is_file():
        raise RuntimeError(f"best.pt를 찾을 수 없습니다: {best_pt}")

    best_model = YOLO(str(best_pt))
    exported = Path(best_model.export(format="onnx", imgsz=int(args.imgsz), opset=12, simplify=False))
    if not exported.is_file():
        raise RuntimeError(f"ONNX export 실패: {exported}")

    OUT_ONNX.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exported, OUT_ONNX)
    _clamp_onnx_ir(OUT_ONNX, 9)

    sess = ort.InferenceSession(str(OUT_ONNX), providers=["CPUExecutionProvider"])
    in_shape = sess.get_inputs()[0].shape
    out_shape = sess.get_outputs()[0].shape

    stage2_meta = _train_stage2_orient(WORK_DIR, HOMOGRAPHY_JSON, OUT_ORIENT_ONNX, dev, epochs=int(args.stage2_epochs))

    metrics = {}
    if hasattr(results, "results_dict") and isinstance(results.results_dict, dict):
        metrics = {str(k): round(float(v), 4) for k, v in results.results_dict.items()}
    metrics.update(stage2_meta)

    meta = {
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "train_count": n_train,
        "val_count": n_val,
        "epochs": int(args.epochs),
        "imgsz": int(args.imgsz),
        "device": str(dev),
        "onnx_path": str(OUT_ONNX),
        "orient_onnx_path": stage2_meta.get("orient_onnx_path"),
        "onnx_in_shape": [str(x) for x in in_shape],
        "onnx_out_shape": [str(x) for x in out_shape],
        "metrics": metrics,
    }
    OUT_META.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[EXPORT OK] {OUT_ONNX} in={in_shape} out={out_shape}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
