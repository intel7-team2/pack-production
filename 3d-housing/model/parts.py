"""부품별 3D 모델 생성 → out/parts/
  출력 부품(PLA)  : 01 뚜껑, 02 본체, 03 하단 판           (STEP + 출력 자세 STL)
  구매 부품(참고) : 11 Keystone 5201, 12 Keystone 5223, 13 사라홀 자석 Ø8×3,
                    14 M3×10 접시머리 나사, 15 18650 셀, 16 금도금 패드 Ø5
  전체 조립       : 00_전체조립.step (모든 부품 배치, 스프링 작동 상태)
  부품 목록       : 부품목록.md

구매 부품 형상은 데이터시트 치수로 만든 참고 모델이다 (자세한 출처는 ../docs/README_부품자료.md).
실행: py -3.12 parts.py
"""
import math
from pathlib import Path
import cadquery as cq
import battery_pack as b

OUT = Path(__file__).with_name("out") / "parts"
OUT.mkdir(parents=True, exist_ok=True)

# ───────── 구매 부품 치수 ─────────
# Keystone 5201 / 5223 (카탈로그 p.17)
CT_W, CT_H, CT_T = b.CT_W, b.CT_H, b.CT_T     # 11.2 × 12.0 × 0.51
TAB_W, CT_TOTAL = 3.0, 18.3                   # 탭 폭, 판 위끝 ~ 탭 끝 전체
HOLE1_D, HOLE1_OFF = 1.70, 7.0                # 접점 중심에서 7.0 아래 Ø1.70
HOLE2_D = 1.52                                # 탭 끝 Ø1.52
SPRING_R0, SPRING_R1, SPRING_WIRE = 4.6, 2.6, 0.5   # 스프링 밑/끝 반지름, 선경 (도면 추정)
SPRING_TURNS = 4.5
BTN_D, BTN_H = 6.0, b.BUTTON_H               # 버튼 Ø6.0, 판 뒷면 기준 높이 1.4
# 사라홀 자석
MAG_D, MAG_H, MAG_HOLE, MAG_CS = b.MAG_D, b.MAG_H, 3.0, 6.0   # 접시 윗지름 Ø6 (추정, 90°)
# M3 × 10 접시머리 (ISO 10642 근사: 머리 Ø6.0, 90°)
SCR_D, SCR_HEAD, SCR_L = 3.0, 6.0, 10.0
# 18650
CELL_D, CELL_L, CELL_BTN_D, CELL_BTN_H = b.CELL_D, b.CELL_L, 7.0, 0.8
# 금도금 패드
PAD_D, PAD_T = b.PAD_D, 0.5                   # ★ 두께 가정


# ═════════════════════ 구매 부품 모델 ═════════════════════
def contact_plate():
    """접점 판 + 탭. 판 중심 = 원점, 셀 쪽 면 = z=CT_T, 탭은 +X 방향."""
    tab_len = CT_TOTAL - CT_H                                          # 6.3
    plate = cq.Workplane("XY").box(CT_H, CT_W, CT_T, centered=(True, True, False)).edges("|Z").fillet(0.8)
    tab = cq.Workplane("XY").box(tab_len + 0.5, TAB_W, CT_T, centered=(False, True, False)) \
        .translate((CT_H / 2 - 0.5, 0, 0)).edges("|Z and >X").fillet(1.2)
    p = plate.union(tab)
    p = p.cut(cq.Workplane("XY").center(HOLE1_OFF, 0).circle(HOLE1_D / 2).extrude(CT_T))
    p = p.cut(cq.Workplane("XY").center(CT_H / 2 + tab_len - 1.5, 0).circle(HOLE2_D / 2).extrude(CT_T))
    return p


def coil_spring(length):
    """원뿔 코일 스프링 (판 면 z=0 에서 +Z 로 length)."""
    try:
        taper = math.degrees(math.atan((SPRING_R1 - SPRING_R0) / length))
        helix = cq.Wire.makeHelix(pitch=length / SPRING_TURNS, height=length, radius=SPRING_R0, angle=taper)
        start = helix.startPoint()
        tangent = helix.tangentAt(0)
        prof = cq.Wire.makeCircle(SPRING_WIRE / 2, start, tangent)
        solid = cq.Solid.sweep(prof, [], helix, isFrenet=True)
        if not solid.isValid():
            raise ValueError
        return cq.Workplane("XY").add(solid)
    except Exception:                                                  # 스윕 실패 시 원뿔 껍데기로 대체
        outer = cq.Solid.makeCone(SPRING_R0, SPRING_R1, length)
        inner = cq.Solid.makeCone(SPRING_R0 - SPRING_WIRE, SPRING_R1 - SPRING_WIRE, length)
        return cq.Workplane("XY").add(outer.cut(inner))


def keystone_5201(length=10.5):
    sp = coil_spring(length).translate((0, 0, CT_T))
    return contact_plate().union(sp)


def keystone_5223():
    h = BTN_H - CT_T
    btn = cq.Workplane("XY").circle(BTN_D / 2).extrude(h).faces(">Z").edges().fillet(h * 0.6).translate((0, 0, CT_T))
    return contact_plate().union(btn)


def magnet_8x3():
    """사라홀 자석: 접시면 = +Z (z=MAG_H)."""
    cs_depth = (MAG_CS - MAG_HOLE) / 2
    prof = (cq.Workplane("XZ").moveTo(MAG_HOLE / 2, 0).lineTo(MAG_D / 2, 0).lineTo(MAG_D / 2, MAG_H)
            .lineTo(MAG_CS / 2, MAG_H).lineTo(MAG_HOLE / 2, MAG_H - cs_depth).close())
    return prof.revolve(360, (0, 0, 0), (0, 1, 0))


def screw_m3x10():
    """M3×10 접시머리: 머리 윗면 z=0, 나사부 -Z 방향."""
    hh = (SCR_HEAD - SCR_D) / 2
    head = cq.Workplane("XY").add(cq.Solid.makeCone(SCR_D / 2, SCR_HEAD / 2, hh, cq.Vector(0, 0, -hh)))
    head = head.cut(cq.Workplane("XY").rect(SCR_HEAD, 0.8).extrude(-1.0)) \
               .cut(cq.Workplane("XY").rect(0.8, SCR_HEAD).extrude(-1.0))           # 십자 홈
    shank = cq.Workplane("XY").workplane(offset=-SCR_L).circle(SCR_D / 2 * 0.95).extrude(SCR_L - hh)
    return head.union(shank)


def cell_18650():
    """18650: 바닥(−) z=0, + 버튼 위."""
    body = cq.Workplane("XY").circle(CELL_D / 2).extrude(CELL_L - CELL_BTN_H).edges().chamfer(0.5)
    btn = cq.Workplane("XY").workplane(offset=CELL_L - CELL_BTN_H).circle(CELL_BTN_D / 2).extrude(CELL_BTN_H)
    return body.union(btn)


def gold_pad():
    return cq.Workplane("XY").circle(PAD_D / 2).extrude(PAD_T)


# ═════════════════════ 배치 ═════════════════════
def loc(x=0, y=0, z=0, rx=0, rz=0):
    """이동 · Z 회전 · X 회전 (점에는 X 회전 → Z 회전 → 이동 순서로 적용)."""
    l = cq.Location(cq.Vector(x, y, z))
    if rz:
        l = l * cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), rz)
    if rx:
        l = l * cq.Location(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), rx)
    return l


# 탭 방향: 바람개비 배치로 탭끼리 겹치지 않게 (A→B, B→C, C→D, D→A 쪽 통로)
TAB_DIR = {"A": 0, "B": -90, "C": 180, "D": 90}


def build():
    C = {
        "pla_plate": cq.Color(0.44, 0.48, 0.52), "pla_body": cq.Color(0.86, 0.83, 0.78, 0.55),
        "pla_lid": cq.Color(0.72, 0.78, 0.84, 0.55), "nickel": cq.Color(0.78, 0.78, 0.76),
        "gold": cq.Color(0.85, 0.68, 0.2), "steel": cq.Color(0.35, 0.36, 0.38),
        "cell+": cq.Color(0.82, 0.27, 0.23), "cell-": cq.Color(0.18, 0.4, 0.79),
    }
    plate, body, lid = b.make_plate(), b.make_body(), b.make_lid()
    p5201_free, p5201_work, p5223 = keystone_5201(10.5), keystone_5201(b.SPRING_WORK), keystone_5223()
    mag, scr, cell, pad = magnet_8x3(), screw_m3x10(), cell_18650(), gold_pad()

    files = [
        ("01_뚜껑_lid", lid, lid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, b.LID_H))),
        ("02_본체_body", body, body),
        ("03_하단판_plate", plate, plate),
        ("11_Keystone_5201_스프링", p5201_free, None),
        ("11b_Keystone_5201_작동상태", p5201_work, None),
        ("12_Keystone_5223_버튼", p5223, None),
        ("13_사라홀자석_8x3", mag, None),
        ("14_M3x10_접시머리나사", scr, None),
        ("15_18650_셀", cell, None),
        ("16_금도금패드_5", pad, None),
    ]
    for name, shape, stl in files:
        cq.exporters.export(shape, str(OUT / f"{name}.step"))
        printed = stl is not None                                   # 출력 부품은 정밀, 구매 부품은 가볍게
        cq.exporters.export(stl if printed else shape, str(OUT / f"{name}.stl"),
                            tolerance=0.02 if printed else 0.05, angularTolerance=0.1 if printed else 0.4)

    # ── 전체 조립
    zb, zl = b.PLATE_T, b.PLATE_T + b.BODY_H
    asm = cq.Assembly(name=f"battery_cartridge_4s_{b.VERSION}")
    asm.add(plate, name="03_plate", color=C["pla_plate"])
    asm.add(body, name="02_body", loc=loc(z=zb), color=C["pla_body"])
    asm.add(lid, name="01_lid", loc=loc(z=zl), color=C["pla_lid"])
    for s, (x, y) in b.SLOTS.items():
        plus_up = b.UP_PLUS[s]
        spring_bottom = plus_up                               # 셀 − 끝에 스프링
        z_cell = b.FACE_BOT + (b.SPRING_WORK if spring_bottom else b.BUTTON_H - b.CT_T)
        # 셀: + 위면 그대로, − 위면 뒤집기
        if plus_up:
            asm.add(cell, name=f"15_cell_{s}", loc=loc(x, y, z_cell), color=C["cell+"])
        else:
            asm.add(cell, name=f"15_cell_{s}", loc=loc(x, y, z_cell + b.CELL_L, rx=180), color=C["cell-"])
        rz = TAB_DIR[s]
        bot = p5201_work if spring_bottom else p5223
        top = p5223 if spring_bottom else p5201_work
        asm.add(bot, name=f"{'11' if spring_bottom else '12'}_bottom_{s}",
                loc=loc(x, y, b.PLATE_T - b.SQ_DEPTH, rz=rz), color=C["nickel"])
        asm.add(top, name=f"{'12' if spring_bottom else '11'}_top_{s}",
                loc=loc(x, y, zl + b.LID_CAP + b.SQ_DEPTH, rx=180, rz=rz), color=C["nickel"])
    for k, (x, y) in b.POCKETS.items():
        asm.add(pad, name=f"16_pad_{k}", loc=loc(x, y, zl + b.LID_H - b.POCKET_DEPTH), color=C["gold"])
    for i, (x, y) in enumerate(b.CORNERS):
        # 본체 윗면 자석 (접시면 위) + 나사
        zm = zl - (b.MAG_H + 0.1)
        asm.add(mag, name=f"13_mag_body_{i}", loc=loc(x, y, zm), color=C["nickel"])
        asm.add(scr, name=f"14_screw_body_{i}", loc=loc(x, y, zm + MAG_H), color=C["steel"])
        # 뚜껑 밑면 자석 (접시면 아래) + 나사
        zm2 = zl + (b.MAG_H + 0.1)
        asm.add(mag, name=f"13_mag_lid_{i}", loc=loc(x, y, zm2, rx=180), color=C["nickel"])
        asm.add(scr, name=f"14_screw_lid_{i}", loc=loc(x, y, zm2 - MAG_H, rx=180), color=C["steel"])
        # 하단 판 ↔ 본체 나사 (밑에서)
        asm.add(scr, name=f"14_screw_plate_{i}", loc=loc(x, y, 0, rx=180), color=C["steel"])
    asm.export(str(OUT / "00_전체조립.step"))
    return asm


BOM = f"""# 부품 목록 — 배터리 카트리지 4S 하우징 {b.VERSION}

| 번호 | 파일 | 부품 | 수량/팩 | 구분 | 비고 |
|---|---|---|---|---|---|
| 01 | 01_뚜껑_lid | 뚜껑 54×54×{b.LID_H} | 1 | PLA 출력 | STL은 뒤집은 출력 자세 |
| 02 | 02_본체_body | 2×2 하우징 54×54×{b.BODY_H:.2f} | 1 | PLA 출력 | |
| 03 | 03_하단판_plate | 하단 판 54×54×{b.PLATE_T} | 1 | PLA 출력 | |
| 11 | 11_Keystone_5201_스프링 | Keystone 5201 − 코일 스프링 (자유 10.5) | 4 | 구매 | 11b: 작동 상태 {b.SPRING_WORK} |
| 12 | 12_Keystone_5223_버튼 | Keystone 5223 + 버튼 | 4 | 구매 | |
| 13 | 13_사라홀자석_8x3 | 네오디뮴 사라홀 자석 Ø8×3, 구멍 Ø3 | 8 | 구매 | 본체 4 + 뚜껑 4, 극성 확인 |
| 14 | 14_M3x10_접시머리나사 | M3×10 접시머리 나사 | 12 | 구매 | 자석 8 + 하단 판 4 |
| 15 | 15_18650_셀 | 18650 최대 Ø{CELL_D}×{CELL_L} (공칭 Ø{b.CELL_D_NOM}) | 4 | 구매 | A·C + 위 / B·D − 위, 셀 구멍 Ø{b.HOLE_D:.1f} |
| 16 | 16_금도금패드_5 | 금도금 패드 Ø5 ×{PAD_T} | 2 | 구매 | 뚜껑 포켓 A+ / D− (두께 가정) |
| 00 | 00_전체조립 | 모든 부품 조립 (스프링 {b.SPRING_WORK} 눌림 상태) | — | — | STEP, 색 구분 |

- 형상 출처: Keystone 카탈로그 p.17, 자석 판매처 사양 (`../../../docs/README_부품자료.md`)
- 구매 부품 모델은 배치·간섭 확인용 참고 형상 (스프링 선경 {SPRING_WIRE}, 감김 {SPRING_TURNS}, 패드 두께는 가정)
- 접점 탭 방향: A→B, B→C, C→D, D→A 쪽 통로 (바람개비 배치, 탭끼리 겹치지 않음)
"""

if __name__ == "__main__":
    build()
    (OUT / "부품목록.md").write_text(BOM, encoding="utf-8")
    for f in sorted(OUT.iterdir()):
        print(f"{f.name:34s} {f.stat().st_size / 1024:8.1f} KB")
