"""
배터리 카트리지 3단 하우징 — CadQuery 모델 (v5, 외곽 54 × 54, 전체 높이 81.41)
  ③ 하단 판 (plate)  4 mm     : 윗면에 접점 패턴 (□12.4 홈 4 + 폭 3.4 통로 고리), M3 접시머리 ×4 로 본체 고정
  ② 2×2 하우징 (body) 52.41 mm : 셀 관통 구멍 4-Ø19.0 (입구 C0.5), 윗면 4코너 사라홀 자석 Ø8×3
  ① 뚜껑 (lid)       25 mm     : 셀 윗부분 캡 깊이 18.7, 천장에 같은 접점 패턴, A+ / D− 함몰 포켓, 밑면 자석
  (위 숫자는 설명용 — 실제 값은 아래 변수에서 계산됨. 최신 표는 dims_report.py → out/치수표.md)

접점 패턴 (위에서 본 모습, 사용자 스케치 기준: 스케치 12 / 3 → 출력 여유를 더해 12.4 / 3.4)
    ┌──┐───┌──┐        □ = 12.4 mm 사각 홈 (접점 판 11.2 × 12.0 × 0.51)
    │A │   │B │        ─ │ = 3.4 mm 통로 (접점 납땜 탭 폭 3.0, 점퍼선)
    └──┘   └──┘        → A–B, B–C, C–D, D–A 네 통로가 고리 모양
     │       │            어느 통로에 선을 넣을지는 배선에 따라 고른다
    ┌──┐   ┌──┐            (하단 판: A–B, D–C 점퍼 / 뚜껑: B–C 점퍼)
    │D │───│C │
    └──┘   └──┘

접점 (Keystone, 17~19 mm 셀용)
  5201  − 코일 스프링 : 판 11.2 × 12.0 × 0.51, 스프링 자유 길이 10.5, 탭 폭 3.0, 전체 18.3
  5223  + 버튼        : 판 11.2 × 12.0 × 0.51, 버튼 Ø6.0 × 1.4,   탭 폭 3.0, 전체 18.3
  스프링은 셀 − 끝, 버튼은 셀 + 끝 →
    A·C (+ 위): 뚜껑 5223 / 하단 판 5201      B·D (− 위): 뚜껑 5201 / 하단 판 5223

치수 출처: [시뮬] 3D 시뮬레이션, [보고서] 11/24 보고서, [KS] Keystone 카탈로그 p.17,
          [스케치] 사용자 그림, ★ 가안(실물 확인)
프린터: 신도리코 3DWOX DP200, PLA, 노즐 0.4
실행:  py -3.12 battery_pack.py   →  out/ 에 STL(출력 자세) · STEP 생성
"""
from pathlib import Path
import cadquery as cq

VERSION = "v5"         # v5: 셀 구멍을 18650 최대 지름 기준 Ø19.0 + 입구 모따기 C0.5 로 수정

# ───────── 셀 (18650) ─────────
# 제조사 데이터시트 최대 지름: Molicel M35A·P30B 18.6 / Samsung 35E 18.55 / Panasonic PF 18.5 /
#                             Samsung 30Q 18.4 / LG B4 18.29±0.11  → 공칭 약 18.3
CELL_D = 18.6          # 셀 최대 지름 (가장 굵은 셀 기준)
CELL_D_NOM = 18.3      # 셀 공칭 지름 (참고)
CELL_L = 65.2          # ★ + 버튼 포함 길이 (Molicel 최대 65.2, Samsung 35E 65.25 → 보유 셀 실측)
FIT_CLR = 0.2          # 최대 지름 셀도 걸리지 않고 들어가는 끼움 여유 (지름 +)
PRINT_COMP = 0.2       # ★ FDM(PLA) 구멍이 작게 나오는 만큼 보정 (지름 +)
CELL_CLR = FIT_CLR + PRINT_COMP
HOLE_D = CELL_D + CELL_CLR          # 셀 구멍 Ø19.0 (공칭 셀과 틈 0.7 → 한쪽 0.35)
HOLE_CHAMFER = 0.5     # 셀 구멍 입구 모따기 C0.5 (본체 윗면·뚜껑 밑면, 셀이 걸리지 않게)

# ───────── 배치 · 외곽 [시뮬] ─────────
PITCH = 21.0           # 셀 중심 간격
OUTER = 54.0           # 외곽 한 변
EDGE_R = 1.0           # ★ 세로 모서리 R (키 아님)

# ───────── Keystone 접점 [KS] ─────────
CT_W, CT_H, CT_T = 11.2, 12.0, 0.51   # 접점 판 폭 · 높이 · 두께
SPRING_FREE = 10.5                     # 5201 스프링 자유 길이
SPRING_WORK = 6.0      # ★ 셀을 넣었을 때 스프링 길이: 자유 10.5 → 6.0 (4.5 mm, 약 43% 눌림)
                       #   밀착(완전 압축) 높이 추정 ≈ 3 mm → 셀이 길면 3 mm 더, 짧으면 4.5 mm 까지 받아줌
BUTTON_H = 1.4                         # 5223 버튼 높이 (판 뒷면 기준, 판 두께 포함)
TAB_W = 3.0                            # 납땜 탭 폭

# ───────── 접점 패턴 [스케치] ─────────
SQ = 12.4              # 사각 홈 한 변: 접점 판 11.2 × 12.0 + PLA 여유 0.4 (스케치 12)
SQ_DEPTH = 1.0         # ★ 사각 홈 깊이 (판 0.51 + 여유)
CH_W = 3.4             # 통로 폭: 탭 3.0 + 여유 0.4 (스케치 3)
CH_DEPTH = 1.5         # ★ 통로 깊이 (탭 + 점퍼선)

# ───────── 높이 ─────────
PLATE_T = 4.0          # [시뮬] 하단 판
LID_H = 25.0           # [시뮬] 뚜껑
LID_FLOOR_MIN = 1.8    # ★ 포켓 바닥 ↔ 통로 천장 최소 두께 (통로가 A·D 포켓 바로 아래를 지나감)

# ───────── 함몰 포켓 [보고서] ─────────
PAD_D = 5.0
POCKET_D = PAD_D + 0.6
POCKET_DEPTH = 3.0     # h_p
POCKET_CHAMFER = 1.2   # C1.2 × 45°
WIRE_HOLE_D = 2.0      # ★ 포켓 바닥 → 접점 홈 배선 구멍
WIRE_HOLE_OFF = 1.6    # 배선 구멍 위치: 패드(포켓) 중심에서 옆으로
LID_CAP = LID_H - POCKET_DEPTH - LID_FLOOR_MIN - CH_DEPTH   # 뚜껑이 셀 윗부분을 덮는 깊이 (18.7)

# ───────── 자석 (4코너): 네오디뮴 사라홀(접시홀) Ø8 × 3 ─────────
MAG_D = 8.0            # 외경 (공차 ±0.05)
MAG_H = 3.0            # 두께 (두께 방향 자화)
MAG_HOLE = 3.0         # 관통 구멍 (판매처 3~3.5)
MAG_CLR = 0.2          # PLA 압입 공차 (지름 +) → 홈 Ø8.2
MAG_POS = 21.3         # 코너 자석 중심 (±). 시뮬 23 은 Ø8 이 외곽을 뚫어 안쪽으로 옮김
                       #   → 자석 둘레 벽: 외곽 쪽 1.60 mm, 셀 구멍(Ø19.0) 쪽 1.67 mm
SCREW_PILOT = 2.5      # M3 접시머리 나사 PLA 밑구멍 (셀프 태핑)
SCREW_DEPTH = 8.0      # 밑구멍 깊이 (M3×10 나사: 자석 3 + 수지 7)
SCREW_CLEAR = 3.4      # 판 관통 구멍 (하단 판 ↔ 본체 고정 나사)
SCREW_HEAD = 6.4       # M3 접시머리 자리 지름 (90°)

# ───────── 파생 ─────────
h = PITCH / 2
SLOTS = {"A": (-h, h), "B": (h, h), "C": (h, -h), "D": (-h, -h)}   # 위에서 본 A B / D C
UP_PLUS = {"A": True, "B": False, "C": True, "D": False}           # + 가 위인 셀
POCKETS = {"A+": SLOTS["A"], "D-": SLOTS["D"]}
RING = [("A", "B"), ("B", "C"), ("C", "D"), ("D", "A")]

FACE_BOT = PLATE_T - SQ_DEPTH + CT_T                 # 하단 접점 면 높이
CELL_SPAN = CELL_L + BUTTON_H - CT_T + SPRING_WORK   # 위·아래 접점 면 사이 (버튼 1 + 스프링 1)
FACE_TOP = FACE_BOT + CELL_SPAN                      # 상단 접점 면 높이
CEIL = FACE_TOP + CT_T - SQ_DEPTH                    # 뚜껑 셀 홈 천장 (접점 판 뒷면이 사각 홈 바닥에 닿음)
BODY_H = CEIL - LID_CAP - PLATE_T                    # 뚜껑 캡 깊이를 유지하도록 본체 높이 결정
LID_FLOOR = LID_H - LID_CAP - CH_DEPTH - POCKET_DEPTH  # 포켓 바닥 ↔ 통로 천장 두께
WALL = PITCH - HOLE_D


def block(sx, sy, sz, x=0, y=0, z0=0):
    return cq.Workplane("XY").box(sx, sy, sz, centered=(True, True, False)).translate((x, y, z0))


def cyl(d, hgt, x=0, y=0, z0=0):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(hgt)


def outer_block(hgt):
    return block(OUTER, OUTER, hgt).edges("|Z").fillet(EDGE_R)


CORNERS = [(sx * MAG_POS, sy * MAG_POS) for sx in (-1, 1) for sy in (-1, 1)]


def corners(fn):
    r = None
    for x, y in CORNERS:
        c = fn(x, y)
        r = c if r is None else r.union(c)
    return r


def magnet_seat(face_z, direction):
    """face_z 면에 Ø8.2 × 3.1 자석 홈 + 그 안쪽으로 M3 밑구멍. direction -1: 아래로, +1: 위로."""
    d = MAG_H + 0.1
    def one(x, y):
        if direction < 0:
            return cyl(MAG_D + MAG_CLR, d + 0.1, x, y, face_z - d) \
                .union(cyl(SCREW_PILOT, SCREW_DEPTH, x, y, face_z - d - SCREW_DEPTH + 0.1))
        return cyl(MAG_D + MAG_CLR, d + 0.1, x, y, face_z - 0.1) \
            .union(cyl(SCREW_PILOT, SCREW_DEPTH, x, y, face_z + d - 0.1))
    return corners(one)


def plate_screws():
    """하단 판: 밑면에서 M3 접시머리 나사가 들어가는 관통 구멍 + 90° 접시 자리."""
    def one(x, y):
        cone = cq.Solid.makeCone(SCREW_HEAD / 2, SCREW_CLEAR / 2, (SCREW_HEAD - SCREW_CLEAR) / 2,
                                 cq.Vector(x, y, 0), cq.Vector(0, 0, 1))
        return cyl(SCREW_CLEAR, PLATE_T + 1, x, y, -0.5).union(cq.Workplane("XY").add(cone)) \
            .union(cyl(SCREW_HEAD, 0.2, x, y, -0.1))
    return corners(one)


def contact_pattern(face_z, direction):
    """스케치 패턴. face_z 면에서 direction(-1: 아래로 파기, +1: 위로 파기)."""
    def span(depth):
        return (face_z - depth, depth) if direction < 0 else (face_z - 0.01, depth + 0.01)

    z0, d = span(SQ_DEPTH)
    pat = None
    for x, y in SLOTS.values():
        s = block(SQ, SQ, d + 0.01, x, y, z0 - (0.01 if direction < 0 else 0))
        pat = s if pat is None else pat.union(s)
    z0, d = span(CH_DEPTH)
    for a, b in RING:
        (xa, ya), (xb, yb) = SLOTS[a], SLOTS[b]
        sx, sy = (abs(xb - xa), CH_W) if ya == yb else (CH_W, abs(yb - ya))
        pat = pat.union(block(sx, sy, d + 0.01, (xa + xb) / 2, (ya + yb) / 2,
                              z0 - (0.01 if direction < 0 else 0)))
    return pat


# ───────── ③ 하단 판 ─────────
def make_plate():
    p = outer_block(PLATE_T)
    p = p.cut(contact_pattern(PLATE_T, -1))                        # 접점 패턴 (스케치)
    p = p.cut(plate_screws())                                      # 본체 고정: M3 접시머리 ×4 (밑에서)
    return p


def mouth_chamfer(x, y, face_z, direction):
    """셀 구멍 입구 45° 모따기. direction -1: face_z 면에서 아래로 좁아짐, +1: 위로 좁아짐."""
    c = HOLE_CHAMFER + 0.2
    r0, r1 = HOLE_D / 2 + HOLE_CHAMFER, HOLE_D / 2 - 0.2
    base = cq.Vector(x, y, face_z + (0.2 if direction < 0 else -0.2))
    cone = cq.Solid.makeCone(r0 + 0.2, r1, c + 0.2, base, cq.Vector(0, 0, direction))
    return cq.Workplane("XY").add(cone)


# ───────── ② 2×2 하우징 ─────────
def make_body():
    b = outer_block(BODY_H)
    for x, y in SLOTS.values():
        b = b.cut(cyl(HOLE_D, BODY_H + 2, x, y, -1))               # 셀 관통
        b = b.cut(mouth_chamfer(x, y, BODY_H, -1))                 # 윗면 입구 모따기 (셀 넣는 쪽)
    b = b.cut(magnet_seat(BODY_H, -1))                             # 윗면: 사라홀 자석 Ø8×3 + M3 밑구멍
    b = b.cut(corners(lambda x, y: cyl(SCREW_PILOT, SCREW_DEPTH, x, y, -0.1)))  # 아랫면: 하단 판 나사 밑구멍
    return b


# ───────── ① 뚜껑 ─────────
def make_lid():
    l = outer_block(LID_H)
    for x, y in SLOTS.values():
        l = l.cut(cyl(HOLE_D, LID_CAP + 1, x, y, -1))              # 셀 윗부분 캡
        l = l.cut(mouth_chamfer(x, y, 0, +1))                      # 밑면 입구 모따기 (셀 머리가 들어오는 쪽)
    l = l.cut(contact_pattern(LID_CAP, +1))                        # 천장 접점 패턴 (스케치)
    for x, y in POCKETS.values():
        l = l.cut(cyl(POCKET_D, POCKET_DEPTH + 1, x, y, LID_H - POCKET_DEPTH))   # 함몰 포켓
        cone = cq.Solid.makeCone(POCKET_D / 2, POCKET_D / 2 + POCKET_CHAMFER + 0.3,
                                 POCKET_CHAMFER + 0.3,
                                 cq.Vector(x, y, LID_H - POCKET_CHAMFER), cq.Vector(0, 0, 1))
        l = l.cut(cq.Workplane("XY").add(cone))                    # 입구 챔퍼
        l = l.cut(cyl(WIRE_HOLE_D, LID_H, x + WIRE_HOLE_OFF, y, LID_CAP - 1))  # 패드 → 접점 홈 배선 구멍
    l = l.cut(magnet_seat(0, +1))                                  # 밑면: 사라홀 자석 Ø8×3 + M3 밑구멍
    return l


# ───────── 조립 확인용 부품 ─────────
def make_cell():
    return cyl(CELL_D, CELL_L)


def make_contact(spring, face_up):
    """접점 판 + 스프링/버튼. face_up=True 면 셀 쪽이 +Z."""
    s = 1 if face_up else -1
    plate = block(CT_W, CT_H, CT_T, 0, 0, 0 if face_up else -CT_T)
    if spring:
        tip = cq.Solid.makeCone(4.5, 2.5, SPRING_WORK, cq.Vector(0, 0, 0), cq.Vector(0, 0, s))
    else:
        tip = cq.Solid.makeCylinder(3.0, BUTTON_H - CT_T, cq.Vector(0, 0, 0), cq.Vector(0, 0, s))
    return plate.union(cq.Workplane("XY").add(tip).translate((0, 0, s * CT_T)))


if __name__ == "__main__":
    out = Path(__file__).with_name("out")
    out.mkdir(exist_ok=True)
    plate, body, lid = make_plate(), make_body(), make_lid()

    lid_print = lid.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, LID_H))
    for name, part in (("1_lid", lid_print), ("2_body", body), ("3_plate", plate)):
        cq.exporters.export(part, str(out / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
    for name, part in (("1_lid", lid), ("2_body", body), ("3_plate", plate)):
        cq.exporters.export(part, str(out / f"{name}.step"))

    z_lid = PLATE_T + BODY_H
    asm = cq.Assembly(name="battery_cartridge_4s")
    asm.add(plate, name="plate", color=cq.Color(0.44, 0.48, 0.52))
    asm.add(body, name="body", loc=cq.Location((0, 0, PLATE_T)), color=cq.Color(0.85, 0.82, 0.77, 0.5))
    asm.add(lid, name="lid", loc=cq.Location((0, 0, z_lid)), color=cq.Color(0.76, 0.8, 0.84, 0.5))
    gold = cq.Color(0.85, 0.75, 0.35)
    for s, (x, y) in SLOTS.items():
        plus_up = UP_PLUS[s]
        bottom_is_spring = plus_up                         # 아래가 − 이면 스프링
        z_cell = FACE_BOT + (SPRING_WORK if bottom_is_spring else BUTTON_H - CT_T)
        col = cq.Color(0.82, 0.27, 0.23) if plus_up else cq.Color(0.18, 0.4, 0.79)
        asm.add(make_cell(), name=f"cell_{s}", loc=cq.Location((x, y, z_cell)), color=col)
        asm.add(make_contact(bottom_is_spring, True), name=f"ct_bot_{s}",
                loc=cq.Location((x, y, FACE_BOT - CT_T)), color=gold)
        asm.add(make_contact(not bottom_is_spring, False), name=f"ct_top_{s}",
                loc=cq.Location((x, y, FACE_TOP + CT_T)), color=gold)
    asm.export(str(out / "assembly.step"))

    print(f"셀 구멍 Ø{HOLE_D:.1f}, 셀 사이 벽 {WALL:.1f} mm")
    print(f"접점 면 아래 z={FACE_BOT:.2f}, 위 z={FACE_TOP:.2f}, 셀 칸 길이 {CELL_SPAN:.2f} mm")
    print(f"본체 높이 {BODY_H:.2f} mm, 뚜껑 {LID_H}, 포켓 바닥 두께 {LID_FLOOR:.2f}")
    print(f"전체 높이 {PLATE_T + BODY_H + LID_H:.2f} mm, 외곽 {OUTER}×{OUTER}")
