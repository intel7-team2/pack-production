"""5시안 정면도 (바깥에서 · 팩 쪽에서) → ../그리퍼손가락_5시안_정면도_1212.png"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import grip_v4 as g
from ortho_render import render

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "그리퍼손가락_5시안_정면도_1212.png"
F = lambda s, b=False: ImageFont.truetype("C:/Windows/Fonts/malgunbd.ttf" if b else "C:/Windows/Fonts/malgun.ttf", s)
NAVY = (31, 45, 90)
ORG, WHT, PADC, HW, BUSH = (242, 154, 58), (244, 244, 240), (50, 50, 54), (150, 154, 164), (90, 140, 215)


def items(d, plate=True, pads=True):
    out = [(d["finger"].val(), ORG)]
    out += [(p.val(), PADC) for p in d["pads"]] if pads else []
    out += [(hw.val(), BUSH if kind == "bush" else HW) for kind, hw in d["hw"]]
    if plate:
        out.append((g.plate_real().val(), WHT))
    return out


def main():
    vs = [fn() for fn in g.VARIANTS]
    k = 7.0
    zlo, zhi = g.PB - 23, g.PB + 30
    box_o = (-26, zlo, 26, zhi)          # 'xm' 화면 x = −y
    box_i = (-26, zlo, 26, zhi)
    cw, chh = int(52 * k), int((zhi - zlo) * k)
    W = 30 + len(vs) * (cw + 24)
    H = 150 + 2 * (chh + 70) + 40
    sheet = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(sheet)
    dr.text((24, 16), "손가락 5시안 정면도", font=F(34, True), fill=NAVY)
    dr.text((24, 64), "위: 바깥에서 본 모습(흰 판 · 나사 머리 쪽, 왼쪽 손가락)   아래: 팩 쪽에서 본 모습(잡는 면, 고무 패드를 뗀 상태)", font=F(19), fill=(70, 74, 86))
    dr.text((24, 92), "주황 = 손가락 · 흰색 = 그리퍼 흰 판(폭 38.4, 구멍 높이 그림값 8.5) · 회색 = 나사 · 볼트 · 너트 · 파랑 = C 부싱 · 검정 = 고무 패드", font=F(17), fill=(90, 94, 106))
    for i, d in enumerate(vs):
        x = 24 + i * (cw + 24)
        y1 = 140
        dr.text((x, y1), d["name"].split(" — ")[0], font=F(22, True), fill=NAVY)
        im = render(items(d), "xm", box_o, k)
        sheet.paste(im, (x, y1 + 36))
        dr.rectangle([x, y1 + 36, x + im.width, y1 + 36 + im.height], outline=(210, 214, 222))
        y2 = y1 + 36 + chh + 40
        im2 = render(items(d, pads=False), "xp", box_i, k)
        sheet.paste(im2, (x, y2))
        dr.rectangle([x, y2, x + im2.width, y2 + im2.height], outline=(210, 214, 222))
        # 판 아래 끝 표시
        for yy, bx in ((y1 + 36, box_o), (y2, box_i)):
            py = yy + (bx[3] - g.PB) * k
            dr.line([x - 6, py, x + 4, py], fill=(200, 60, 60), width=2)
        dr.text((x, y2 + chh + 6), d["kit"], font=F(15), fill=(60, 64, 76))
    dr.text((24, H - 34), "빨간 짧은 선 = 흰 판 아래 끝 높이.  바깥 그림에서 판 너머로 보이는 주황은 바깥 벽(판 바깥면을 받치는 벽)입니다.", font=F(16), fill=(120, 60, 60))
    sheet.save(OUT)
    print(OUT, sheet.size)


if __name__ == "__main__":
    main()
