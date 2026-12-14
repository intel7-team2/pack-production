"""실물 셀 QR 라벨 A4 한 장 (pack-production docs/process.md "셀 ID 확인", 12/9 결정)

- 실물 셀 ID: P001 ~ P024 (트레이 2개 x 12칸). QR 내용은 ID 문자열만.
- 셀 하나에 라벨 2장 (옆면 앞·뒤), 같은 ID. 그래서 같은 ID가 두 장씩 나란히 나온다.
- 라벨 위쪽(QR 위)을 셀 + 극 쪽으로 붙인다. 1 cm 라벨 글자 "P001 +▲"의 ▲가 + 쪽.
- 위: 1 x 1 cm, 아래: 0.5 x 0.5 cm. 크기는 QR(여백 포함) 정사각형 기준.
- 인쇄할 때 "실제 크기(100%)"로. "페이지에 맞춤"을 켜면 크기가 줄어든다.

실행: py -3.13 make_cell_qr.py            -> cell_qr_A4_<첫 ID>-<끝 ID>.pdf (1 cm + 0.5 cm)
      py -3.13 make_cell_qr.py --sizes 15 -> cell_qr_A4_<첫 ID>-<끝 ID>_15mm.pdf (1.5 cm만, 12/14 RealSense 23 cm 거리용)
"""
import argparse
import csv
from pathlib import Path

import segno
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ID_FILE = Path(__file__).with_name("cell_ids.txt")   # get_cells.ps1이 DB에서 뽑아 둔 실제 셀 ID (있으면 이걸 씀)
DETAIL_FILE = Path(__file__).with_name("cell_ids_detail.csv")   # side 열(+/-)이 있으면 트레이별로 나눠 찍음
if ID_FILE.exists():
    IDS = [s.strip() for s in ID_FILE.read_text(encoding="ascii").splitlines() if s.strip()]
else:
    IDS = [f"P{n:03d}" for n in range(1, 25)]


def groups():
    """[(제목, [ID…])]. cell_ids_detail.csv에 side 열이 있고 cell_ids.txt와 같은 ID면 + / − 트레이로 나눈다"""
    if DETAIL_FILE.exists():
        with DETAIL_FILE.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        if rows and "side" in rows[0] and [r["cell_id"] for r in rows] == IDS:
            out = []
            for side, name in (("+", "PLUS tray (+ pole up)"), ("-", "MINUS tray (- pole up)")):
                ids = [r["cell_id"] for r in rows if r["side"] == side]
                if ids:
                    out.append((name, ids))
            return out
    return [("", IDS)]
COPIES = 2                       # 셀 하나에 라벨 2장 (앞·뒤)
BORDER = 2                       # QR 둘레 흰 여백 (모듈 수). 라벨 안에 들어감. 작은 라벨이라 2
ERROR = "m"                      # 최소 M. 같은 크기(버전) 안에서 가능한 한 높게 올림 (boost)

MARGIN = 10 * mm
GAP = 2 * mm                     # 라벨 사이 간격 (자를 자리)
TEXT_H = 3.5 * mm                  # QR 아래 글자 줄


def draw_qr(c, data, x, y, size):
    """(x, y) = 왼쪽 아래, size = 여백 포함 한 변"""
    q = segno.make(data, error=ERROR, micro=False, boost_error=True)
    m = q.matrix
    n = len(m) + 2 * BORDER
    cell = size / n
    c.setFillGray(1)
    c.rect(x, y, size, size, stroke=0, fill=1)
    c.setFillGray(0)
    p = c.beginPath()                       # 가로로 이어진 검은 칸을 한 사각형으로, 한 경로로 칠해 이음매 없앰
    for r, row in enumerate(m):
        col = 0
        while col < len(row):
            if row[col]:
                end = col
                while end < len(row) and row[end]:
                    end += 1
                p.rect(x + (col + BORDER) * cell, y + size - (r + 1 + BORDER) * cell,
                       (end - col) * cell, cell)
                col = end
            else:
                col += 1
    c.drawPath(p, stroke=0, fill=1, fillMode=1)   # nonzero: 겹친 곳도 칠함
    return q.version, cell / mm


def layout(c, size_mm, ids):
    """(per_row, box_w, pitch_x, pitch_y, tri, fs, txt_of)"""
    size = size_mm * mm
    tri = 1.2 * mm if size_mm >= 10 else 0           # + 쪽 표시 삼각형 (1 cm만)
    fs = 6 if size_mm >= 15 else 5 if size_mm >= 10 else 4
    txt_of = (lambda d: f"{d} +") if size_mm >= 10 else (lambda d: d)
    tw_max = max(c.stringWidth(txt_of(d), "Helvetica", fs) for d in ids) + tri
    box_w = max(size, tw_max + 0.6 * mm)               # 자르는 칸 폭: QR과 글자 중 넓은 쪽 (긴 ID도 안 잘림)
    pitch_x = box_w + GAP
    pitch_y = size + TEXT_H + GAP
    width = A4[0] - 2 * MARGIN
    per_row = int((width + GAP) // pitch_x) // COPIES * COPIES   # 같은 ID 두 장이 줄 바뀜 없이 붙게
    return per_row, box_w, pitch_x, pitch_y, tri, fs, txt_of


def height(c, size_mm, ids):
    per_row, _, _, pitch_y, *_ = layout(c, size_mm, ids)
    return 7 * mm + -(-len(ids) * COPIES // per_row) * pitch_y


def section(c, top, size_mm, title, ids):
    size = size_mm * mm
    per_row, box_w, pitch_x, pitch_y, tri, fs, txt_of = layout(c, size_mm, ids)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(MARGIN, top - 4 * mm, title)
    y0 = top - 7 * mm
    labels = [i for i in ids for _ in range(COPIES)]
    info = None
    for k, data in enumerate(labels):
        r, col = divmod(k, per_row)
        bx0 = MARGIN + col * pitch_x                   # 칸 왼쪽
        x = bx0 + (box_w - size) / 2                   # QR은 칸 가운데
        y = y0 - r * pitch_y - size
        info = draw_qr(c, data, x, y, size)
        txt = txt_of(data)
        c.setFont("Helvetica", fs)
        tw = c.stringWidth(txt, "Helvetica", fs)
        ty = y - 2.5 * mm
        tx = bx0 + box_w / 2 - (tw + tri) / 2
        c.drawString(tx, ty, txt)
        if tri:                                   # Helvetica에 ▲ 글자가 없어 직접 그림
            p = c.beginPath()
            bx = tx + tw + 0.2 * mm
            p.moveTo(bx, ty)
            p.lineTo(bx + tri, ty)
            p.lineTo(bx + tri / 2, ty + tri)
            p.close()
            c.drawPath(p, stroke=0, fill=1)
        c.setStrokeGray(0.75)
        c.setLineWidth(0.2)
        c.setDash(1, 1.5)
        c.rect(bx0 - 0.5 * mm, y - TEXT_H, box_w + 1 * mm, size + TEXT_H + 0.5 * mm, stroke=1, fill=0)
        c.setDash()
    rows = -(-len(labels) // per_row)
    return y0 - rows * pitch_y, info


def main():
    ap = argparse.ArgumentParser(description="셀 QR 라벨 A4 PDF")
    ap.add_argument("--sizes", default="10,5", help="라벨 한 변 mm, 쉼표로 (기본 10,5). 예: 15 또는 15,10")
    sizes = [float(v) for v in ap.parse_args().sizes.split(",") if v.strip()]
    tag = "" if sizes == [10, 5] else "_" + "-".join(f"{v:g}mm" for v in sizes)
    out = Path(__file__).with_name(f"cell_qr_A4_{IDS[0]}-{IDS[-1]}{tag}.pdf")
    c = canvas.Canvas(str(out), pagesize=A4)
    c.setTitle(f"Cell QR labels {IDS[0]}-{IDS[-1]}")
    top = A4[1] - MARGIN
    c.setFont("Helvetica", 7)
    c.drawRightString(A4[0] - MARGIN, top - 4 * mm,
                      "Print at 100% (actual size). Label top = + pole. 2 labels per cell (front/back).")
    bottom = top
    mods = []
    pages = 1
    for sz in sizes:
        name = f"{sz / 10:g} x {sz / 10:g} cm"
        for gname, ids in groups():
            if bottom != top:
                bottom -= 4 * mm
            if bottom - height(c, sz, ids) < MARGIN:          # 안 들어가면 다음 장
                c.showPage()
                pages += 1
                bottom = top
            head = f"{gname}  " if gname else ""
            bottom, (ver, mod) = section(c, bottom, sz, f"{head}{name}  ({ids[0]} ~ {ids[-1]}, {len(ids)} cells x{COPIES})", ids)
        mods.append(f"{name}: {mod:.2f} mm")
    c.showPage()
    c.save()
    print(f"{out}")
    print(f"QR 버전 {ver}, 모듈 크기 " + ", ".join(mods))
    print(f"{pages}장, 마지막 장 아래 여백 {bottom / mm:.1f} mm")


if __name__ == "__main__":
    main()
