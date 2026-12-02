"""현재 모델의 기준 치수표 (도면·문서 대조용) → 화면 출력 + out/치수표.md
값은 battery_pack.py 변수와, 실제 형상을 잘라서 잰 값을 함께 적는다.
"""
import math
from pathlib import Path
import cadquery as cq
import battery_pack as b


def hole_d(solid, z, x, y):
    s = cq.Workplane("XY").workplane(offset=z).rect(400, 400).extrude(0.01)
    for f in solid.intersect(s).faces("<Z").vals():
        for w in f.innerWires():
            bb = w.BoundingBox()
            if abs((bb.xmin + bb.xmax) / 2 - x) < 0.5 and abs((bb.ymin + bb.ymax) / 2 - y) < 0.5:
                return bb.xlen
    return float("nan")


plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
xa, ya = b.SLOTS["A"]
mx = b.MAG_POS
rm = (b.MAG_D + b.MAG_CLR) / 2
rows = [
    ("버전", b.VERSION, ""),
    ("외곽", f"{b.OUTER} × {b.OUTER}", ""),
    ("전체 높이", f"{b.PLATE_T + b.BODY_H + b.LID_H:.2f}", f"실측 {b.PLATE_T + body.val().BoundingBox().zlen + lid.val().BoundingBox().zlen:.2f}"),
    ("하단 판 / 본체 / 뚜껑 두께", f"{b.PLATE_T} / {b.BODY_H:.2f} / {b.LID_H}", ""),
    ("셀 간격 (피치)", f"{b.PITCH}", ""),
    ("셀 구멍", f"Ø{b.HOLE_D:.1f}", f"본체 중간 실측 Ø{hole_d(body, b.BODY_H / 2, xa, ya):.2f}, 뚜껑 실측 Ø{hole_d(lid, 5, xa, ya):.2f}"),
    ("셀 구멍 입구 모따기", f"C{b.HOLE_CHAMFER} (바깥 Ø{b.HOLE_D + 2 * b.HOLE_CHAMFER:.1f})", "본체 윗면, 뚜껑 밑면"),
    ("셀 사이 벽", f"{b.PITCH - b.HOLE_D:.2f}", ""),
    ("셀 (18650)", f"최대 Ø{b.CELL_D} (공칭 {b.CELL_D_NOM}) × {b.CELL_L}", ""),
    ("셀 칸 (접점 면 사이)", f"{b.CELL_SPAN:.2f}", f"= 셀 {b.CELL_L} + 버튼 {b.BUTTON_H - b.CT_T:.2f} + 스프링 {b.SPRING_WORK}"),
    ("스프링 5201", f"자유 {b.SPRING_FREE} → 작동 {b.SPRING_WORK}", f"{b.SPRING_FREE - b.SPRING_WORK:.1f} 눌림, {100 * (b.SPRING_FREE - b.SPRING_WORK) / b.SPRING_FREE:.0f}%"),
    ("접점 사각 홈", f"□{b.SQ} 깊이 {b.SQ_DEPTH}", f"접점 판 {b.CT_W}×{b.CT_H}×{b.CT_T}"),
    ("통로", f"폭 {b.CH_W} 깊이 {b.CH_DEPTH}", f"탭 폭 {b.TAB_W}"),
    ("뚜껑 셀 캡 깊이", f"{b.LID_CAP:.1f}", ""),
    ("뚜껑 포켓", f"Ø{b.POCKET_D} 깊이 {b.POCKET_DEPTH}, C{b.POCKET_CHAMFER} (입구 Ø{b.POCKET_D + 2 * b.POCKET_CHAMFER:.1f})", f"포켓 바닥 두께 {b.LID_FLOOR:.1f}"),
    ("자석 자리", f"4-Ø{b.MAG_D + b.MAG_CLR:.1f} 깊이 {b.MAG_H + 0.1:.1f}", f"자석 Ø{b.MAG_D:.0f}×{b.MAG_H:.0f}, 중심 ±{mx} (간격 {2 * mx:.1f})"),
    ("자석 둘레 벽", f"외곽 쪽 {b.OUTER / 2 - mx - rm:.2f}, 셀 구멍 쪽 {math.hypot(mx - b.h, mx - b.h) - b.HOLE_D / 2 - rm:.2f}", ""),
    ("M3 밑구멍", f"Ø{b.SCREW_PILOT} 깊이 {b.SCREW_DEPTH}", ""),
    ("하단 판 나사 구멍", f"4-Ø{b.SCREW_CLEAR} 관통, 접시 Ø{b.SCREW_HEAD}×90°", ""),
]
w = max(len(r[0]) for r in rows)
lines = ["| 항목 | 값 (mm) | 비고 |", "|---|---|---|"] + [f"| {a} | {v} | {n} |" for a, v, n in rows]
for a, v, n in rows:
    print(f"{a:<{w}}  {v:<40} {n}")
out = Path(__file__).with_name("out") / "치수표.md"
out.write_text(f"# 기준 치수표 ({b.VERSION}) — battery_pack.py 에서 자동 생성\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
print(out)
