"""scripts/generate_samples.py — Generate deterministic V2 synthetic side-view test images."""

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
    """Side view samples. The pack is keyed, so a wrong orientation makes the lid sit high/tilted."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    lid_fill, lid_line = (125, 128, 134), (70, 74, 80)

    # 1. Seated lid PASS: lid top edge at y=220 (= ref_edge_y), sits on the body at y=305
    im, dr = _make_v2_base()
    dr.rectangle([155, 220, 485, 305], fill=lid_fill, outline=lid_line, width=2)
    im.save(out_dir / "01_seated_pass.png")

    # 2. Wrong orientation NG 202: a bump hits a non-matching groove -> lid tilts, left side 16px high
    im, dr = _make_v2_base()
    dr.polygon([(155, 204), (485, 220), (485, 305), (155, 293)], fill=lid_fill, outline=lid_line)
    im.save(out_dir / "02_wrong_dir_tilted_ng202.png")

    # 3. Lifted NG 202: lid resting 20px high over its whole width (gap above the body)
    im, dr = _make_v2_base()
    dr.rectangle([155, 200, 485, 285], fill=lid_fill, outline=lid_line, width=2)
    im.save(out_dir / "03_lifted_ng202.png")

    # 4. Missing lid NG 201: nothing above the body -> mid_roi sees the backdrop
    im, _ = _make_v2_base()
    im.save(out_dir / "04_missing_ng201.png")


def main() -> None:
    generate_v2_samples(ROOT_DIR / "samples" / "v2")
    print(f"[SAMPLES] 생성 완료: {ROOT_DIR / 'samples'}")


if __name__ == "__main__":
    main()
