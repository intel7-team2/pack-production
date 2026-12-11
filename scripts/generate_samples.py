"""scripts/generate_samples.py — Generate deterministic V1 synthetic top-view test images."""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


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
    print(f"[SAMPLES] 생성 완료: {ROOT_DIR / 'samples'}")


if __name__ == "__main__":
    main()
