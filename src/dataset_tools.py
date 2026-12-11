"""Dataset auditing, data.yaml synchronization, and Roboflow ZIP import tools."""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

CLASS_NAMES: dict[int, str] = {0: "pos", 1: "neg", 2: "empty"}
NAME_TO_ID: dict[str, int] = {v: k for k, v in CLASS_NAMES.items()}
TARGETS: dict[str, int] = {"train": 150, "val": 40}
IMAGE_EXTS: set[str] = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
_RF_STEM_RE = re.compile(r"^(.+?)\.rf\.[0-9a-fA-F]+$")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_data_yaml(dataset_dir: str | Path) -> Path:
    """Write data.yaml with ASCII POSIX absolute path and fixed 3-class mapping."""
    ds = Path(dataset_dir).resolve()
    ds.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val"):
        (ds / split / "images").mkdir(parents=True, exist_ok=True)
        (ds / split / "labels").mkdir(parents=True, exist_ok=True)

    posix_path = ds.as_posix()
    payload = {
        "path": posix_path,
        "train": "train/images",
        "val": "val/images",
        "names": CLASS_NAMES,
    }
    yaml_path = ds / "data.yaml"
    yaml_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=False),
        encoding="utf-8",
    )
    return yaml_path


def _parse_label_file(lbl_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse a YOLO detection label file and validate normalized bounding boxes."""
    boxes: list[dict[str, Any]] = []
    errors: list[str] = []
    text = lbl_path.read_text(encoding="utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return boxes, []  # background image (empty rail etc.): YOLO trains on it as "nothing here"

    for idx, line in enumerate(lines, start=1):
        parts = line.split()
        if len(parts) != 5:
            errors.append(f"{lbl_path.name}:{idx} 토큰 수 오류 ({len(parts)}개, 5개 필요)")
            continue
        try:
            cls_id = int(parts[0])
            cx, cy, w, h = [float(v) for v in parts[1:5]]
        except ValueError:
            errors.append(f"{lbl_path.name}:{idx} 숫자 파싱 실패: '{line}'")
            continue
        if cls_id not in CLASS_NAMES:
            errors.append(f"{lbl_path.name}:{idx} 미지원 클래스 ID {cls_id} (허용: 0,1,2)")
            continue
        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
            errors.append(
                f"{lbl_path.name}:{idx} 정규화 좌표 범위 초과 (cx={cx:.3f}, cy={cy:.3f}, w={w:.3f}, h={h:.3f})"
            )
            continue
        boxes.append({"cls_id": cls_id, "cls": CLASS_NAMES[cls_id], "cx": cx, "cy": cy, "w": w, "h": h})
    return boxes, errors


def audit_dataset(dataset_dir: str | Path) -> dict[str, Any]:
    """Audit train/val images, labels, class balance, leakage, and Roboflow augmentation."""
    ds = Path(dataset_dir).resolve()
    errors: list[str] = []
    warnings: list[str] = []

    posix_str = ds.as_posix()
    if not posix_str.isascii():
        errors.append(f"데이터셋 경로에 비영문 문자가 포함되어 있습니다 (YOLO/OpenCV 한글 경로 오류 위험): {posix_str}")

    split_reports: dict[str, Any] = {}
    hashes_by_split: dict[str, dict[str, list[str]]] = {"train": defaultdict(list), "val": defaultdict(list)}

    for split in ("train", "val"):
        img_dir = ds / split / "images"
        lbl_dir = ds / split / "labels"
        imgs = sorted([p for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]) if img_dir.is_dir() else []
        lbls = sorted([p for p in lbl_dir.iterdir() if p.is_file() and p.suffix.lower() == ".txt"]) if lbl_dir.is_dir() else []

        img_by_stem = {p.stem: p for p in imgs}
        lbl_by_stem = {p.stem: p for p in lbls}

        missing_labels = sorted(set(img_by_stem) - set(lbl_by_stem))
        orphan_labels = sorted(set(lbl_by_stem) - set(img_by_stem))
        if missing_labels:
            errors.append(f"[{split}] 라벨 누락 {len(missing_labels)}건: {', '.join(missing_labels[:5])}")
        if orphan_labels:
            warnings.append(f"[{split}] 이미지 없는 고아 라벨 {len(orphan_labels)}건: {', '.join(orphan_labels[:5])}")

        class_counts: Counter[str] = Counter()
        box_count_hist: Counter[int] = Counter()
        non_four_imgs: list[str] = []
        background_imgs = 0
        label_errors: list[str] = []
        rf_bases: dict[str, list[str]] = defaultdict(list)

        for stem, img_path in img_by_stem.items():
            digest = _sha256_file(img_path)
            hashes_by_split[split][digest].append(img_path.name)

            m = _RF_STEM_RE.match(stem)
            if m:
                rf_bases[m.group(1)].append(img_path.name)

            lbl_path = lbl_by_stem.get(stem)
            if lbl_path is not None:
                boxes, l_errs = _parse_label_file(lbl_path)
                if l_errs:
                    label_errors.extend(l_errs)
                box_count_hist[len(boxes)] += 1
                if not boxes and not l_errs:
                    background_imgs += 1
                elif len(boxes) != 4:
                    non_four_imgs.append(f"{img_path.name}({len(boxes)})")
                for b in boxes:
                    class_counts[b["cls"]] += 1

        if label_errors:
            errors.extend([f"[{split}] {e}" for e in label_errors[:10]])
            if len(label_errors) > 10:
                errors.append(f"[{split}] ... 외 라벨 문법 오류 {len(label_errors) - 10}건")

        within_dups = [names for names in hashes_by_split[split].values() if len(names) > 1]
        if within_dups:
            warnings.append(f"[{split}] 동일 이미지 중복 {len(within_dups)}세트 (예: {within_dups[0]})")

        aug_groups = {base: names for base, names in rf_bases.items() if len(names) > 1}
        if aug_groups:
            warnings.append(
                f"[{split}] Roboflow 증강(.rf.*) 파생 중복 {len(aug_groups)}개 원판 감지 — Augmentation=0 Raw 원칙 확인 필요"
            )

        if background_imgs:
            warnings.append(
                f"[{split}] 배경 사진(빈 라벨) {background_imgs}장 - 빈 레일 등 '아무것도 없음' 학습용 (정상)"
            )
        if non_four_imgs:
            warnings.append(
                f"[{split}] 박스 개수 != 4인 이미지 {len(non_four_imgs)}장 (예: {', '.join(non_four_imgs[:4])})"
            )

        target = TARGETS[split]
        if len(imgs) == 0:
            errors.append(f"[{split}] 이미지가 0장입니다 (권장 {target}장).")
        elif len(imgs) < target:
            warnings.append(f"[{split}] 현재 {len(imgs)}장 / 권장 {target}장 (부족: {target - len(imgs)}장)")

        split_reports[split] = {
            "images": len(imgs),
            "labels": len(lbls),
            "target": target,
            "missing_labels": missing_labels,
            "orphan_labels": orphan_labels,
            "class_counts": {name: int(class_counts.get(name, 0)) for name in CLASS_NAMES.values()},
            "box_count_hist": {str(k): int(v) for k, v in sorted(box_count_hist.items())},
            "non_four_count": len(non_four_imgs),
            "background_images": background_imgs,
            "roboflow_aug_groups": len(aug_groups),
        }

    # Cross-split leakage check (train <-> val identical SHA-256)
    leak_hashes = set(hashes_by_split["train"].keys()) & set(hashes_by_split["val"].keys())
    leaks = [
        {"train": hashes_by_split["train"][h], "val": hashes_by_split["val"][h]}
        for h in sorted(leak_hashes)
    ]
    if leaks:
        errors.append(
            f"[데이터 누수] train과 val에 완전히 동일한 파일이 {len(leaks)}건 중복 존재합니다 (별도 세션 촬영 원칙 위반): "
            f"{leaks[0]['train'][0]} == {leaks[0]['val'][0]}"
        )

    yaml_exists = (ds / "data.yaml").is_file()
    if not yaml_exists:
        warnings.append("data.yaml이 아직 없습니다. sync_data_yaml 또는 check_dataset --sync-yaml로 생성하세요.")

    return {
        "dataset_dir": posix_str,
        "yaml_exists": yaml_exists,
        "splits": split_reports,
        "total_images": split_reports["train"]["images"] + split_reports["val"]["images"],
        "cross_split_leaks": leaks,
        "errors": errors,
        "warnings": warnings,
        "ready_for_training": len(errors) == 0,
    }


def _build_class_remap(zip_yaml_bytes: bytes | None) -> dict[int, int]:
    """Map source Roboflow class IDs onto canonical {0: pos, 1: neg, 2: empty}."""
    if not zip_yaml_bytes:
        return {0: 0, 1: 1, 2: 2}
    parsed = yaml.safe_load(zip_yaml_bytes.decode("utf-8", errors="replace")) or {}
    names = parsed.get("names")
    id_to_name: dict[int, str] = {}
    if isinstance(names, list):
        id_to_name = {i: str(n).strip().lower() for i, n in enumerate(names)}
    elif isinstance(names, dict):
        id_to_name = {int(k): str(v).strip().lower() for k, v in names.items()}
    else:
        return {0: 0, 1: 1, 2: 2}

    remap: dict[int, int] = {}
    for src_id, raw_name in id_to_name.items():
        norm = raw_name.replace("+", "pos").replace("-", "neg")
        if norm in NAME_TO_ID:
            remap[src_id] = NAME_TO_ID[norm]
        elif "pos" in norm or "plus" in norm:
            remap[src_id] = 0
        elif "neg" in norm or "minus" in norm:
            remap[src_id] = 1
        elif "empty" in norm or "none" in norm or "miss" in norm:
            remap[src_id] = 2
        else:
            remap[src_id] = src_id
    return remap


def _remap_label_text(text: str, remap: dict[int, int]) -> str:
    out_lines: list[str] = []
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) == 5:
            try:
                src_id = int(parts[0])
                parts[0] = str(remap.get(src_id, src_id))
            except ValueError:
                pass
            out_lines.append(" ".join(parts))
        elif line.strip():
            out_lines.append(line.strip())
    return "\n".join(out_lines) + ("\n" if out_lines else "")


def import_roboflow_zip(
    zip_bytes: bytes,
    dataset_dir: str | Path,
    clear_existing: bool = False,
) -> dict[str, Any]:
    """Extract a Roboflow YOLOv8 export zip into train/val with class-ID normalization."""
    ds = Path(dataset_dir).resolve()
    if clear_existing:
        for split in ("train", "val"):
            for sub in ("images", "labels"):
                d = ds / split / sub
                if d.is_dir():
                    for p in d.iterdir():
                        if p.is_file() and p.name != ".gitkeep":
                            p.unlink()

    sync_data_yaml(ds)

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        yaml_member = next((n for n in zf.namelist() if n.lower().endswith("data.yaml")), None)
        remap = _build_class_remap(zf.read(yaml_member) if yaml_member else None)

        imported = {"train_images": 0, "train_labels": 0, "val_images": 0, "val_labels": 0, "skipped": 0}
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = [p for p in Path(info.filename).parts if p not in {".", ""}]
            low = [p.lower() for p in parts]
            target_split = None
            if "train" in low:
                target_split = "train"
            elif "valid" in low or "val" in low:
                target_split = "val"
            if target_split is None:
                continue

            fname = parts[-1]
            ext = Path(fname).suffix.lower()
            if "images" in low and ext in IMAGE_EXTS:
                dst = ds / target_split / "images" / fname
                dst.write_bytes(zf.read(info.filename))
                imported[f"{target_split}_images"] += 1
            elif "labels" in low and ext == ".txt":
                raw_txt = zf.read(info.filename).decode("utf-8", errors="replace")
                dst = ds / target_split / "labels" / fname
                dst.write_text(_remap_label_text(raw_txt, remap), encoding="utf-8")
                imported[f"{target_split}_labels"] += 1
            else:
                imported["skipped"] += 1

    audit = audit_dataset(ds)
    return {"imported": imported, "class_remap": remap, "audit": audit}


def save_uploaded_sample(
    dataset_dir: str | Path,
    split: str,
    filename: str,
    img_bytes: bytes,
    label_text: str | None = None,
) -> dict[str, Any]:
    """Save a single uploaded image (and optional YOLO label) into train or val."""
    if split not in ("train", "val"):
        raise ValueError("split은 'train' 또는 'val'이어야 합니다.")
    safe_name = Path(filename).name
    if Path(safe_name).suffix.lower() not in IMAGE_EXTS:
        raise ValueError(f"지원하지 않는 이미지 확장자입니다: {safe_name}")

    ds = Path(dataset_dir).resolve()
    sync_data_yaml(ds)
    img_path = ds / split / "images" / safe_name
    img_path.write_bytes(img_bytes)

    lbl_saved = False
    if label_text is not None and label_text.strip():
        lbl_path = ds / split / "labels" / f"{Path(safe_name).stem}.txt"
        lbl_path.write_text(label_text.strip() + "\n", encoding="utf-8")
        lbl_saved = True

    return {"split": split, "filename": safe_name, "label_saved": lbl_saved}


def save_sample_labels(
    dataset_dir: str | Path,
    split: str,
    filename: str,
    boxes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and write YOLO label file for an existing dataset image."""
    if split not in ("train", "val"):
        raise ValueError("split은 'train' 또는 'val'이어야 합니다.")
    ds = Path(dataset_dir).resolve()
    img_dir = (ds / split / "images").resolve()
    img_path = (img_dir / Path(filename).name).resolve()
    if not img_path.is_relative_to(img_dir) or not img_path.is_file():
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {filename}")

    lbl_dir = ds / split / "labels"
    lbl_dir.mkdir(parents=True, exist_ok=True)
    lbl_path = lbl_dir / f"{img_path.stem}.txt"

    if not boxes:
        lbl_path.unlink(missing_ok=True)
        return {"split": split, "filename": img_path.name, "box_count": 0}

    lines: list[str] = []
    for idx, b in enumerate(boxes, start=1):
        cls_id = int(b["cls_id"])
        if cls_id not in CLASS_NAMES:
            raise ValueError(f"박스 #{idx}: 지원하지 않는 클래스 ID {cls_id}")
        cx = float(b["cx"])
        cy = float(b["cy"])
        w = float(b["w"])
        h = float(b["h"])
        if not (0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0 and 0.0 < w <= 1.0 and 0.0 < h <= 1.0):
            raise ValueError(f"박스 #{idx}: 정규화 좌표 범위 오류")
        lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")

    lbl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"split": split, "filename": img_path.name, "box_count": len(lines)}


def delete_sample(dataset_dir: str | Path, split: str, filename: str) -> dict[str, Any]:
    """Delete an image and its matching label file from train or val."""
    if split not in ("train", "val"):
        raise ValueError("split은 'train' 또는 'val'이어야 합니다.")
    ds = Path(dataset_dir).resolve()
    img_dir = (ds / split / "images").resolve()
    img_path = (img_dir / Path(filename).name).resolve()
    if not img_path.is_relative_to(img_dir) or not img_path.is_file():
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {filename}")
    lbl_path = ds / split / "labels" / f"{img_path.stem}.txt"
    img_path.unlink(missing_ok=True)
    lbl_path.unlink(missing_ok=True)
    return {"split": split, "deleted": img_path.name}


def list_split_samples(dataset_dir: str | Path, split: str, limit: int = 60) -> list[dict[str, Any]]:
    """List image samples in a split along with parsed YOLO boxes for preview."""
    if split not in ("train", "val"):
        raise ValueError("split은 'train' 또는 'val'이어야 합니다.")
    ds = Path(dataset_dir).resolve()
    img_dir = ds / split / "images"
    lbl_dir = ds / split / "labels"
    if not img_dir.is_dir():
        return []
    imgs = sorted(
        [p for p in img_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:limit]

    items: list[dict[str, Any]] = []
    for p in imgs:
        lbl_path = lbl_dir / f"{p.stem}.txt"
        boxes: list[dict[str, Any]] = []
        errs: list[str] = []
        if lbl_path.is_file():
            boxes, errs = _parse_label_file(lbl_path)
        items.append(
            {
                "filename": p.name,
                "has_label": lbl_path.is_file(),
                "boxes": boxes,
                "label_errors": errs,
                "size_kb": round(p.stat().st_size / 1024.0, 1),
            }
        )
    return items
