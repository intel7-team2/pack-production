"""받침틀 v8 + 스토퍼 막는 블록 (2026-12-16) — 목업용 형상. 출력 파일은 확정 뒤.

사용자 12-16 (버니어 사진 15장): "네가 설계한 지그 곡률이 조금 안 맞아, 모서리가 튀어나오고"
  실측: 알루미늄 판 100.0 × 100.0 (두 방향), 모서리 R 약 14.5 ~ 15 (세 모서리), 판 + 지그 약 16.7.
  v7은 판을 98 · R8(사진 눈대중)로 잡아서 모서리가 대각 약 1 밖으로 나오고, 옆은 1.3 안쪽에서 끝남.
  → v8: 바깥 = 판 가장자리에서 0.3 안쪽 (v7과 같은 원칙), 모서리 R15 − 0.3 = R14.7 (중심 ±35).
     판 실제 R이 14.5여도 0.3 ~ 0.5 안쪽에 들어옴.
  그대로: 팩 자리 (틈 한쪽 0.5, 12-15), 높이 8, 벽 6, 귀 안쪽 끝 31, 이음 R4, 둥근 깔때기, M4 구멍 ±39.5 · 윗면 너트 자리.

스토퍼 (SMC CDUJB12-10D, 행정 10): 사용자 측정 — 벨트에서 최대 높이 약 31, 봉 위 약 26.
  봉 Ø6이면 봉은 벨트 위 약 20 ~ 26 → 지그 윗면(16.7)보다 3.3 위를 지나가 팔레트가 안 멈춤.
  사용자 "한 모서리만 올리면 될 것 같아" → 막는 블록 (B: 따로 출력, 지금 모서리 나사를 M4 × 30 접시머리로 바꿔 관통).
  블록 높이 12 → 윗면 벨트 위 약 28.7 = 봉 윗면 + 약 2.7.
  닿는 면은 진행 방향에 직각으로 평평하게 (둥근 판 모서리에 닿으면 봉이 옆으로 밀림) → 바깥 모서리만 각짐.
  12-16 봉 사진: 실린더 앞면 → 봉 끝 나왔을 때 약 14.5 (버니어 14.55, 턱이 살짝 떠 있어 13.5 ~ 14.5), 들어가면 약 4.5.
  사진 8 확대: 팔레트 옆 가장자리 ↔ 실린더 앞면 약 2 ~ 3 (어림 2.5) → 들어간 봉도 판 안쪽 약 2 남음.
  → 블록을 판 끝까지 채우면 봉이 들어가도 걸림. 스토퍼 쪽 옆면을 판 끝에서 5.7 안쪽(x = 44.3)에서 끝냄.
  12-16 사용자: 둥근머리 볼트는 임시 → 원래 방식(판 밑 접시머리 + 블록 위 너트) 유지. 너트 자리 ↔ 옆면 벽 1.0 (0.7은 출력 불안).
  12-16 사용자 "조금 얇아서 불안, 조금만 두껍게" → 바깥 0.5 (판 끝 5.2 안쪽, 너트 옆 벽 1.5) + 안쪽 1.5
     (블록 안쪽 면이 45° 입구 위 끝보다 1.0 안으로 → 뒤 팔 폭 5.3 → 7.3, 깔때기 쪽 너트 벽 1.3 → 2.8).
     대신 그 모서리만 팩 위치 여유 5 → 4, 들어간 봉과 틈 3.7 → 3.2.
     겹침 약 6 · 들어갔을 때 틈 약 4. 팔레트가 프로파일에 붙으면(틈 0) 틈 1.5 · 겹침 8.5, 5 떨어지면 틈 6.5 · 겹침 3.5.
"""
import cadquery as cq

import pack_model as b
import jig_v7 as j

# ── 실측 팔레트 (12-16) ──
PLATE, PLATE_R = 100.0, 15.0          # 버니어 100.0 × 100.0, 모서리 R 약 14.5 ~ 15
STACK = 16.7                          # 판 + 지그 (사진 7, 벨트 위 지그 윗면 높이)
PLATE_T = STACK - j.H                 # 목업에서 판 두께 (판 · 지그 나눔은 모름, 합만 맞춤)

# ── v8 받침틀: v7에서 바깥선만 바꿈 ──
CLR = 1.0                             # 팩 자리 − 팩 (전체) = 한쪽 0.5 (12-15 출력과 같음)
INSET = j.INSET                       # 0.3
EDGE_V8 = PLATE / 2 - INSET           # 49.7 (v7 48.7)
CORNER_R_V8 = PLATE_R - INSET         # 14.7 (v7 7.7), 중심 ±35 = 판 모서리 중심

# ── 스토퍼 · 블록 ──
BELT_Z = -PLATE_T                     # 벨트 윗면 (판 밑면)
ROD_D = 6.0                           # 봉 지름 (사진 비율, 카탈로그 확인 전)
ROD_TOP = 26.0                        # 벨트에서 봉 윗면 (사용자 측정, 흐림 ±0.5)
CYL_TOP = 31.0                        # 벨트에서 실린더 윗면 (사용자 측정)
ROD_ZC = BELT_Z + ROD_TOP - ROD_D / 2 # 봉 중심 높이 (목업 좌표)
STROKE = 10.0
P_EXT = 14.5                          # 실린더 앞면 → 봉 끝, 나왔을 때 (사용자 버니어 14.55)
P_RET = P_EXT - STROKE                # 들어갔을 때 4.5
GAP_G = 2.5                           # ★ 어림: 팔레트 옆 가장자리 ↔ 실린더 앞면 (사진 8, 2 ~ 3)
SIDE_IN = 5.2                         # 블록 스토퍼 쪽 옆면을 판 끝에서 이만큼 안쪽에서 끝냄
STOP_H = 12.0                         # 지그 윗면 위 블록 높이 → 벨트 위 STACK + 12 = 28.7
FUNNEL_GAP = -1.0                     # 블록 안쪽 ↔ 지그 45° 입구 위 끝 (음수 = 입구 위로 덮음, 12-16 두껍게)
BOSS_AF, BOSS_H = b.NUT4_AF + 0.3, 3.2   # 지그 너트 자리(7.6 · 깊이 3.5)에 끼는 육각 돌기
SCREW_L = 30.0                        # M4 접시머리 길이 (머리 포함)


def _apply_v8(clr=CLR):
    """jig_v7 모듈 값을 v8로 바꿔 둔다 (jig_v7.py 파일은 그대로)."""
    j.CLR = clr
    j.IN = b.BODY + clr
    j.IN_R = b.EDGE_R + clr / 2
    j.OUT = j.IN + 2 * j.WALL
    j.EDGE = EDGE_V8
    j.CORNER_R = CORNER_R_V8


def _apply_v7(clr=CLR):
    """지금 쓰는 v7 (틈 0.5 출력판) 값."""
    j.CLR = clr
    j.IN = b.BODY + clr
    j.IN_R = b.EDGE_R + clr / 2
    j.OUT = j.IN + 2 * j.WALL
    j.EDGE = b.JIG / 2 - INSET
    j.CORNER_R = b.JIG_R - INSET


def make_v7():
    _apply_v7()
    return j.make_guide_v7()


def make_v8():
    _apply_v8()
    g = j.make_guide_v7()
    _apply_v7()
    return g


def make_plate():
    """실측 판 (100 × 100 · R15 · 두께는 목업용), 바깥 구멍 ±39.5 접시 자리 밑."""
    p = b.rbox(PLATE, PLATE, PLATE_T, PLATE_R, 0, 0, -PLATE_T)
    for x, y in b.JIG_OUTERS + b.JIG_INNER:
        p = p.cut(b.cyl(b.JIG_HOLE, PLATE_T + 2, x, y, -PLATE_T - 1))
        p = p.cut(b.cone(b.JIG_CSK / 2 + 0.2, b.JIG_HOLE / 2, (b.JIG_CSK - b.JIG_HOLE) / 2 + 0.2, x, y, -PLATE_T - 0.2))
    return p


def funnel_top_half():
    """지그 윗면에서 45° 입구가 끝나는 자리 (한 변의 반, 모서리 R)."""
    _apply_v8()
    d = j.offset_at(j.H)
    half, r = j.IN / 2 + d, j.IN_R + d
    _apply_v7()
    return half, r


def make_stop_block():
    """+x +y 모서리용 (대각선에 대칭이라 네 모서리 어디든 돌려 끼움).
    발판 = 귀 자리 네모(31 ~ 49.7) − 45° 입구 위 끝 + 0.5. 바깥 모서리는 각지게(닿는 면 평평), 나머지 세로 모서리 R2.
    아래 육각 돌기 → 지그 너트 자리, 위에 너트 자리, M4 관통 Ø5.2."""
    z0, s = j.H, EDGE_V8 - j.EAR_IN
    sx_ = PLATE / 2 - SIDE_IN - j.EAR_IN                 # x 쪽은 판 끝에서 5.2 안쪽까지만 (들어간 봉과 부딪히지 않게)
    blk = (cq.Workplane("XY").box(sx_, s, STOP_H, centered=False).translate((j.EAR_IN, j.EAR_IN, z0))
           .edges("|Z and (<X or <Y)").fillet(j.EAR_SIDE_R))
    half, r = funnel_top_half()
    blk = blk.cut(b.rbox(2 * (half + FUNNEL_GAP), 2 * (half + FUNNEL_GAP), STOP_H + 2, r + FUNNEL_GAP, 0, 0, z0 - 1))
    x = y = b.JIG_OUTER
    blk = blk.union(b.hexcut(BOSS_AF, BOSS_H, x, y, z0 - BOSS_H))
    blk = blk.cut(b.cyl(5.2, STOP_H + BOSS_H + 2, x, y, z0 - BOSS_H - 1))
    top_nut = (b.hexcut(b.NUT4_AF + 0.6, b.GUIDE_NUT_DEPTH + 0.1, x, y, z0 + STOP_H - b.GUIDE_NUT_DEPTH)
               .rotate((x, y, 0), (x, y, 1), 30))           # 평평한 면이 x 쪽 → 옆면까지 벽 1.5 (봉이 미는 면은 아님)
    blk = blk.cut(top_nut)
    return blk


def make_screw():
    """M4 × 30 접시머리: 머리 윗면 = 판 밑면."""
    return b.cone(4.2, 2.0, 2.2, 0, 0, 0).union(b.cyl(4.0, SCREW_L - 2.2, 0, 0, 2.2))


def make_nut():
    return b.hexnut(b.NUT4_AF, b.NUT4_H, 4.0)


def make_rod(out=True):
    """봉: x 방향, 판 +x 옆에서 들어옴. 실린더 앞면 = 판 끝 + GAP_G, 봉 끝 = 앞면 − 14.5 (들어가면 − 4.5)."""
    face = PLATE / 2 + GAP_G
    tip = face - (P_EXT if out else P_RET)
    yc = EDGE_V8 + ROD_D / 2
    return (cq.Workplane("YZ").workplane(offset=tip).center(yc, ROD_ZC).circle(ROD_D / 2).extrude(face - tip)), face, yc


def make_cylinder(face, yc):
    """실린더 몸통 (모양은 대략): 윗면 = 벨트 위 31, 봉이 몸통 높이 가운데."""
    hgt = 2 * (BELT_Z + CYL_TOP - ROD_ZC)
    return b.block(25.0, 26.5, hgt, face + 12.5, yc, ROD_ZC - hgt / 2)


def numbers():
    v7, v8 = make_v7().val(), make_v8().val()
    blk = make_stop_block().val()
    half, r = funnel_top_half()
    return {
        "span": (round(v7.BoundingBox().xlen, 2), round(v8.BoundingBox().xlen, 2)),
        "valid": (v7.isValid(), v8.isValid(), blk.isValid()),
        "vol": (round(v7.Volume() / 1000, 2), round(v8.Volume() / 1000, 2), round(blk.Volume() / 1000, 2)),
        "blk_bb": [round(q, 2) for q in (blk.BoundingBox().xmin, blk.BoundingBox().ymin, blk.BoundingBox().zmin,
                                         blk.BoundingBox().xmax, blk.BoundingBox().ymax, blk.BoundingBox().zmax)],
        "funnel_top": (round(half, 2), round(r, 2)),
        "rod_z_belt": (round(ROD_TOP - ROD_D, 2), ROD_TOP),
        "jig_top_belt": STACK, "blk_top_belt": round(STACK + STOP_H, 2),
        "gap_rod_jig": round(ROD_TOP - ROD_D - STACK, 2), "over_rod": round(STACK + STOP_H - ROD_TOP, 2),
        "screw_end_above_top": round(SCREW_L - (PLATE_T + j.H + STOP_H), 2),
        "side_x": round(PLATE / 2 - SIDE_IN, 2),
        "reach_out": round(P_EXT - GAP_G, 2), "reach_in": round(P_RET - GAP_G, 2),
        "over_out": round(P_EXT - GAP_G - SIDE_IN, 2), "gap_in": round(SIDE_IN - (P_RET - GAP_G), 2),
        "gap_in_g0": round(SIDE_IN - P_RET, 2), "over_out_g5": round(P_EXT - 5 - SIDE_IN, 2),
    }


if __name__ == "__main__":
    print(numbers())
