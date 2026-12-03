"""scripts/generate_samples.py — Generate deterministic V2 and V1 synthetic test images."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _make_v2_base() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Create 640x480 bright matte backdrop (luma ~225) with lower pack body."""
    img = Image.new("RGB", (640, 480), (225, 225, 225))
    draw = ImageDraw.Draw(img)
    # Aluminum jig (bottom) and v9 pack main body (below lid line y=305)
    draw.rectangle([130, 420, 510, 450], fill=(140, 145, 152))
    draw.rectangle([155, 305, 485, 420], fill=(95, 98, 102), outline=(55, 58, 62), width=2)
    return img, draw


def generate_v2_samples(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. 0deg PASS: lid at y=220..305, clean top_roi [150,195,490,215], matte black marker in dir_roi [280,255,360,285]
    im, dr = _make_v2_base()
    dr.rectangle([155, 220, 485, 305], fill=(125, 128, 134), outline=(70, 74, 80), width=2)
    dr.rectangle([265, 248, 375, 292], fill=(24, 24, 24))  # 15x6mm matte black front marker
    im.save(out_dir / "01_0deg_pass.png")

    # 2. 180deg NG 203: same lid height, NO matte black marker -> dir_mean_luma ~128 (> 65)
    im, dr = _make_v2_base()
    dr.rectangle([155, 220, 485, 305], fill=(125, 128, 134), outline=(70, 74, 80), width=2)
    im.save(out_dir / "02_180deg_ng203.png")

    # 3. Lifted NG 202: lid shifted upward into top_roi [150,195,490,215] -> top_intrusion_pct > 5%
    im, dr = _make_v2_base()
    dr.rectangle([155, 200, 485, 285], fill=(125, 128, 134), outline=(70, 74, 80), width=2)
    dr.rectangle([265, 232, 375, 274], fill=(24, 24, 24))
    im.save(out_dir / "03_lifted_ng202.png")

    # 4. Missing lid NG 201: no lid above y=305 -> mid_roi sees backdrop 225 -> mid_fill_pct ~0%
    im, _ = _make_v2_base()
    im.save(out_dir / "04_missing_ng201.png")


def _draw_v1_pack(out_path: Path, slots: dict[str, str]) -> None:
    """Create a 640x480 top-down 2x2 mock pack image for visual UI testing."""
    img = Image.new("RGB", (640, 480), (42, 46, 54))
    dr = ImageDraw.Draw(img)
    dr.rounded_rectangle([140, 60, 500, 420], radius=24, fill=(75, 82, 92), outline=(140, 148, 160), width=3)
    centers = {
        "A": (245, 165),
        "B": (395, 165),
        "C": (395, 315),
        "D": (245, 315),
    }
    for name, (cx, cy) in centers.items():
        st = slots[name]
        r = 56
        if st == "pos":
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(48, 158, 118), outline=(220, 230, 235), width=3)
            dr.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=(210, 215, 222))
            dr.text((cx - 10, cy - 6), f"{name}+", fill=(20, 20, 20))
        elif st == "neg":
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(205, 165, 65), outline=(220, 230, 235), width=3)
            dr.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], fill=(165, 172, 180))
            dr.text((cx - 10, cy - 6), f"{name}-", fill=(20, 20, 20))
        else:
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 26, 30), outline=(120, 60, 70), width=2)
            dr.text((cx - 18, cy - 6), f"{name}:EMPTY", fill=(244, 63, 94))
    img.save(out_path)


def generate_v1_samples(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _draw_v1_pack(out_dir / "01_normal_cw.png", {"A": "pos", "B": "neg", "C": "pos", "D": "neg"})
    _draw_v1_pack(out_dir / "02_reversed.png", {"A": "pos", "B": "pos", "C": "pos", "D": "neg"})
    _draw_v1_pack(out_dir / "03_missing.png", {"A": "pos", "B": "neg", "C": "pos", "D": "empty"})


def main() -> None:
    generate_v1_samples(ROOT_DIR / "samples" / "v1")
    generate_v2_samples(ROOT_DIR / "samples" / "v2")
    print(f"[SAMPLES] 생성 완료: {ROOT_DIR / 'samples'}")


if __name__ == "__main__":
    main()
